# ==============================================================================
# channelplay.py - /channelplay
# ==============================================================================
# /channelplay [channel username ya id] : channel ko is group se connect karo
# /channelplay disable                  : connection hatao
# Connect hone ke baad group me /cplay, /cvplay, /cplayforce, /cvplayforce se
# gaana channel ke voice chat me chalta hai.
# ==============================================================================

from pyrogram import enums, filters, types

from IstkharMusic import app, db, lang
from IstkharMusic.helpers import admin_check


@app.on_message(filters.command(["channelplay"]) & filters.group & ~app.bl_users)
@lang.language()
@admin_check
async def _channelplay(_, m: types.Message):
    try:
        await m.delete()  # command message pehle delete
    except Exception:
        pass

    group_id = m.chat.id
    if len(m.command) < 2:
        current = await db.get_cplay(group_id)
        status = f"<code>{current}</code>" if current else "not connected"
        return await m.reply_text(
            f"<blockquote><b>Channel play:</b> {status}\n\n"
            f"<code>/channelplay [channel username or id]</code> - connect\n"
            f"<code>/channelplay disable</code> - disconnect</blockquote>"
        )

    arg = m.command[1].strip()

    if arg.lower() in ("disable", "off", "none"):
        await db.set_cplay(group_id, None)
        return await m.reply_text("<blockquote>Channel play disabled for this group.</blockquote>")

    try:
        target = arg if not arg.lstrip("-").isdigit() else int(arg)
        chat = await app.get_chat(target)
    except Exception:
        return await m.reply_text(
            "<blockquote>I can't find that channel. Add me as an admin there and try again.</blockquote>"
        )

    if chat.type != enums.ChatType.CHANNEL:
        return await m.reply_text("<blockquote>That chat is not a channel.</blockquote>")

    # banda khud us channel ka admin/owner hona chahiye (sudo ko chhoot)
    if m.from_user.id not in app.sudoers:
        try:
            member = await app.get_chat_member(chat.id, m.from_user.id)
            if member.status not in (
                enums.ChatMemberStatus.OWNER, enums.ChatMemberStatus.ADMINISTRATOR
            ):
                raise PermissionError
        except Exception:
            return await m.reply_text(
                "<blockquote>You must be an admin of that channel to connect it.</blockquote>"
            )

    await db.set_cplay(group_id, chat.id)
    await m.reply_text(
        f"<blockquote>Connected to <b>{chat.title}</b>.\n"
        f"Now use /cplay or /cvplay in this group to stream in the channel's voice chat.</blockquote>"
    )
