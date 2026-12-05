# ==============================================================================
# autoplay.py - /autoplay
# ==============================================================================
# /autoplay [on|off] : is group ke liye autoplay chalu / band.
# (Now Playing ke Autoplay button se bhi yehi hota hai.)
# ==============================================================================

from pyrogram import filters, types

from IstkharMusic import app, db, lang
from IstkharMusic.helpers import can_manage_vc


@app.on_message(filters.command(["autoplay"]) & filters.group & ~app.bl_users)
@lang.language()
@can_manage_vc
async def _autoplay_cmd(_, m: types.Message):
    try:
        await m.delete()  # command message pehle delete
    except Exception:
        pass

    chat_id = m.chat.id
    arg = m.command[1].lower() if len(m.command) > 1 else ""

    if arg in ("on", "enable"):
        await db.set_autoplay(chat_id, True)
    elif arg in ("off", "disable"):
        await db.set_autoplay(chat_id, False)
    elif arg:
        return await m.reply_text("<blockquote>Usage: <code>/autoplay on</code> or <code>/autoplay off</code></blockquote>")
    else:
        state = await db.get_autoplay(chat_id)
        return await m.reply_text(
            f"<blockquote><b>Autoplay:</b> {'ON ✅' if state else 'OFF'}\n"
            f"Use <code>/autoplay on</code> or <code>/autoplay off</code>.</blockquote>"
        )

    state = await db.get_autoplay(chat_id)
    await m.reply_text(f"<blockquote><b>Autoplay:</b> {'ON ✅' if state else 'OFF'}</blockquote>")
