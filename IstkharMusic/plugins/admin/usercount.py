# ==============================================================================
# usercount.py - /user
# ==============================================================================
# Sudo command: bot ke unique users ki ginti.
# ==============================================================================

from pyrogram import filters, types

from IstkharMusic import app, db, lang


@app.on_message(filters.command(["user"]) & app.sudo_filter)
@lang.language()
async def _user_count(_, m: types.Message):
    try:
        await m.delete()  # command message pehle delete
    except Exception:
        pass
    users = await db.get_users()
    await m.reply_text(f"<blockquote><b>Unique users:</b> {len(users)}</blockquote>")


@app.on_message(filters.command(["group", "groups"]) & app.sudo_filter)
@lang.language()
async def _group_count(_, m: types.Message):
    try:
        await m.delete()  # command message pehle delete
    except Exception:
        pass
    chats = await db.get_chats()
    await m.reply_text(f"<blockquote><b>Added in groups:</b> {len(chats)}</blockquote>")
