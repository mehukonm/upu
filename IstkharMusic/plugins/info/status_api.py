# ==============================================================================
# status_api.py - Mini app ke liye live status (JSON)
# ==============================================================================
# Bot ke andar ek chhota web server chalta hai:
#     GET /api/status  ->  {"online": true, "ping_ms": 42.1, "users": 1000000, ...}
#
# Sab kuch ASLI hai:
#   - online      : sirf tab true jab bot Telegram se sach me baat kar pa raha ho
#                   (Telegram ko ping bhej kar dekha jata hai). Fail = false.
#   - ping_ms     : bot -> Telegram ka asli round-trip time
#   - users/groups: seedha MongoDB se ginti (wahi jo /user aur /group dikhate hain)
#   - active_calls: abhi kitne group me gaana chal raha hai
#   - assistants  : kitne assistant account abhi connected hain
#   - uptime_s    : bot kitni der se chal raha hai
# Bot band ho (VPS par stop) to ye server bhi band -> mini app "DEACTIVATED"
# dikhata hai aur saare number khaali kar deta hai.
#
# Port: .env me STATUS_API_PORT (default 8080). 0 rakhoge to server band.
# Sirf ginti aur ping deta hai - koi user ID, token ya private data nahi.
# ==============================================================================

import asyncio
import random
import time

from aiohttp import web
from pyrogram import raw

from IstkharMusic import app, boot, config, db, logger, userbot

CACHE_SECONDS = 5           # ping/status itne second tak ek hi jawab
COUNT_CACHE_SECONDS = 60    # users/groups ki ginti har minute (10 lakh+ par bhi halka)

_cache = {"at": 0.0, "data": None}
_counts = {"at": 0.0, "users": 0, "groups": 0}
_lock = asyncio.Lock()

CORS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, OPTIONS",
    "Cache-Control": "no-store",
}


async def _telegram_ping_ms() -> float | None:
    """Bot -> Telegram server ka asli round-trip time. Fail ho to None."""
    try:
        t0 = time.perf_counter()
        await asyncio.wait_for(
            app.invoke(raw.functions.Ping(ping_id=random.randint(1, 2**62))), timeout=8
        )
        return round((time.perf_counter() - t0) * 1000, 1)
    except Exception:
        return None


async def _db_counts() -> tuple[int, int]:
    """MongoDB se users aur groups ki ginti (wahi jo /user, /group dikhate hain)."""
    if time.time() - _counts["at"] > COUNT_CACHE_SECONDS:
        try:
            _counts["users"] = await db.usersdb.estimated_document_count()
            _counts["groups"] = await db.chatsdb.estimated_document_count()
        except Exception as e:
            logger.warning(f"Status API: DB count failed, using cache: {e}")
            _counts["users"] = max(_counts["users"], len(db.users))
            _counts["groups"] = max(_counts["groups"], len(db.chats))
        _counts["at"] = time.time()
    return _counts["users"], _counts["groups"]


def _assistants() -> tuple[int, int]:
    clients = list(getattr(userbot, "clients", []) or [])
    up = sum(1 for c in clients if getattr(c, "is_connected", False))
    return up, len(clients)


async def _build() -> dict:
    ping = await _telegram_ping_ms()
    users, groups = await _db_counts()
    up, total = _assistants()
    now = time.time()
    return {
        "online": ping is not None,          # Telegram se baat nahi ho pa rahi = offline
        "bot": app.username,
        "name": app.name,
        "ping_ms": ping,
        "uptime_s": int(now - boot),
        "users": users,
        "groups": groups,
        "active_calls": len(db.active_calls),
        "assistants_up": up,
        "assistants_total": total,
        "server_time": int(now),
    }


async def status(request: web.Request) -> web.Response:
    async with _lock:
        if not _cache["data"] or time.time() - _cache["at"] > CACHE_SECONDS:
            _cache["data"] = await _build()
            _cache["at"] = time.time()
    return web.json_response(_cache["data"], headers=CORS)


async def options(request: web.Request) -> web.Response:
    return web.Response(headers=CORS)


async def _start() -> None:
    # config.py me line na ho to bhi 8080 par chale
    port = int(getattr(config, "STATUS_API_PORT", 8080) or 0)
    if not port:
        logger.info("Status API disabled (STATUS_API_PORT=0).")
        return
    webapp = web.Application()
    webapp.router.add_get("/api/status", status)
    webapp.router.add_route("OPTIONS", "/api/status", options)
    runner = web.AppRunner(webapp, access_log=None)
    try:
        await runner.setup()
        await web.TCPSite(runner, "0.0.0.0", port).start()
        logger.info(f"Status API running on port {port} (/api/status)")
    except OSError as e:
        logger.error(f"Status API could not start on port {port}: {e}")


# plugin load hote hi server background me shuru (bot ko rokta nahi)
try:
    asyncio.get_running_loop().create_task(_start())
except RuntimeError:
    asyncio.get_event_loop().create_task(_start())
