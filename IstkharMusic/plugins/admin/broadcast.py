# ==============================================================================
# broadcast.py - High-Capacity Mass Messaging with Instant & Delayed Queuing
# ==============================================================================
# Optimized for large-scale broadcasts with pagination, dynamic backoff,
# memory management, and intelligent queue scheduling with adaptive cool-down.
# ==============================================================================

import os
import asyncio
import logging
import time
from typing import List, Tuple, AsyncGenerator

from pyrogram import enums, errors, filters, types

from IstkharMusic import app, db, lang

logger = logging.getLogger(__name__)

# Global state management
broadcasting: bool = False
broadcast_queue: asyncio.Queue = asyncio.Queue()
queue_worker_task: asyncio.Task | None = None
last_broadcast_end_time: float = 0.0
COOL_DOWN_SECONDS: int = 3600  # 1 hour mandatory gap after a broadcast finishes


def ensure_queue_worker():
    """Initializes the background worker to process queued broadcasts."""
    global queue_worker_task
    if queue_worker_task is None or queue_worker_task.done():
        queue_worker_task = asyncio.create_task(_broadcast_queue_worker())


def _is_in_cooldown() -> Tuple[bool, int]:
    """Checks if the system is currently in the 1-hour mandatory cool-down window."""
    if last_broadcast_end_time <= 0:
        return False, 0
    elapsed = time.time() - last_broadcast_end_time
    if elapsed < COOL_DOWN_SECONDS:
        return True, int(COOL_DOWN_SECONDS - elapsed)
    return False, 0


async def _broadcast_queue_worker():
    """Background worker that processes queued broadcasts sequentially respecting cool-down."""
    global broadcasting, last_broadcast_end_time
    while True:
        work_item = await broadcast_queue.get()
        admin_user, command_name, message, flags, broadcast_text, dm_only, media_message, media_group = work_item

        sent = None
        success_groups = 0
        success_users = 0
        failed_logs: List[str] = []

        try:
            # Wait for remaining cool-down if a previous broadcast finished less than 1 hour ago
            in_cd, wait_time = _is_in_cooldown()
            if in_cd and wait_time > 0:
                try:
                    sent = await message.reply_text(
                        f"⏳ System is in cool-down mode. Broadcasting will automatically start in {wait_time // 60}m {wait_time % 60}s."
                    )
                except Exception:
                    pass
                await asyncio.sleep(wait_time)

            # Now mark broadcasting as active and start sending
            broadcasting = True
            if sent:
                try:
                    await sent.edit_text(message.lang["gcast_start"])
                except Exception:
                    sent = await message.reply_text(message.lang["gcast_start"])
            else:
                try:
                    sent = await message.reply_text(message.lang["gcast_start"])
                except Exception:
                    pass

            await _log_broadcast_start(message)
            await asyncio.sleep(3)

            success_groups, success_users, failed_logs = await _send_broadcast_optimized(
                text=broadcast_text,
                sent_message=sent,
                dm_only=dm_only,
                flags=flags,
                lang_dict=message.lang,
                media_message=media_message,
                media_group=media_group
            )

            # Start the 1-hour cool-down timer ONLY AFTER the broadcast finishes
            if success_groups > 0 or success_users > 0 or len(failed_logs) > 0:
                last_broadcast_end_time = time.time()

        except Exception as e:
            logger.error(f"Error during queued broadcast execution: {e}", exc_info=True)
        finally:
            broadcasting = False
            try:
                await _send_broadcast_completion_optimized(
                    message=message,
                    status_message=sent,
                    success_groups=success_groups,
                    success_users=success_users,
                    failed_logs=failed_logs,
                    media_message=media_message
                )
            except Exception as e:
                logger.error(f"Error finalizing broadcast completion: {e}")
            broadcast_queue.task_done()


@app.on_message(filters.command(["broadcast", "dmbroadcast"]) & app.sudo_filter)
@lang.language()
async def broadcast_message(_, message: types.Message) -> None:
    try:
        await message.delete()
    except Exception:
        pass

    ensure_queue_worker()

    media_message = None
    media_group = None
    if message.reply_to_message:
        media_message = message.reply_to_message
        if media_message.media_group_id:
            try:
                media_group = await _get_media_group(message.chat.id, media_message)
            except Exception:
                pass

    flags, broadcast_text = await _parse_broadcast_command(message.text)

    if not broadcast_text and not media_message:
        return await message.reply_text(message.lang["gcast_usage"])

    command_name = message.command[0].lower()
    dm_only = command_name == "dmbroadcast"

    queue_item = (message.from_user, command_name, message, flags, broadcast_text, dm_only, media_message, media_group)

    in_cd, remaining_cd = _is_in_cooldown()

    # Run immediately ONLY if no broadcast is active, queue is empty, and not in 1-hour cool-down
    if not broadcasting and broadcast_queue.empty() and not in_cd:
        await broadcast_queue.put(queue_item)
    else:
        position = broadcast_queue.qsize() + (1 if broadcasting else 0)
        if position == 0:
            position = 1

        if broadcasting:
            status_reason = (
                "A broadcast is currently running. Once it finishes and the mandatory "
                "1-hour cool-down period ends, your broadcast will automatically start."
            )
        else:
            mins, secs = divmod(remaining_cd, 60)
            status_reason = (
                f"The system is currently in its mandatory 1-hour cool-down period "
                f"(**{mins}m {secs}s** remaining). Your broadcast will automatically start right after."
            )

        queue_notification = (
            f"🚨 **Broadcast Queued Notice ({command_name.upper()})**\n\n"
            f"{status_reason}\n\n"
            f"📌 **Queue Position:** #{position}"
        )

        # Send immediate DM notification to the admin/owner
        if message.from_user:
            try:
                await app.send_message(chat_id=message.from_user.id, text=queue_notification)
            except Exception as e:
                logger.warning(f"Could not send DM notification to admin {message.from_user.id}: {e}")

        # Also send a brief confirmation in the current chat if it wasn't triggered in DM
        if message.chat.type != enums.ChatType.PRIVATE:
            try:
                await message.reply_text(
                    f"⏳ **Broadcast Queued (#{position})**\n"
                    f"Active broadcast running or in 1-hour cool-down. Check your DM for details."
                )
            except Exception:
                pass

        await broadcast_queue.put(queue_item)


@app.on_message(filters.command(["stop_gcast", "stop_broadcast"]) & app.sudo_filter)
@lang.language()
async def stop_broadcast(_, message: types.Message) -> None:
    try:
        await message.delete()
    except Exception:
        pass

    global broadcasting
    if not broadcasting and broadcast_queue.empty():
        return await message.reply_text(message.lang["gcast_inactive"])

    broadcasting = False
    while not broadcast_queue.empty():
        try:
            broadcast_queue.get_nowait()
            broadcast_queue.task_done()
        except asyncio.QueueEmpty:
            break

    try:
        log_msg = await app.send_message(
            chat_id=app.logger,
            text=message.lang["gcast_stop_log"].format(
                message.from_user.id, message.from_user.mention
            )
        )
        await log_msg.pin(disable_notification=False)
    except Exception as e:
        logger.warning(f"Failed to log/pin broadcast stop: {e}")

    await message.reply_text("🛑 Broadcast stopped and the remaining queue has been cleared.")


async def _get_chat_iterator(dm_only: bool) -> AsyncGenerator[int, None]:
    """Safely fetches chat and user IDs from MongoDB regardless of method naming convention."""
    seen_ids = set()

    if not dm_only:
        chats_data = []
        if hasattr(db, "get_served_chats"):
            chats_data = await db.get_served_chats()
        elif hasattr(db, "get_chats"):
            chats_data = await db.get_chats()
        elif hasattr(db, "stream_chats"):
            async for item in db.stream_chats():
                chats_data.append(item)

        for chat in chats_data:
            cid = chat.get("chat_id") if isinstance(chat, dict) else chat
            if cid and cid not in seen_ids:
                seen_ids.add(cid)
                yield int(cid)

    users_data = []
    if hasattr(db, "get_served_users"):
        users_data = await db.get_served_users()
    elif hasattr(db, "get_users"):
        users_data = await db.get_users()
    elif hasattr(db, "stream_users"):
        async for item in db.stream_users():
            users_data.append(item)

    for user in users_data:
        uid = user.get("user_id") if isinstance(user, dict) else user
        if uid and uid not in seen_ids:
            seen_ids.add(uid)
            yield int(uid)


async def _send_broadcast_optimized(
    text: str,
    sent_message: types.Message,
    dm_only: bool,
    flags: List[str],
    lang_dict: dict,
    media_message: types.Message | None = None,
    media_group: List[types.Message] = None,
) -> Tuple[int, int, List[str]]:
    global broadcasting

    success_groups = 0
    success_users = 0
    failed_logs = []
    processed_count = 0
    batch_size = 50

    async def _attempt_send(chat_id: int) -> Tuple[bool, bool, str | None]:
        is_group = str(chat_id).startswith("-100") or chat_id < 0
        try:
            if is_group:
                try:
                    chat = await app.get_chat(chat_id)
                    if chat.type == enums.ChatType.CHANNEL:
                        return True, False, "Skipped (Channel)"
                except Exception:
                    pass

            sent_obj = None
            if media_group:
                if "-copy" in flags:
                    media_list = []
                    for idx, msg in enumerate(media_group):
                        caption = text if (idx == 0 and text) else (msg.caption if idx == 0 else None)
                        if msg.photo:
                            fid = msg.photo.file_id if hasattr(msg.photo, 'file_id') else msg.photo[-1].file_id
                            media_list.append(types.InputMediaPhoto(media=fid, caption=caption))
                        elif getattr(msg, 'video', None):
                            media_list.append(types.InputMediaVideo(media=msg.video.file_id, caption=caption))
                        elif getattr(msg, 'audio', None):
                            media_list.append(types.InputMediaAudio(media=msg.audio.file_id, caption=caption))
                        elif getattr(msg, 'document', None):
                            media_list.append(types.InputMediaDocument(media=msg.document.file_id, caption=caption))
                    if media_list:
                        sent_objs = await app.send_media_group(chat_id=chat_id, media=media_list)
                        sent_obj = sent_objs[0] if sent_objs else None
                else:
                    sent_objs = []
                    for msg in media_group:
                        try:
                            fwd = await msg.forward(chat_id)
                            sent_objs.append(fwd)
                        except Exception:
                            continue
                    sent_obj = sent_objs[0] if sent_objs else None
            elif media_message:
                if "-copy" in flags:
                    caption = text if text else (media_message.caption or "")
                    cap_ents = None if text else (media_message.caption_entities or None)
                    if media_message.photo:
                        fid = media_message.photo.file_id if hasattr(media_message.photo, 'file_id') else media_message.photo[-1].file_id
                        sent_obj = await app.send_photo(chat_id=chat_id, photo=fid, caption=caption, caption_entities=cap_ents)
                    elif getattr(media_message, 'video', None):
                        sent_obj = await app.send_video(chat_id=chat_id, video=media_message.video.file_id, caption=caption, caption_entities=cap_ents)
                    elif getattr(media_message, 'audio', None):
                        sent_obj = await app.send_audio(chat_id=chat_id, audio=media_message.audio.file_id, caption=caption, caption_entities=cap_ents)
                    elif getattr(media_message, 'voice', None):
                        sent_obj = await app.send_voice(chat_id=chat_id, voice=media_message.voice.file_id, caption=caption, caption_entities=cap_ents)
                    elif getattr(media_message, 'document', None):
                        sent_obj = await app.send_document(chat_id=chat_id, document=media_message.document.file_id, caption=caption, caption_entities=cap_ents)
                    elif getattr(media_message, 'animation', None):
                        sent_obj = await app.send_animation(chat_id=chat_id, animation=media_message.animation.file_id, caption=caption, caption_entities=cap_ents)
                    elif getattr(media_message, 'sticker', None):
                        sent_obj = await app.send_sticker(chat_id=chat_id, sticker=media_message.sticker.file_id)
                    else:
                        msg_text = text if text else (media_message.text or media_message.caption or "")
                        msg_ents = None if text else (media_message.entities or media_message.caption_entities or None)
                        if msg_text:
                            sent_obj = await app.send_message(chat_id, msg_text, entities=msg_ents)
                        else:
                            return is_group, False, "Empty message content"
                else:
                    sent_obj = await media_message.forward(chat_id)
            else:
                sent_obj = await app.send_message(chat_id, text)

            if sent_obj and is_group:
                if "-pin" in flags:
                    try:
                        await sent_obj.pin(disable_notification=True)
                    except Exception:
                        pass
                elif "-pinloud" in flags:
                    try:
                        await sent_obj.pin(disable_notification=False)
                    except Exception:
                        pass

            return is_group, True, None

        except errors.FloodWait as fw:
            raise fw
        except errors.UserIsBlocked:
            return is_group, False, "User blocked bot"
        except errors.ChatWriteForbidden:
            return is_group, False, "No write permission"
        except (errors.ChannelPrivate, errors.PeerIdInvalid):
            if is_group and hasattr(db, "rm_chat"):
                try:
                    await db.rm_chat(chat_id)
                except Exception:
                    pass
            return is_group, False, "Chat inaccessible/removed"
        except Exception as ex:
            return is_group, False, f"{type(ex).__name__}: {str(ex)}"

    async for chat_id in _get_chat_iterator(dm_only):
        if not broadcasting:
            try:
                await sent_message.edit_text(lang_dict["gcast_stopped"].format(success_groups, success_users))
            except Exception:
                pass
            break

        processed_count += 1

        try:
            is_grp, success, err = await _attempt_send(chat_id)
            if success:
                if is_grp:
                    success_groups += 1
                else:
                    success_users += 1
            else:
                failed_logs.append(f"{chat_id} - {err}")
            await asyncio.sleep(0.3)
        except errors.FloodWait as fw:
            logger.warning(f"Broadcast FloodWait encountered: sleeping for {fw.value + 5} seconds.")
            try:
                await sent_message.edit_text(
                    f"⏳ Rate limit hit! Pausing for {fw.value + 5}s to protect bot status.\n\n"
                    f"Progress: {processed_count} processed."
                )
            except Exception:
                pass
            await asyncio.sleep(fw.value + 5)
            try:
                is_grp, success, err = await _attempt_send(chat_id)
                if success:
                    if is_grp:
                        success_groups += 1
                    else:
                        success_users += 1
                else:
                    failed_logs.append(f"{chat_id} (After Wait) - {err}")
            except Exception as retry_err:
                failed_logs.append(f"{chat_id} (After Wait) - {retry_err}")

        if processed_count % batch_size == 0 and sent_message:
            try:
                await sent_message.edit_text(
                    f"📤 Broadcasting in progress...\n\n"
                    f"Processed: ~{processed_count}\n"
                    f"✅ Groups: {success_groups}\n"
                    f"✅ Users: {success_users}"
                )
            except Exception:
                pass

    return success_groups, success_users, failed_logs


async def _parse_broadcast_command(text: str) -> Tuple[List[str], str]:
    if not text:
        return [], ""
    parts = text.split(None, 1)
    if len(parts) < 2:
        return [], ""
    remaining_text = parts[1]
    flags = []
    lines = remaining_text.split('\n')
    first_line_parts = lines[0].split()
    message_start_index = 0
    for i, part in enumerate(first_line_parts):
        if part.startswith('-'):
            flags.append(part)
            message_start_index = i + 1
        else:
            break
    if message_start_index > 0:
        first_line_without_flags = ' '.join(first_line_parts[message_start_index:])
        if len(lines) > 1:
            message_text = first_line_without_flags + '\n' + '\n'.join(lines[1:])
        else:
            message_text = first_line_without_flags
    else:
        message_text = remaining_text
    return flags, message_text.strip()


async def _get_media_group(chat_id: int, message: types.Message) -> List[types.Message]:
    if not message.media_group_id:
        return None
    media_group_id = message.media_group_id
    messages = []
    search_range = 20
    try:
        start_id = max(1, message.id - search_range)
        end_id = message.id + search_range
        for msg_id in range(start_id, end_id + 1):
            try:
                msg = await app.get_messages(chat_id, msg_id)
                if msg and hasattr(msg, 'media_group_id') and msg.media_group_id == media_group_id:
                    messages.append(msg)
            except Exception:
                continue
        messages.sort(key=lambda x: x.id)
        return messages if messages else None
    except Exception:
        return None


async def _log_broadcast_start(message: types.Message) -> None:
    try:
        log_message = await app.send_message(
            chat_id=app.logger,
            text=f"🚨 Broadcast Started by {message.from_user.mention} [{message.id}]\n\nContent:\n{message.text}"
        )
        try:
            await log_message.pin(disable_notification=False)
        except Exception:
            pass
    except Exception as e:
        logger.warning(f"Could not log broadcast start: {e}")


async def _send_broadcast_completion_optimized(
    message: types.Message,
    status_message: types.Message | None,
    success_groups: int,
    success_users: int,
    failed_logs: List[str],
    media_message: types.Message | None = None,
) -> None:
    media_type = "text"
    if media_message:
        if media_message.photo: media_type = "photo"
        elif getattr(media_message, 'video', None): media_type = "video"
        elif getattr(media_message, 'audio', None): media_type = "audio"
        elif getattr(media_message, 'document', None): media_type = "document"
        elif getattr(media_message, 'animation', None): media_type = "animation"
        elif getattr(media_message, 'sticker', None): media_type = "sticker"

    completion_text = message.lang["gcast_end"].format(success_groups, success_users)
    if media_message:
        completion_text += f"\n📎 Media type: {media_type}"

    if failed_logs:
        error_file = "broadcast_errors.txt"
        with open(error_file, "w", encoding="utf-8") as f:
            f.write("\n".join(failed_logs))
        try:
            if status_message:
                await status_message.reply_document(document=error_file, caption=completion_text)
            else:
                await message.reply_document(document=error_file, caption=completion_text)
        except Exception:
            pass
        if os.path.exists(error_file):
            os.remove(error_file)
    else:
        try:
            if status_message:
                await status_message.edit_text(completion_text)
            else:
                await message.reply_text(completion_text)
        except Exception:
            pass