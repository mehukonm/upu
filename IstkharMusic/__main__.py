# ==============================================================================
# __main__.py - Entry Point
# ==============================================================================
# Bootstraps the bot: connects to Mongo, starts the client and assistants,
# loads plugins, and idles until killed.
# ==============================================================================

import asyncio
import importlib
import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
VENV_PYTHON = (
    PROJECT_ROOT / ".venv" / "Scripts" / "python.exe"
    if os.name == "nt"
    else PROJECT_ROOT / ".venv" / "bin" / "python"
)

if (
    VENV_PYTHON.is_file()
    and Path(sys.prefix).resolve() != VENV_PYTHON.parent.parent.resolve()
):
    raise SystemExit(
        subprocess.call(
            [str(VENV_PYTHON), "-m", "IstkharMusic", *sys.argv[1:]],
            cwd=PROJECT_ROOT,
        )
    )

from pyrogram import idle

# Raise the file descriptor limit on Linux to avoid "[Errno 24] Too many open files"
# when serving many groups concurrently (each audio stream + ffmpeg probe opens FDs).
if sys.platform != "win32":
    try:
        import resource
        _soft, _hard = resource.getrlimit(resource.RLIMIT_NOFILE)
        _target = min(65536, _hard)
        if _soft < _target:
            resource.setrlimit(resource.RLIMIT_NOFILE, (_target, _hard))
    except Exception:
        pass

from IstkharMusic import (tune, app, config, db,
                   logger, stop, userbot, yt, _asyncio_exception_handler)

try:
    from IstkharMusic.plugins import all_modules
except ImportError:
    plugins_package = importlib.import_module("IstkharMusic.plugins")
    plugin_dir = Path(next(iter(plugins_package.__path__)))
    all_modules = frozenset(
        ".".join(file.relative_to(plugin_dir).with_suffix("").parts)
        for file in plugin_dir.rglob("*.py")
        if file.name != "__init__.py"
    )
    plugins_package.all_modules = all_modules


async def start_health_server():
    """Heroku / Render / Railway web service ke liye chhota HTTP server.

    Ye platforms $PORT par kuch sunne ki ummeed rakhte hain, warna deploy fail ya
    restart-loop ho jata hai. PORT set na ho (VPS / local) to kuch nahi chalta.
    """
    port = os.getenv("PORT")
    if not port:
        return None
    from aiohttp import web

    async def ok(_request):
        return web.Response(text="IstkharMusic is running")

    web_app = web.Application()
    web_app.router.add_get("/", ok)
    web_app.router.add_get("/health", ok)
    runner = web.AppRunner(web_app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", int(port)).start()
    logger.info(f"Health server listening on port {port}")
    return runner


async def main():
    asyncio.get_running_loop().set_exception_handler(_asyncio_exception_handler)
    health_runner = None
    try:
        health_runner = await start_health_server()
        # Connect to DB
        await db.connect()

        # Start the main bot client
        await app.boot()

        # Start assistant/userbot clients
        await userbot.boot()

        # Initialize voice call handler
        await tune.boot()

        # Load all plugins
        for module in all_modules:
            try:
                importlib.import_module(f"IstkharMusic.plugins.{module}")
            except Exception as e:
                logger.error(f"Failed to load plugin {module}: {e}", exc_info=True)
        logger.info(f"🔌 Loaded {len(all_modules)} plugin modules.")

        # Download YouTube cookies if provided
        if config.COOKIES_URL:
            try:
                await yt.save_cookies(config.COOKIES_URL)
            except Exception as e:
                logger.error(f"Failed to download cookies: {e}")

        # Load sudoers and blacklisted users
        sudoers = await db.get_sudoers()
        app.sudoers.update(sudoers)
        app.sudo_filter.update(sudoers)
        app.bl_users.update(await db.get_blacklisted())
        logger.info(f"👑 Loaded {len(app.sudoers)} sudo users.")
        logger.info("\n🎉 Bot started successfully! Ready to play music! 🎵\n")

        # Keep running until Ctrl+C
        try:
            await idle()
        except KeyboardInterrupt:
            logger.info("Received stop signal...")
        except Exception as e:
            logger.error(f"Error during idle: {e}", exc_info=True)

        # Cleanup
        if health_runner:
            await health_runner.cleanup()
        await stop()
    except Exception as e:
        logger.error(f"Critical error in main: {e}", exc_info=True)
        raise


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Bot stopped by user (Ctrl+C)")
    except SystemExit as e:
        logger.error(f"Bot exited with system error: {e}")
        raise
    except Exception as e:
        logger.error(f"Unexpected error caused bot to stop: {e}", exc_info=True)
        # Don't raise - allow clean shutdown
