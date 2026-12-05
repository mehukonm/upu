# ==============================================================================
# vc_video_fix.py - Mute/Unmute ke baad video wapas
# ==============================================================================
# Dikkat: /vplay chal raha ho aur koi admin VC me assistant ko mute karke phir
# unmute kare, to Telegram sirf awaaz wapas laata hai, video nahi.
# /pause + /resume se video wapas aa jata hai, isliye yahan wahi kaam apne aap:
#   assistant unmute hote hi (sirf video chal raha ho to) chupchap pause -> resume.
#
# Assistant account ko Telegram har mute/unmute ki khabar deta hai
# (UpdateGroupCallParticipants). Usi ko sunte hain. Bot ka koi aur hissa nahi badalta.
# ==============================================================================

import asyncio
import time

from pyrogram import raw
from pyrogram.handlers import RawUpdateHandler

from IstkharMusic import db, logger, queue, tune, userbot

FIX_GAP = 6                              # ek chat me itne second me ek hi baar fix
_muted: dict[tuple[int, int], bool] = {}  # (assistant id, call id) -> abhi muted?
_call_chat: dict[int, int] = {}           # call id -> chat id
_last_fix: dict[int, float] = {}


async def _call_id_of(ub, chat_id: int) -> int | None:
    """Is chat ke chalu voice chat ki id (assistant ki nazar se)."""
    try:
        full = await ub.invoke(raw.functions.channels.GetFullChannel(channel=await ub.resolve_peer(chat_id)))
        call = getattr(full.full_chat, "call", None)
        return call.id if call else None
    except Exception:
        return None


async def _find_chat(ub, call_id: int) -> int | None:
    if call_id in _call_chat:
        return _call_chat[call_id]
    # sirf wo chats jahan abhi stream chal rahi hai aur yahi assistant hai
    for chat_id in list(db.active_calls):
        try:
            if await db.get_client(chat_id) is not ub:
                continue
        except Exception:
            continue
        cid = await _call_id_of(ub, chat_id)
        if cid is not None:
            _call_chat[cid] = chat_id
            if cid == call_id:
                return chat_id
    return None


async def _restore_video(chat_id: int) -> None:
    media = queue.get_current(chat_id)
    if not media or not getattr(media, "video", False):
        return                                   # sirf video stream ke liye
    if not db.active_calls.get(chat_id):
        return                                   # user ne khud pause kiya hai -> chhedo mat
    now = time.time()
    if now - _last_fix.get(chat_id, 0) < FIX_GAP:
        return
    _last_fix[chat_id] = now
    await asyncio.sleep(1.0)                     # unmute poora ho jane do
    try:
        if await tune.pause(chat_id):
            await asyncio.sleep(0.6)
            await tune.resume(chat_id)
            logger.info(f"VC video restored after unmute in {chat_id}")
    except Exception as ex:
        logger.warning(f"VC video restore failed in {chat_id}: {ex}")


def _make_handler(ub):
    async def _on_raw(_, update, users, chats):
        if not isinstance(update, raw.types.UpdateGroupCallParticipants):
            return
        me = getattr(ub, "id", None)
        for p in update.participants:
            peer = getattr(p, "peer", None)
            if not isinstance(peer, raw.types.PeerUser) or peer.user_id != me:
                continue
            key = (me, update.call.id)
            was_muted = _muted.get(key, False)
            now_muted = bool(getattr(p, "muted", False))
            _muted[key] = now_muted
            if getattr(p, "left", False):
                _muted.pop(key, None)
                _call_chat.pop(update.call.id, None)
                continue
            if was_muted and not now_muted:      # abhi-abhi unmute hua
                chat_id = await _find_chat(ub, update.call.id)
                if chat_id:
                    asyncio.create_task(_restore_video(chat_id))
    return _on_raw


for _ub in list(getattr(userbot, "clients", []) or []):
    try:
        _ub.add_handler(RawUpdateHandler(_make_handler(_ub)), group=55)
    except Exception as _ex:
        logger.warning(f"VC video fix not attached to assistant: {_ex}")
