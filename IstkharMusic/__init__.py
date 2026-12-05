# ==============================================================================
# ˹hasii music˼ Core Initialization
# ==============================================================================
# Sets up logging, config, and instantiates the main singleton objects (db, bot, etc.)
# ==============================================================================

import asyncio
import sys
import time
import logging
from logging.handlers import RotatingFileHandler
from typing import List
from pyrogram.errors import ChannelInvalid

# Windows console (cp1252) emoji print nahi kar pata -> UTF-8 par switch
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# Configure logging
logging.basicConfig(
    format="[%(asctime)s - %(levelname)s] - %(name)s: %(message)s",
    datefmt="%d-%b-%y %H:%M:%S",
    handlers=[
        RotatingFileHandler("log.txt", maxBytes=10485760, backupCount=5, encoding="utf-8"),
        logging.StreamHandler(),
    ],
    level=logging.INFO,
)

# Reduce noise from third-party libraries
logging.getLogger("httpx").setLevel(logging.ERROR)
logging.getLogger("ntgcalls").setLevel(logging.CRITICAL)
logging.getLogger("pymongo").setLevel(logging.ERROR)
logging.getLogger("pyrogram").setLevel(logging.ERROR)
logging.getLogger("pytgcalls").setLevel(logging.ERROR)
logging.getLogger("spotipy").setLevel(logging.CRITICAL)
logging.getLogger("spotipy.client").setLevel(logging.CRITICAL)

logger = logging.getLogger("IstkharMusic")


def _asyncio_exception_handler(loop: asyncio.AbstractEventLoop, context: dict) -> None:
    exc = context.get("exception")
    if isinstance(exc, ChannelInvalid):
        logger.warning("Ignoring CHANNEL_INVALID update (channel probably removed).")
        return
    loop.default_exception_handler(context)


# Version
__version__ = "3.0.1"

# Load configuration
from config import Config

config = Config()
config.check()

# Global task list for background tasks
tasks: List = []
boot: float = time.time()

# Initialize bot client
from IstkharMusic.core.bot import Bot
app = Bot()

# Ensure required directories exist
from IstkharMusic.core.dir import ensure_dirs
ensure_dirs()

# Initialize userbot/assistant clients
from IstkharMusic.core.userbot import Userbot
userbot = Userbot()

# Initialize database connection
from IstkharMusic.core.mongo import MongoDB
db = MongoDB()

# Initialize language system
from IstkharMusic.core.lang import Language
lang = Language()

# Initialize Telegram, YouTube, and Spotify utilities
from IstkharMusic.core.telegram import Telegram
from IstkharMusic.core.youtube import YouTube
from IstkharMusic.core.spotify import Spotify
from IstkharMusic.core.applemusic import AppleMusic
tg = Telegram()
yt = YouTube()
spotify = Spotify()
applemusic = AppleMusic()

# Initialize preload manager for background track downloading
from IstkharMusic.core.preload import PreloadManager
preload = PreloadManager()

# Initialize queue manager
from IstkharMusic.helpers import Queue
queue = Queue()

# Initialize call handler
from IstkharMusic.core.calls import TgCall
tune = TgCall()


async def stop() -> None:
    logger.info("🛑 Stopping bot...")

    # Cancel all background tasks
    for task in tasks:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            # Expected when cancelling tasks - suppress the error
            pass
        except Exception:
            pass

    # Close all connections
    await app.exit()
    await userbot.exit()
    await db.close()

    logger.info("✅ Bot stopped successfully.\n")
