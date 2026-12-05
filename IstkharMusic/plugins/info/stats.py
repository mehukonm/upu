import os
import sys
import time

import psutil
from pyrogram import __version__, filters, types
from pytgcalls import __version__ as pytgver

from IstkharMusic import app, config, db, lang, userbot


def _get_uptime() -> str:
    sec = int(time.time() - psutil.Process(os.getpid()).create_time())
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}ʜ:{m}ᴍ:{s}s"


@app.on_message(filters.command(["stats"]) & ~app.bl_users)
@lang.language()
async def _stats(_, m: types.Message):
    try:
        await m.delete()
    except Exception:
        pass

    start = time.perf_counter()
    sent = await m.reply_photo(
        photo=config.PING_IMG,
        caption=m.lang["stats_fetching"],
    )
    pong = round((time.perf_counter() - start) * 1000, 2)

    cpu = psutil.cpu_percent(interval=0.5)
    ram = psutil.virtual_memory().percent
    disk = psutil.disk_usage("/").percent
    uptime = _get_uptime()
    chats = len(await db.get_chats())
    users = len(await db.get_users())

    caption = (
        f"┌─ <b>{app.name}</b> sᴛᴀᴛᴜs ᴘᴀɴᴇʟ ─┐\n"
        f"│\n"
        f"│ 🏓 <b>ᴘᴏɴɢ:</b> <code>{pong}ms</code>\n"
        f"│ 📌 <b>ᴠᴇʀsɪᴏɴ:</b> <code>{__version__}</code>\n"
        f"│ ⏱️ <b>ᴜᴘᴛɪᴍᴇ:</b> <code>{uptime}</code>\n"
        f"│ 💾 <b>ʀᴀᴍ:</b> <code>{ram}%</code>\n"
        f"│ ⚙️ <b>ᴄᴘᴜ:</b> <code>{cpu}%</code>\n"
        f"│ 📂 <b>ᴅɪsᴋ:</b> <code>{disk}%</code>\n"
        f"│ 🎧 <b>ᴘʏᴛɢᴄᴀʟʟs:</b> <code>{pytgver}</code>\n"
        f"│ 💬 <b>ᴄʜᴀᴛs:</b> <code>{chats}</code> | 👤 <b>ᴜsᴇʀs:</b> <code>{users}</code>\n"
        f"│\n"
        f"└─ <b>ᴇᴠᴇʀʏᴛʜɪɴɢ ʟᴏᴏᴋs sᴍᴏᴏᴛʜ ✨</b> ─┘"
    )

    buttons = [
        types.InlineKeyboardButton(
            text="ADD ME",
            url=f"https://t.me/{app.username}?startgroup=true",
        )
    ]
    if config.SUPPORT_CHAT:
        buttons.append(
            types.InlineKeyboardButton(
                text="SUPPORT GRP",
                url=config.SUPPORT_CHAT,
            )
        )

    await sent.edit_caption(
        caption=caption,
        reply_markup=types.InlineKeyboardMarkup([buttons]),
    )
