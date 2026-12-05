# ==============================================================================
# start.py - /start, /help, /settings
# ==============================================================================
# /start : 4 chhote messages -> (chauthe "Waiting..." ko delete karke dust effect)
#          -> photo wala main start message.
# /help  : Command Index (photo + green button grid). Buttons edit the SAME message.
# Har command ka user message pehle delete hota hai, uske baad feature chalta hai.
# ==============================================================================

import asyncio

from pyrogram import enums, filters, types

from IstkharMusic import app, config, db, lang
from IstkharMusic.helpers import buttons, utils
from IstkharMusic.helpers._helpui import index_text

# Startup animation: EK hi message, jo edit hokar ye 4 lines ek-ek karke dikhata hai,
# phir main start message aate hi delete ho jata hai. (text/delay yahin se badlo)
def fancy(text: str) -> str:
    """Plain text (no fancy font)."""
    return text


STARTUP_MESSAGES = [
    f"🤖 {fancy('Bot starting...')}",
    f"⚠️ {fancy('Thank you for bot starting')}",
    f"🌐 {fancy('Welcome to Universal Network')}",
    f"⏳ {fancy('Waiting...')}",
]
STARTUP_DELAY = 0.6  # seconds between lines

# Bot ka naam (start message me dikhta hai). Yahin se badal sakte ho.
BOT_NAME = "Universal X Music"


def start_caption(user: types.User | None) -> str:
    name = BOT_NAME
    who = user.mention if user else "there"
    text = (
        f"<b>{name}</b>\n"
        f"<i>Personal audio console</i>\n\n"
        f"Welcome, {who}. <b>{name}</b> brings your group clear audio, smart "
        f"queues, and effortless voice-chat playback.\n\n"
        f"<b>READY TO PLAY</b> · Send /play in your group."
    )
    if config.DEV_NAME:
        dev = (
            f'<a href="{config.DEV_LINK}">{config.DEV_NAME}</a>'
            if config.DEV_LINK else config.DEV_NAME
        )
        text += f"\n\n<b>Developer:</b> {dev}"
    return text


async def _delete(m: types.Message) -> None:
    try:
        await m.delete()
    except Exception:
        pass


async def _send_photo_or_text(m: types.Message, text: str, markup) -> types.Message | None:
    if config.START_IMG:
        try:
            return await m.reply_photo(photo=config.START_IMG, caption=text, reply_markup=markup)
        except Exception:
            pass
    return await utils.safe_text(m, text, reply_markup=markup)


async def _startup_sequence(m: types.Message) -> types.Message | None:
    """Ek message bhejo aur use edit karke 4 lines dikhao. Message lautao (baad me delete)."""
    sent = None
    try:
        sent = await app.send_message(m.chat.id, f"<b>{STARTUP_MESSAGES[0]}</b>")
        for text in STARTUP_MESSAGES[1:]:
            await asyncio.sleep(STARTUP_DELAY)
            await sent.edit_text(f"<b>{text}</b>")
        await asyncio.sleep(STARTUP_DELAY)
    except Exception:
        pass
    return sent


@app.on_message(filters.command(["help"]) & ~app.bl_users)
@lang.language()
async def _help(_, m: types.Message):
    await _delete(m)  # command message pehle delete
    await _send_photo_or_text(m, index_text(), buttons.help_markup(m.lang))


@app.on_message(filters.command(["start"]))
@lang.language()
async def start(_, message: types.Message):
    private = message.chat.type == enums.ChatType.PRIVATE
    await _delete(message)  # command message pehle delete

    # channel / anonymous admin ke message ko skip
    if not message.from_user:
        return

    if message.from_user.id in app.bl_users and message.from_user.id not in db.notified:
        return await message.reply_text(message.lang["bl_user_notify"].format(config.SUPPORT_CHAT))

    # deep-link: /start help
    if len(message.command) > 1 and message.command[1] == "help":
        return await _help(_, message)

    intro = await _startup_sequence(message) if private else None

    await _send_photo_or_text(
        message, start_caption(message.from_user), buttons.start_key(message.lang, private)
    )
    if intro:
        await _delete(intro)          # main message aate hi animation wala message gayab

    # naya private user -> database + LOG_GROUP me log
    if private and not await db.is_user(message.from_user.id):
        await utils.send_log(message)
        await db.add_user(message.from_user.id)


@app.on_message(filters.command(["playmode", "settings"]) & filters.group & ~app.bl_users)
@lang.language()
async def settings(_, message: types.Message):
    await _delete(message)
    admin_only = await db.get_play_mode(message.chat.id)
    await utils.safe_text(
        message,
        message.lang["start_settings"].format(message.chat.title),
        reply_markup=buttons.settings_markup(message.lang, admin_only, "en", message.chat.id),
    )


@app.on_message(filters.new_chat_members, group=7)
@lang.language()
async def _new_member(_, message: types.Message):
    # sirf supergroups me kaam karta hai
    if message.chat.type != enums.ChatType.SUPERGROUP:
        return await message.chat.leave()

    for member in message.new_chat_members:
        if member.id == app.id:  # bot khud add hua
            if await db.is_chat(message.chat.id):
                return
            await db.add_chat(message.chat.id)
