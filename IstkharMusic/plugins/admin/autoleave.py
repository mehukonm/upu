# ==============================================================================
# autoleave.py - Auto-Leave
# ==============================================================================
# Sudo command to toggle the auto-leave feature on or off. 
# If on, the assistant drops out of VC after 20 minutes of inactivity.
# ==============================================================================

from pyrogram import filters
from pyrogram.types import Message

from IstkharMusic import app, db


@app.on_message(
    filters.command(["autoleave"])
    & filters.group
    & ~app.bl_users
)
async def autoleave_command(_, m: Message) -> None:
    try:
        await m.delete()  # command message pehle delete
    except Exception:
        pass

    # Check if user is sudo user
    if not m.from_user or m.from_user.id not in app.sudoers:
        return await m.reply_text(
            "❌ Only sudo users can use this command."
        )
    
    # Check if subcommand is provided
    if len(m.command) < 2:
        current_status = await db.get_autoleave(m.chat.id)
        status_text = "Enabled" if current_status else "Disabled"
        return await m.reply_text(
            f"<blockquote>🔧 Auto leave status: {status_text}</blockquote>\n\n"
            "<blockquote><b>Usage:</b>\n"
            "• `/autoleave enable` - Enable auto leave\n"
            "• `/autoleave disable` - Disable auto leave</blockquote>\n\n"
            "<blockquote><i>When enabled, assistant will leave voice chat after 20 minutes "
            "If no users are listening.</i></blockquote>"
        )
    
    subcommand = m.command[1].lower()
    
    if subcommand in ("enable", "on"):
        await db.set_autoleave(m.chat.id, True)
        await m.reply_text(
            "✅ <blockquote>Auto leave enabled!</blockquote>\n\n"
            "<blockquote>Assistant will leave voice chat after <b>20 minutes</b> "
            "If no users are listening.</blockquote>"
        )
    elif subcommand in ("disable", "off"):
        await db.set_autoleave(m.chat.id, False)
        await m.reply_text(
            "✅ <blockquote>Auto leave disabled!</blockquote>\n\n"
            "<blockquote>Assistant will stay in voice chat even when no one is listening.</blockquote>"
        )
    else:
        await m.reply_text(
            "❌ <blockquote>Invalid subcommand!</blockquote>\n\n"
            "<blockquote><b>Usage:</b>\n"
            "• `/autoleave enable`\n"
            "• `/autoleave disable`</blockquote>"
        )
