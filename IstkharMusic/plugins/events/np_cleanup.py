# ==============================================================================
# np_cleanup.py - Purana "Now Playing" message agle gaane par hat jaaye
# ==============================================================================
# Pehle: har gaane ka "Now Playing" message group me pada rehta tha (dher lag jata tha).
# Ab:    naya "Now Playing" aate hi pichhla wala mit jata hai. Yani ek group me ek
#        samay par ek hi "Now Playing" message.
#
# Aakhri gaana khatam ho ya /stop ho: aakhri message REHTA hai (button hatkar,
# jaisa pehle se hota hai). Wo tab mitega jab agli baar koi gaana chalega.
#
# Kaise: "Now Playing" photo ek hi jagah se bheji jaati hai
# (CallsUtils.send_photo_with_retry). Hum usi ko lapet dete hain: photo jaane ke
# baad pichhli photo mita do. call_manager.py ko chhua nahi gaya.
# Is file ko hata do to purana bartav wapas.
# ==============================================================================

import asyncio
import json
from pathlib import Path

from IstkharMusic import app, logger
from IstkharMusic.core import call_manager

# bot restart ke baad bhi yaad rahe ki kis group me aakhri "Now Playing" kaun sa tha
_FILE = Path("np_last.json")
_last: dict[int, int] = {}

try:
    if _FILE.exists():
        _last = {int(k): int(v) for k, v in json.loads(_FILE.read_text()).items()}
except Exception:
    _last = {}


def _save():
    try:
        _FILE.write_text(json.dumps(_last))
    except Exception:
        pass


async def _delete(chat_id: int, mid: int):
    try:
        await app.delete_messages(chat_id=chat_id, message_ids=mid)
    except Exception:
        pass                                    # pehle hi mit chuka / haq nahi -> chhodo


def _attach():
    utils_cls = getattr(call_manager, "CallsUtils", None)
    orig = getattr(utils_cls, "send_photo_with_retry", None)
    if orig is None:
        logger.warning("Now Playing cleanup: send_photo_with_retry not found, feature off")
        return
    if getattr(orig, "_np_cleanup", False):
        return                                  # pehle se laga hai

    async def send_photo_with_retry(self, chat_id, photo, caption, reply_markup):
        sent = await orig(self, chat_id=chat_id, photo=photo, caption=caption, reply_markup=reply_markup)
        try:
            if sent is not None and isinstance(chat_id, int):
                old = _last.get(chat_id)
                _last[chat_id] = sent.id
                if old and old != sent.id:
                    asyncio.create_task(_delete(chat_id, old))
                await asyncio.to_thread(_save)
        except Exception as ex:
            logger.debug(f"Now Playing cleanup skipped in {chat_id}: {ex}")
        return sent

    send_photo_with_retry._np_cleanup = True
    utils_cls.send_photo_with_retry = send_photo_with_retry
    logger.info("🧹 Now Playing cleanup active (old card is removed when the next song starts).")


try:
    _attach()
except Exception as _ex:
    logger.warning(f"Now Playing cleanup could not start: {_ex}")
