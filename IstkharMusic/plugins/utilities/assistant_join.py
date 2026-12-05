# ==============================================================================
# assistant_join.py - /assistant
# ==============================================================================
# /assistant         : is chat ko kaunsa assistant serve kar raha hai
# /assistant change  : dusre assistant par switch (sirf admins, jab kuch play na ho raha ho)
# /assistantjoin     : is group ka assistant group me join ho jaye
# /assistantleave    : is group ka assistant group chhod de
# Teeno sirf group ke owner/admins (aur bot ke owner/sudo). Auth users NAHI.
# ==============================================================================

import asyncio

from pyrogram import enums, errors, filters, types

from IstkharMusic import app, db, lang, userbot
from IstkharMusic.helpers import admin_check


def _label(client) -> str:
    name = getattr(client, "name", "Assistant")
    uname = getattr(client, "username", None)
    return f"{name} (@{uname})" if uname else name


@app.on_message(filters.command(["assistant"]) & filters.group & ~app.bl_users)
@lang.language()
@admin_check
async def _assistant(_, m: types.Message):
    try:
        await m.delete()  # command message pehle delete
    except Exception:
        pass

    if not userbot.clients:
        return await m.reply_text("<blockquote>No assistant is running.</blockquote>")

    chat_id = m.chat.id
    sub = m.command[1].lower() if len(m.command) > 1 else ""

    if sub == "change":
        if len(userbot.clients) < 2:
            return await m.reply_text(
                "<blockquote>Only one assistant is configured. Add STRING_SESSION2 to switch.</blockquote>"
            )
        if await db.get_call(chat_id):
            return await m.reply_text(
                "<blockquote>Stop the current stream first, then change the assistant.</blockquote>"
            )
        old = await db.get_client(chat_id)
        for _ in range(10):
            await db.set_assistant(chat_id)
            if await db.get_client(chat_id) is not old:
                break
        new = await db.get_client(chat_id)
        return await m.reply_text(
            f"<blockquote>Assistant changed to {_label(new)}.</blockquote>"
        )

    current = await db.get_client(chat_id)
    await m.reply_text(
        f"<blockquote><b>Assistant of this chat:</b> {_label(current)}\n"
        f"Use <code>/assistant change</code> to switch (admins only).</blockquote>"
    )


BOT_ADMIN_NEEDED = (
    "<blockquote><b>🔐 I need admin rights here.</b>\n"
    "Please make me admin with <b>Invite Users via Link</b> and <b>Ban Users</b>, then try again.</blockquote>"
)


async def _del(m: types.Message) -> None:
    try:
        await m.delete()  # command message pehle delete
    except Exception:
        pass


@app.on_message(filters.command(["assistantjoin"]) & filters.group & ~app.bl_users)
@lang.language()
@admin_check
async def _assistant_join(_, m: types.Message):
    await _del(m)
    if not userbot.clients:
        return await m.reply_text("<blockquote>No assistant is running.</blockquote>")

    chat_id = m.chat.id
    client = await db.get_client(chat_id)
    who = _label(client)

    # pehle se group me hai? ban hai to unban
    try:
        member = await app.get_chat_member(chat_id, client.id)
        if member.status in (enums.ChatMemberStatus.BANNED, enums.ChatMemberStatus.RESTRICTED):
            try:
                await app.unban_chat_member(chat_id, client.id)
            except errors.ChatAdminRequired:
                return await m.reply_text(BOT_ADMIN_NEEDED)
        else:
            return await m.reply_text(f"<blockquote>✅ {who} is already in this group.</blockquote>")
    except errors.UserNotParticipant:
        pass
    except errors.ChatAdminRequired:
        return await m.reply_text(BOT_ADMIN_NEEDED)
    except Exception:
        pass

    # invite link: public group ka username, warna bot link banata hai
    try:
        if m.chat.username:
            link = m.chat.username
        else:
            link = (await app.get_chat(chat_id)).invite_link or await app.export_chat_invite_link(chat_id)
    except errors.ChatAdminRequired:
        return await m.reply_text(BOT_ADMIN_NEEDED)
    except Exception as ex:
        return await m.reply_text(f"<blockquote>❌ Could not get an invite link: {type(ex).__name__}</blockquote>")

    sent = await m.reply_text(f"<blockquote>⏳ Adding {who} to this group...</blockquote>")
    try:
        await client.join_chat(link)
    except errors.UserAlreadyParticipant:
        pass
    except errors.InviteRequestSent:
        # group me "approve new members" on hai -> bot khud approve kare
        try:
            await app.approve_chat_join_request(chat_id, client.id)
        except errors.ChatAdminRequired:
            return await sent.edit_text(BOT_ADMIN_NEEDED)
        except Exception as ex:
            return await sent.edit_text(f"<blockquote>❌ Join request could not be approved: {type(ex).__name__}</blockquote>")
    except errors.ChatAdminRequired:
        return await sent.edit_text(BOT_ADMIN_NEEDED)
    except errors.FloodWait as fw:
        return await sent.edit_text(f"<blockquote>⏳ Telegram limit hit. Try again after {fw.value} seconds.</blockquote>")
    except Exception as ex:
        return await sent.edit_text(f"<blockquote>❌ Assistant could not join: {type(ex).__name__}</blockquote>")

    try:
        await client.resolve_peer(chat_id)
    except Exception:
        pass
    await sent.edit_text(f"<blockquote>✅ {who} joined this group.</blockquote>")


@app.on_message(filters.command(["assistantleave"]) & filters.group & ~app.bl_users)
@lang.language()
@admin_check
async def _assistant_leave(_, m: types.Message):
    await _del(m)
    if not userbot.clients:
        return await m.reply_text("<blockquote>No assistant is running.</blockquote>")

    chat_id = m.chat.id
    if await db.get_call(chat_id):
        return await m.reply_text(
            "<blockquote>A song is playing. Stop it first with /stop, then use /assistantleave.</blockquote>"
        )

    client = await db.get_client(chat_id)
    who = _label(client)
    try:
        await client.leave_chat(chat_id)
    except errors.UserNotParticipant:
        return await m.reply_text(f"<blockquote>{who} is not in this group.</blockquote>")
    except Exception as ex:
        return await m.reply_text(f"<blockquote>❌ Assistant could not leave: {type(ex).__name__}</blockquote>")
    await m.reply_text(
        f"<blockquote>👋 {who} left this group.\nIt will join again automatically when someone uses /play.</blockquote>"
    )
