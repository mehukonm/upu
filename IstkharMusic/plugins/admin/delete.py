# ==============================================================================
# delete.py - /delete
# ==============================================================================
# Bot ke kisi message par reply karke /delete likho -> wo message delete ho jata hai.
# Sirf group admins / auth users / sudo.
# ==============================================================================

import asyncio

from pyrogram import filters, types

from IstkharMusic import app, lang
from IstkharMusic.helpers import can_manage_vc


async def _tmp_reply(m: types.Message, text: str, seconds: int = 5) -> None:
    try:
        sent = await m.reply_text(text)
        await asyncio.sleep(seconds)
        await sent.delete()
    except Exception:
        pass


@app.on_message(filters.command(["delete"]) & filters.group & ~app.bl_users)
@lang.language()
@can_manage_vc
async def _delete_cmd(_, m: types.Message):
    try:
        await m.delete()  # command message pehle delete
    except Exception:
        pass

    target = m.reply_to_message
    if not target or not target.from_user or target.from_user.id != app.id:
        return await _tmp_reply(m, "<blockquote>Reply to one of my messages with /delete.</blockquote>")
    try:
        await target.delete()
    except Exception:
        await _tmp_reply(m, "<blockquote>I could not delete that message.</blockquote>")
