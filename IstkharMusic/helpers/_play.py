# ==============================================================================
# _play.py - Play Command Validator
# ==============================================================================
# Provides the @checkUB decorator to make sure everything is valid before 
# attempting to play a song (checks permissions, queue limits, chat type, etc).
# ==============================================================================

import asyncio

from pyrogram import enums, errors, types

from IstkharMusic import app, applemusic, config, db, queue, spotify, yt


async def _sync_peer(client, chat_id, invite_link):
    """Assistant ke session me naye group ki pehchaan daalo."""
    for attempt in range(3):
        try:
            await client.resolve_peer(chat_id)
            return
        except Exception:
            pass
        try:
            if attempt == 0 and invite_link:
                await client.get_chat(invite_link)
            else:
                async for d in client.get_dialogs(limit=50):
                    if d.chat and d.chat.id == chat_id:
                        break
        except Exception:
            pass
        await asyncio.sleep(1)


async def _know_assistant(client) -> bool:
    """Bot ki session me assistant ki pehchaan daalo."""
    try:
        await app.resolve_peer(client.id)
        return True
    except Exception:
        pass
    username = getattr(client, "username", None)
    if not username:
        return False
    try:
        await app.resolve_peer(username)
        await app.resolve_peer(client.id)   # ab ID se bhi milna chahiye
        return True
    except Exception:
        return False


def checkUB(play):
    async def wrapper(_, m: types.Message):
        async def safe_reply(text):
            # Fallback to prevent crashing if the bot doesn't have message permissions
            try:
                return await m.reply_text(text)
            except (errors.ChatWriteForbidden, errors.ChatSendPlainForbidden):
                # Chat doesn't allow text messages - silently return
                return None
            except Exception:
                return None
        
        if not m.from_user:
            await safe_reply(m.lang["play_user_invalid"])
            return

        if m.chat.type != enums.ChatType.SUPERGROUP:
            await safe_reply(m.lang["play_chat_invalid"])
            return await app.leave_chat(m.chat.id)

        if not m.reply_to_message and (
            len(m.command) < 2 or (len(m.command)
                                   == 2 and m.command[1] == "-f")
        ):
            await safe_reply(m.lang["play_usage"])
            return

        # CPLAY: /cplay /cvplay /cplayforce /cvplayforce -> channel ke voice chat me chalao
        raw_cmd = m.command[0].lower()
        is_cplay = raw_cmd in ("cplay", "cvplay", "cplayforce", "cvplayforce")
        target_id = m.chat.id
        target_chat = m.chat
        if is_cplay:
            channel_id = await db.get_cplay(m.chat.id)
            if not channel_id:
                await safe_reply(
                    "<blockquote>No channel is connected. Admins can connect one with "
                    "<code>/channelplay [channel username or id]</code>.</blockquote>"
                )
                return
            try:
                target_chat = await app.get_chat(channel_id)
                target_id = channel_id
            except Exception:
                await safe_reply(
                    "<blockquote>I can't reach the connected channel. Make sure I am an admin there.</blockquote>"
                )
                return
        base_cmd = raw_cmd[1:] if is_cplay else raw_cmd

        if len(queue.get_queue(target_id)) >= config.QUEUE_LIMIT:
            await safe_reply(m.lang["play_queue_full"].format(config.QUEUE_LIMIT))
            return

        command = base_cmd
        force = command.endswith("force") or (
            len(m.command) > 1 and m.command[1] == "-f"
        )

        video_requested = command.startswith("v")
        if video_requested and not await db.get_vplay_enabled():
            await safe_reply(m.lang["play_video_disabled"])
            return
        video = video_requested
        
        url = yt.url(m)
        # Only validate URL if not replying to media (Telegram files have t.me URLs)
        if url and not m.reply_to_message and not (yt.valid(url) or spotify.valid(url) or applemusic.valid(url)):
            return await m.reply_text(m.lang["play_unsupported"])

        play_mode = await db.get_play_mode(m.chat.id)
        if play_mode or force:
            adminlist = await db.get_admins(m.chat.id)
            if (
                m.from_user.id not in adminlist
                and not await db.is_auth(m.chat.id, m.from_user.id)
                and not m.from_user.id in app.sudoers
            ):
                await safe_reply(m.lang["play_admin"])
                return

        if target_id not in db.active_calls:
            client = await db.get_client(target_id)
            try:
                try:
                    member = await app.get_chat_member(target_id, client.id)
                except errors.PeerIdInvalid:
                    # Bot is assistant ko pehchanta hi nahi (nayi session / naya server).
                    # Ek baar username se pehchan karao, warna neeche wale invite raste se
                    # assistant ko group me laao (tab bot use apne aap dekh lega).
                    if not await _know_assistant(client):
                        raise errors.UserNotParticipant
                    member = await app.get_chat_member(target_id, client.id)
                if member.status in [
                    enums.ChatMemberStatus.BANNED,
                    enums.ChatMemberStatus.RESTRICTED,
                ]:
                    try:
                        await app.unban_chat_member(
                            chat_id=target_id, user_id=client.id
                        )
                    except:
                        await safe_reply(
                            m.lang["play_banned"].format(
                                app.name,
                                client.id,
                                client.mention,
                                f"@{client.username}" if client.username else None,
                            )
                        )
                        return
            except errors.ChatAdminRequired:
                await safe_reply(
                    f"<blockquote><b>🔐 Bot Admin Required</b></blockquote>\n\n"
                    f"<blockquote>To play music in this chat, I need to be an <b>administrator</b>.\n\n"
                    f"<b>Required permissions:</b>\n"
                    f"• Manage Voice Chats\n"
                    f"• Invite Users via Link\n"
                    f"• Delete Messages\n\n"
                    f"Please promote me as admin with the required permissions.</blockquote>"
                )
                return
            except (errors.UserNotParticipant, errors.ChannelPrivate):  # naye Telegram me assistant bahar ho to ChannelPrivate bhi aata hai
                if target_chat.username:
                    invite_link = target_chat.username
                    try:
                        await client.resolve_peer(invite_link)
                    except:
                        pass
                else:
                    try:
                        invite_link = (await app.get_chat(target_id)).invite_link
                        if not invite_link:
                            invite_link = await app.export_chat_invite_link(target_id)
                    except errors.ChatAdminRequired:
                        await safe_reply(
                            f"<blockquote><b>🔐 Bot Admin Required</b></blockquote>\n\n"
                            f"<blockquote>To play music in this chat, I need to be an <b>administrator</b>.\n\n"
                            f"<b>Required permissions:</b>\n"
                            f"• Manage Voice Chats\n"
                            f"• Invite Users via Link\n"
                            f"• Delete Messages\n\n"
                            f"Please promote me as admin with the required permissions.</blockquote>"
                        )
                        return

                    except Exception as ex:
                        await safe_reply(
                            m.lang["play_invite_error"].format(
                                type(ex).__name__)
                        )
                        return

                umm = await safe_reply(m.lang["play_invite"].format(app.name))
                if umm:
                    await asyncio.sleep(2)
                try:
                    await client.join_chat(invite_link)
                except errors.UserAlreadyParticipant:
                    pass
                except errors.InviteRequestSent:
                    try:
                        await client.approve_chat_join_request(target_id, client.id)
                    except errors.ChatAdminRequired:
                        if umm:
                            try:
                                await umm.edit_text(
                                    f"<blockquote><b>🔐 Bot Admin Required</b></blockquote>\n\n"
                                    f"<blockquote>To play music in this chat, I need to be an <b>administrator</b>.\n\n"
                                    f"<b>Required permissions:</b>\n"
                                    f"• Manage Voice Chats\n"
                                    f"• Invite Users via Link\n"
                                    f"• Delete Messages\n\n"
                                    f"Please promote me as admin with the required permissions.</blockquote>"
                                )
                            except:
                                pass
                        return
                    except Exception as ex:
                        if umm:
                            try:
                                await umm.edit_text(
                                    m.lang["play_invite_error"].format(
                                        type(ex).__name__)
                                )
                            except:
                                pass
                        return
                except errors.ChatAdminRequired:
                    if umm:
                        try:
                            await umm.edit_text(
                                f"<blockquote><b>🔐 Bot Admin Required</b></blockquote>\n\n"
                                f"<blockquote>To play music in this chat, I need to be an <b>administrator</b>.\n\n"
                                f"<b>Required permissions:</b>\n"
                                f"• Manage Voice Chats\n"
                                f"• Invite Users via Link\n"
                                f"• Delete Messages\n\n"
                                f"Please promote me as admin with the required permissions.</blockquote>"
                            )
                        except:
                            pass
                    return
                except Exception as ex:
                    if umm:
                        try:
                            await umm.edit_text(
                                m.lang["play_invite_error"].format(type(ex).__name__)
                            )
                        except:
                            pass
                    return

                if umm:
                    try:
                        await umm.delete()
                    except:
                        pass
                await _sync_peer(client, target_id, invite_link)
            else:
                # assistant pehle se group me hai, par bot restart ke baad uski session
                # group ko bhool sakti hai (CHANNEL_INVALID). Yahan dobara pehchaan karao.
                try:
                    await client.resolve_peer(target_id)
                except Exception:
                    link = target_chat.username
                    if not link:
                        try:
                            link = (await app.get_chat(target_id)).invite_link
                            if not link:
                                link = await app.export_chat_invite_link(target_id)
                        except Exception:
                            link = None
                    await _sync_peer(client, target_id, link)

        try:
            await m.delete()
        except:
            pass

        setattr(m, "play_chat_id", target_id)
        return await play(_, m, force, url, video)

    return wrapper
