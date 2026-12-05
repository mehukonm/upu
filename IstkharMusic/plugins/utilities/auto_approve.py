# ==============================================================================
# auto_approve.py - Group join + bot ka welcome, ek saath
# ==============================================================================
# /autoapprove on   : is group ki join requests bot khud approve karega
# /autoapprove off  : band
# SIRF bot ke sudo users. Help me kahin nahi dikhta. Command group me likhte hi
# delete ho jata hai aur jawab sudo ke private chat me aata hai.
#
# Kaise chalta hai:
#   1. Group ka link "Request to join" wala hota hai.
#   2. Koi link par "Join" dabata hai -> Telegram ek join request bhejta hai.
#   3. Bot PEHLE us user ko private me ek photo message bhejta hai (group ka naam,
#      Start / Add me / Updates / Support ke rangeen buttons),
#      PHIR request approve karta hai. (Telegram bot ko message tabhi bhejne deta hai
#      jab request abhi pending ho, isliye order yahi hai.)
#   4. User group me aa jata hai aur bot uski chat list me welcome ke saath dikhta hai.
#
# Sirf un groups me chalta hai jahan sudo ne /autoapprove on kiya ho.
# Kisi aur ke group ki requests bot apne aap approve nahi karta.
# ==============================================================================

import html
import os

from pyrogram import enums, filters, types

from IstkharMusic import app, config, db, logger

# Join message ki photo (start wali photo se alag).
# Default: helpers/join_banner.jpg. Koi aur photo chahiye to yahan uska link daal do.
JOIN_IMG = ""
_BANNER = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "helpers", "join_banner.jpg")
_photo_id: str | None = None   # pehli baar upload ke baad Telegram ka file_id (dobara upload nahi)

_ON: set[int] = set()        # cache: jin groups me chalu hai
_loaded = False


def _col():
    return db.db.auto_approve


async def _load() -> None:
    global _loaded
    if _loaded:
        return
    try:
        async for doc in _col().find({}):
            _ON.add(doc["_id"])
    except Exception as ex:
        logger.warning(f"AutoApprove: load failed: {ex}")
    _loaded = True


# ---- join karne wale ka message (Meow jaisa: ek photo message + rangeen buttons) ----
def fancy(text: str) -> str:
    """Plain text (no fancy font)."""
    return text


def _btn(text: str, url: str, color: str) -> types.InlineKeyboardButton:
    """Rangeen button (green = success, blue = primary). Library purani ho to bina rang ke."""
    style = getattr(getattr(enums, "ButtonStyle", None), color.upper(), None)
    if style is not None:
        try:
            return types.InlineKeyboardButton(text, url=url, style=style)
        except TypeError:
            pass
    return types.InlineKeyboardButton(text, url=url)


def _join_message(user: types.User, chat: types.Chat) -> tuple[str, types.InlineKeyboardMarkup]:
    bot_link = f"https://t.me/{app.username}"
    im = fancy("I'm")
    text = (
        f"<b>{fancy('Hey')} {user.mention} 👋</b>\n"
        f"<b>{fancy('Thanks for requesting to join')} {html.escape(chat.title or '')} 🎵</b>\n\n"
        f"<b>{im} <a href=\"{bot_link}\">Universal X Music</a> - "
        f"{fancy('crystal-clear music for your group voice chat with karaoke, studio effects, music game and live radio')} 🚀</b>\n\n"
        f"<b>{fancy('Just tap Start or send')} /start {fancy('to see bot menu and commands')} 📋</b>"
    )
    rows = [
        [_btn(f"▶️ {fancy('Start')}", f"{bot_link}?start=join", "success")],
        [_btn(f"✧₊ {fancy('Add me to your chat')} ₊✧", f"{bot_link}?startgroup=true", "success")],
    ]
    links = []
    if config.SUPPORT_CHANNEL:
        links.append(_btn(fancy("Updates"), config.SUPPORT_CHANNEL, "success"))
    if config.SUPPORT_CHAT:
        links.append(_btn(fancy("Support"), config.SUPPORT_CHAT, "primary"))
    if links:
        rows.append(links)
    return text, types.InlineKeyboardMarkup(rows)


@app.on_chat_join_request()
async def _join_request(_, req: types.ChatJoinRequest):
    await _load()
    chat, user = req.chat, req.from_user
    if chat.id not in _ON or not user or user.is_bot:
        return

    # 1) pehle message (request pending rehte hi bot DM kar sakta hai)
    global _photo_id
    text, markup = _join_message(user, chat)
    try:
        sent = False
        photo = JOIN_IMG or _photo_id or (_BANNER if os.path.exists(_BANNER) else None)
        if photo:
            try:
                msg = await app.send_photo(user.id, photo, caption=text, reply_markup=markup)
                if not JOIN_IMG and msg and msg.photo:
                    _photo_id = msg.photo.file_id
                sent = True
            except Exception as ex:
                logger.info(f"AutoApprove: photo failed, sending text: {ex}")
        if not sent:
            await app.send_message(user.id, text, reply_markup=markup)
    except Exception as ex:
        logger.info(f"AutoApprove: join message failed for {user.id}: {ex}")
    # user tabhi gina jayega jab wo khud Start dabaye (start.py me), taaki /user asli rahe

    # 2) phir group me andar
    try:
        await app.approve_chat_join_request(chat.id, user.id)
    except Exception as ex:
        logger.warning(f"AutoApprove: approve failed in {chat.id}: {ex}")


async def _tell(m: types.Message, text: str) -> None:
    """Jawab sirf sudo ke private chat me, group me kuch nahi dikhta."""
    try:
        await app.send_message(m.from_user.id, f"<blockquote>{text}</blockquote>")
    except Exception as ex:
        logger.info(f"AutoApprove: could not DM sudo {m.from_user.id}: {ex}")


@app.on_message(filters.command(["autoapprove"]) & filters.group & app.sudo_filter)
async def _autoapprove(_, m: types.Message):
    try:
        await m.delete()                # group me command turant gayab
    except Exception:
        pass
    if not m.from_user:
        return
    await _load()
    title = html.escape(m.chat.title or str(m.chat.id))
    arg = m.command[1].lower() if len(m.command) > 1 else ""
    if arg in ("on", "enable"):
        _ON.add(m.chat.id)
        await _col().update_one({"_id": m.chat.id}, {"$set": {"_id": m.chat.id, "title": m.chat.title}}, upsert=True)
        return await _tell(m,
            f"✅ <b>Auto-approve is ON</b> in <b>{title}</b>.\n"
            "New members who tap the group link get approved and receive my start message.\n\n"
            "Make sure:\n"
            "• the invite link has <b>Request Admin Approval</b> turned on\n"
            "• I'm an admin there with <b>Invite Users via Link</b>")
    if arg in ("off", "disable"):
        _ON.discard(m.chat.id)
        await _col().delete_one({"_id": m.chat.id})
        return await _tell(m, f"❌ <b>Auto-approve is OFF</b> in <b>{title}</b>. Join requests will wait for admins again.")
    state = "ON ✅" if m.chat.id in _ON else "OFF ❌"
    await _tell(m, f"Auto-approve in <b>{title}</b> is <b>{state}</b>\n"
                   "Use <code>/autoapprove on</code> or <code>/autoapprove off</code> in that group.")
