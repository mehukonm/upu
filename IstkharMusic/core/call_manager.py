
import asyncio
import logging
import re
import time as time_module

from ntgcalls import ConnectionNotFound, TelegramServerError, TransportParseException
from pyrogram import enums, errors
from pyrogram.types import InputMediaPhoto, Message
from pytgcalls import PyTgCalls, exceptions, types
from pytgcalls.pytgcalls_session import PyTgCallsSession

from IstkharMusic import app, config, db, lang, logger, queue, userbot, yt
from IstkharMusic.helpers import Media, Track, buttons, thumb


class PyTgCallsErrorFilter(logging.Filter):
    def filter(self, record):
        msg = record.getMessage()
        if "UpdateGroupCall" in msg:
            return False
        if "Connection with chat id" in msg and "not found" in msg:
            return False
        if "invalid state" in msg.lower() and "set_exception" in msg:
            return False
        return True


def _parse_floodwait_seconds(fw: errors.FloodWait) -> int:
    wait_value = getattr(fw, "value", 1)
    if isinstance(wait_value, (int, float)):
        return max(1, int(wait_value))
    if isinstance(wait_value, str):
        try:
            return max(1, int(float(wait_value.strip())))
        except ValueError:
            return 1
    return 1


class CallsUtils:
    def __init__(self, controller):
        self.controller = controller

    async def edit_media_with_retry(self, message: Message, media_obj: InputMediaPhoto, reply_markup):
        try:
            return await message.edit_media(media=media_obj, reply_markup=reply_markup)
        except errors.FloodWait as fw:
            await asyncio.sleep(_parse_floodwait_seconds(fw) + 1)
            try:
                return await message.edit_media(media=media_obj, reply_markup=reply_markup)
            except Exception:
                return None
        except errors.MessageNotModified:
            return None
        except Exception:
            return None

    async def send_photo_with_retry(self, chat_id: int, photo, caption: str, reply_markup):
        try:
            return await app.send_photo(
                chat_id=chat_id,
                photo=photo,
                caption=caption,
                reply_markup=reply_markup,
            )
        except errors.FloodWait as fw:
            await asyncio.sleep(_parse_floodwait_seconds(fw) + 1)
            try:
                return await app.send_photo(
                    chat_id=chat_id,
                    photo=photo,
                    caption=caption,
                    reply_markup=reply_markup,
                )
            except Exception:
                return None
        except Exception:
            return None


class CallsManager:
    def __init__(self, controller):
        self.controller = controller

    async def boot(self) -> None:
        PyTgCallsSession.notice_displayed = True
        for ub in userbot.clients:
            client = PyTgCalls(ub)
            await self.decorators(client)
            await client.start()
            self.controller.clients.append(client)
        logger.info("📞 PyTgCalls client(s) started.")

    async def ping(self) -> float:
        if not self.controller.clients:
            return 0.0
        pings = [client.ping for client in self.controller.clients]
        return round(sum(pings) / len(pings), 2)

    async def decorators(self, client: PyTgCalls) -> None:
        @client.on_update()
        async def update_handler(_, update: types.Update) -> None:
            try:
                if isinstance(update, types.StreamEnded):
                    if update.stream_type == types.StreamEnded.Type.AUDIO:
                        chat_id = update.chat_id
                        expected_index = self.controller._track_index.get(chat_id, 0)
                        if chat_id not in self.controller._pending_transitions:
                            self.controller._pending_transitions.add(chat_id)
                            task = asyncio.create_task(
                                self.controller._queue.play_next(chat_id, expected_index)
                            )
                            task.add_done_callback(
                                lambda _: self.controller._pending_transitions.discard(chat_id)
                            )
                elif isinstance(update, types.ChatUpdate):
                    if update.status in [
                        types.ChatUpdate.Status.KICKED,
                        types.ChatUpdate.Status.LEFT_GROUP,
                        types.ChatUpdate.Status.CLOSED_VOICE_CHAT,
                    ]:
                        await self.controller._controls.stop(update.chat_id)
            except (ConnectionNotFound, exceptions.NotInCallError, TelegramServerError):
                return
            except Exception as e:
                logger.debug(f"Ignoring update handler error: {e}")
class CallPlayer:
    def __init__(self, controller):
        self.controller = controller

    @staticmethod
    def _build_ffmpeg_params(
        media_path: str,
        is_video: bool,
        seek_time: int,
        audio_fx: str | None,
    ) -> str:
        is_remote = str(media_path).startswith(("http://", "https://"))
        parts: list[str] = []

        if is_remote:
            parts.append(
                "-reconnect 1 -reconnect_at_eof 1 -reconnect_streamed 1 "
                "-reconnect_delay_max 5 -rw_timeout 15000000"
            )

        parts.append("-thread_queue_size 1024")
        parts.append("-fflags +genpts+discardcorrupt")
        parts.append("-probesize 10M -analyzeduration 5M")

        if is_video and seek_time > 1:
            parts.append(f"-ss {seek_time}")
        elif not is_video and seek_time > 0:
            parts.append(f"-ss {seek_time}")

        if not is_video:
            parts.append("-vn -sn -dn -threads 2")
            smooth = "aresample=async=1:first_pts=0"
            chain = f"{smooth},{audio_fx}" if audio_fx else smooth
            parts.append(f'-filter_complex "{chain}"')

        return " ".join(parts)

    @staticmethod
    def _build_now_playing_ui(chat_id: int, media: Media | Track, _lang: dict):
        text = _lang["play_media"].format(
            media.url,
            media.title,
            media.duration,
            media.user,
        )
        if getattr(media, "playlist_name", None):
            pl_url = getattr(media, "playlist_url", None)
            pl_type = getattr(media, "playlist_type", None)
            if pl_type == "album":
                label = "Album"
            elif pl_type == "artist":
                label = "Artist"
            else:
                label = "Playlist"

            if pl_url:
                pl_display = f"<a href={pl_url}>{media.playlist_name}</a>"
            else:
                pl_display = media.playlist_name

            text = text.replace(
                "➤ <b>Duration :</b>",
                f"➤ <b>{label} :</b> {pl_display}\n➤ <b>Duration :</b>",
            )

        if not getattr(media, "is_live", False) and getattr(media, "duration_sec", 0):
            played = media.time
            duration = media.duration_sec
            bar_length = 12
            percentage = 0 if duration == 0 else min((played / duration) * 100, 100)
            filled = int(round(bar_length * percentage / 100))
            timer_bar = "—" * filled + "●" + "—" * (bar_length - filled)
            fmt = "%H:%M:%S" if duration >= 3600 else "%M:%S"
            played_time = time_module.strftime(fmt, time_module.gmtime(played))
            total_time = time_module.strftime(fmt, time_module.gmtime(duration))
            timer_text = f"{played_time} {timer_bar} {total_time}"
            keyboard = buttons.controls(chat_id, timer=timer_text)
        else:
            keyboard = buttons.controls(chat_id)

        return text, keyboard

    async def play_media(
        self,
        chat_id: int,
        message: Message | None,
        media: Media | Track,
        seek_time: int = 0,
    ) -> None:
        async with self.controller.get_lock(chat_id):
            await self._play_media_impl(chat_id, message, media, seek_time)

    async def _play_media_impl(
        self,
        chat_id: int,
        message: Message | None,
        media: Media | Track,
        seek_time: int = 0,
    ) -> None:
        seek_time = max(0, seek_time)

        client = await db.get_assistant(chat_id)
        _lang = await lang.get_lang(chat_id)
        await db.get_autoplay(chat_id)

        media_id = str(getattr(media, "id", "") or "")
        current_path = str(media.file_path or "")
        needs_stream_url = (
            bool(re.fullmatch(r"[A-Za-z0-9_-]{11}", media_id))
            and (not current_path or current_path.startswith(("http://", "https://")))
        )
        audio_stream_url = None

        if needs_stream_url:
            is_live = getattr(media, "is_live", False)
            is_video = getattr(media, "video", False)
            lock = self.controller.get_lock(chat_id)
            current_session = self.controller._session_gen.get(chat_id, 0)
            lock.release()
            try:
                stream_pair = getattr(yt, "stream_pair", None)
                if stream_pair:
                    fresh_url, audio_stream_url = await stream_pair(
                        media.id, is_live=is_live, video=is_video,
                    )
                else:
                    fresh_url = await yt.stream_url(
                        media.id, is_live=is_live, video=is_video,
                    )
            finally:
                await lock.acquire()

            if fresh_url:
                media.file_path = fresh_url

            if self.controller._session_gen.get(chat_id, 0) != current_session:
                logger.info(f"Session invalidated during stream URL fetch for {chat_id}")
                return

        if not media.file_path:
            if message:
                await message.edit_text(_lang["error_no_file"].format(config.SUPPORT_CHAT))
            else:
                logger.error(f"No stream URL for media in {chat_id}")
            return

        if config.THUMB_GEN and isinstance(media, Track):
            if not getattr(media, "thumbnail", None) and re.fullmatch(r"[A-Za-z0-9_-]{11}", media.id):
                media.thumbnail = f"https://i.ytimg.com/vi/{media.id}/hqdefault.jpg"
            _thumb = await thumb.generate(media)
        else:
            _thumb = config.DEFAULT_THUMB

        try:
            chat = await app.get_chat(chat_id)
            if chat.type not in [enums.ChatType.SUPERGROUP, enums.ChatType.GROUP, enums.ChatType.CHANNEL]:
                logger.error(f"Invalid chat type for {chat_id}: {chat.type}")
                if message:
                    await message.edit_text("❌ Can only play in groups.")
                return
        except errors.RPCError:
            raise

        is_video = getattr(media, "video", False)

        audio_fx = None
        if not is_video:
            from IstkharMusic.helpers._audio_effects import build_filter
            audio_fx = build_filter(db.effects.get(chat_id))

        ffmpeg_params = self._build_ffmpeg_params(
            media_path=media.file_path,
            is_video=is_video,
            seek_time=seek_time,
            audio_fx=audio_fx,
        )

        video_flags = (
            types.MediaStream.Flags.AUTO_DETECT
            if is_video
            else types.MediaStream.Flags.IGNORE
        )

        kwargs = {
            "media_path": media.file_path,
            "audio_path": audio_stream_url or media.file_path,
            "audio_parameters": types.AudioQuality.HIGH,
            "audio_flags": types.MediaStream.Flags.REQUIRED,
            "video_flags": video_flags,
            "ffmpeg_parameters": ffmpeg_params,
        }

        if is_video:
            h = config.VIDEO_MAX_HEIGHT or 720
            if h <= 360:
                w, fps = 640, 15
            elif h <= 480:
                w, fps = 854, 20
            elif h <= 720:
                w, fps = 1280, 25
            else:
                w, fps = 1920, 30
            kwargs["video_parameters"] = types.raw.VideoParameters(
                width=w, height=h, frame_rate=fps,
            )

        stream = types.MediaStream(**kwargs)

        media.time = seek_time if seek_time else 1
        ui_text, ui_keyboard = (
            self._build_now_playing_ui(chat_id, media, _lang)
            if not seek_time
            else (None, None)
        )

        already_in_call = await db.get_call(chat_id)
        if not already_in_call:
            try:
                await client.leave_call(chat_id, close=False)
                await asyncio.sleep(0.5)
            except (ConnectionNotFound, exceptions.NotInCallError):
                pass
            except Exception as e:
                logger.debug(f"Error leaving call for ghost stream prevention in {chat_id}: {e}")

        max_retries = 3
        retry_delay = 1

        try:
            for attempt in range(max_retries):
                try:
                    await client.play(
                        chat_id=chat_id,
                        stream=stream,
                        config=types.GroupCallConfig(auto_start=True),
                    )
                    break
                except (exceptions.NoActiveGroupCall, errors.RPCError) as e:
                    error_msg = str(e)
                    if "GROUPCALL_INVALID" in error_msg or "GROUPCALL" in error_msg or isinstance(e, exceptions.NoActiveGroupCall):
                        if attempt < max_retries - 1:
                            logger.debug(
                                f"Group call transitioning for {chat_id}, retrying in {retry_delay}s... (attempt {attempt + 1}/{max_retries})"
                            )
                            try:
                                await client.leave_call(chat_id, close=False)
                            except Exception:
                                pass
                            await asyncio.sleep(retry_delay)
                            continue
                        raise
                    raise
                except TransportParseException:
                    if attempt < max_retries - 1:
                        logger.debug(
                            f"Transport not found for {chat_id}, retrying... (attempt {attempt + 1}/{max_retries})"
                        )
                        try:
                            await client.leave_call(chat_id, close=False)
                        except Exception:
                            pass
                        await asyncio.sleep(retry_delay + 1)
                        continue
                    raise
                except Exception as e:
                    error_msg = str(e).lower()
                    if "cannot be initialized more than once" in error_msg or "connection" in error_msg:
                        if attempt < max_retries - 1:
                            logger.debug(
                                f"Connection error for {chat_id}, leaving and retrying... (attempt {attempt + 1}/{max_retries})"
                            )
                            try:
                                await client.leave_call(chat_id, close=False)
                                await asyncio.sleep(retry_delay)
                            except Exception:
                                pass
                            continue
                        raise
                    raise

            if not seek_time:
                await db.add_call(chat_id)
                await asyncio.sleep(0.4)

                if message:
                    try:
                        await message.delete()
                    except Exception:
                        pass

                lock = self.controller.get_lock(chat_id)
                current_session = self.controller._session_gen.get(chat_id, 0)
                sent_photo = None
                lock.release()
                try:
                    sent_photo = await self.controller._utils.send_photo_with_retry(
                        chat_id=chat_id,
                        photo=_thumb,
                        caption=ui_text,
                        reply_markup=ui_keyboard,
                    )
                finally:
                    await lock.acquire()

                if self.controller._session_gen.get(chat_id, 0) != current_session:
                    logger.info(f"Session invalidated during send_photo for {chat_id}")
                    if sent_photo:
                        try:
                            await sent_photo.delete()
                        except Exception:
                            pass
                    return

                if sent_photo:
                    media.message_id = sent_photo.id

        except FileNotFoundError:
            if message:
                try:
                    await message.edit_text(_lang["error_no_file"].format(config.SUPPORT_CHAT))
                except Exception:
                    pass
            await self.controller._queue._play_next_impl(chat_id)
        except exceptions.NoActiveGroupCall:
            await self.controller._controls._stop_impl(chat_id)
            if message:
                try:
                    await message.edit_text(_lang["error_vc_disabled"])
                except Exception:
                    pass
        except errors.RPCError as e:
            error_str = str(e)

            if any(x in error_str for x in ["CHAT_ADMIN_REQUIRED", "phone.CreateGroupCall", "GROUPCALL_FORBIDDEN", "GROUPCALL_CREATE_FORBIDDEN", "VOICE_MESSAGES_FORBIDDEN"]):
                await self.controller._controls._stop_impl(chat_id)
                if message:
                    try:
                        await message.edit_text(_lang["error_vc_disabled"])
                    except Exception:
                        pass
            elif "GROUPCALL_INVALID" in error_str or "GROUPCALL" in error_str:
                await self.controller._controls._stop_impl(chat_id)
                if message:
                    try:
                        await message.edit_text(_lang["error_no_call"])
                    except Exception:
                        pass
            else:
                logger.error(f"RPC error in play_media for {chat_id}: {e}")
                await self.controller._controls._stop_impl(chat_id)
        except exceptions.NoAudioSourceFound:
            if message:
                try:
                    await message.edit_text(_lang["error_no_audio"])
                except Exception:
                    pass
            await self.controller._queue._play_next_impl(chat_id)
        except TransportParseException:
            logger.warning(f"Transport not found for {chat_id} after retries, stopping.")
            await self.controller._controls._stop_impl(chat_id)
            if message:
                try:
                    await message.edit_text(_lang["error_no_call"])
                except Exception:
                    pass
        except (ConnectionNotFound, TelegramServerError):
            await self.controller._controls._stop_impl(chat_id)
            if message:
                try:
                    await message.edit_text(_lang["error_tg_server"])
                except Exception:
                    pass
        except TimeoutError as e:
            error_msg = str(e)
            logger.warning(f"⏱️ Timeout joining voice chat {chat_id}: {error_msg}")
            await self.controller._controls._stop_impl(chat_id)
            if message:
                try:
                    await message.edit_text(
                        "⏱️ <b>Connection timed out!</b>\n\n"
                        "<blockquote>Failed to join voice chat. Please check your network and try again.</blockquote>"
                    )
                except Exception:
                    pass
            await asyncio.sleep(2)
            await self.controller._queue._play_next_impl(chat_id)
        except Exception as e:
            logger.error(f"Unexpected error in play_media for {chat_id}: {e}", exc_info=True)
            await self.controller._controls._stop_impl(chat_id)
            if message:
                try:
                    await message.edit_text(f"❌ Playback error: {str(e)[:100]}")
                except Exception:
                    pass
class CallControls:
    def __init__(self, controller):
        self.controller = controller

    async def pause(self, chat_id: int) -> bool:
        async with self.controller.get_lock(chat_id):
            client = await db.get_assistant(chat_id)
            try:
                await client.pause(chat_id)
                await db.playing(chat_id, paused=True)
                return True
            except (ConnectionNotFound, exceptions.NotInCallError):
                await db.playing(chat_id, paused=False)
                await db.remove_call(chat_id)
                queue.clear(chat_id)
                logger.warning(f"Pause requested but assistant not in call for {chat_id}, syncing state")
                return False
            except Exception as e:
                await db.playing(chat_id, paused=False)
                logger.error(f"Pause failed for {chat_id}: {e}")
                return False

    async def resume(self, chat_id: int) -> bool:
        async with self.controller.get_lock(chat_id):
            client = await db.get_assistant(chat_id)
            try:
                await client.resume(chat_id)
                await db.playing(chat_id, paused=False)
                return True
            except (ConnectionNotFound, exceptions.NotInCallError):
                await db.playing(chat_id, paused=False)
                await db.remove_call(chat_id)
                queue.clear(chat_id)
                logger.warning(f"Resume requested but assistant not in call for {chat_id}, syncing state")
                return False
            except Exception as e:
                logger.error(f"Resume failed for {chat_id}: {e}")
                return False

    async def stop(self, chat_id: int) -> None:
        async with self.controller.get_lock(chat_id):
            await self._stop_impl(chat_id)

    async def _stop_impl(self, chat_id: int) -> None:
        self.controller._session_gen[chat_id] = self.controller._session_gen.get(chat_id, 0) + 1
        client = await db.get_assistant(chat_id)

        try:
            queue.clear(chat_id)
            db.effects.pop(chat_id, None)
            await db.remove_call(chat_id)
        except Exception as e:
            logger.warning(f"Error clearing queue/call for {chat_id}: {e}")

        if not client:
            return

        try:
            await client.leave_call(chat_id, close=False)
            await asyncio.sleep(0.5)
        except (ConnectionNotFound, exceptions.NotInCallError):
            pass
        except Exception as e:
            error_msg = str(e).lower()
            if not any(ignore in error_msg for ignore in [
                "not in a call",
                "not in the group call",
                "groupcall_forbidden",
                "no active group call",
                "call was already stopped",
                "call already disconnected",
            ]):
                logger.warning(f"Error leaving call for {chat_id}: {e}")

    async def seek_stream(self, chat_id: int, seconds: int) -> bool:
        seconds = max(0, seconds)
        async with self.controller.get_lock(chat_id):
            try:
                if not await db.get_call(chat_id):
                    return False

                media = queue.get_current(chat_id)
                if not media or getattr(media, "is_live", False):
                    return False

                media.time = seconds

                msg = None
                if getattr(media, "message_id", 0):
                    try:
                        msg = await app.get_messages(chat_id, media.message_id)
                    except Exception:
                        msg = None

                if not msg:
                    _lang = await lang.get_lang(chat_id)
                    msg = await app.send_message(chat_id=chat_id, text=_lang["seeking"])

                await self.controller._player._play_media_impl(chat_id, msg, media, seek_time=seconds)
                return True
            except Exception as e:
                logger.warning(f"Seek stream failed for {chat_id}: {e}")
                return False


class CallQueue:
    def __init__(self, controller):
        self.controller = controller

    async def replay(self, chat_id: int) -> None:
        try:
            if not await db.get_call(chat_id):
                return

            media = queue.get_current(chat_id)
            if not media:
                return

            _lang = await lang.get_lang(chat_id)
            msg = await app.send_message(chat_id=chat_id, text=_lang["play_again"])
            await self.controller.play_media(chat_id, msg, media)
        except Exception as e:
            logger.error(f"Error in replay for {chat_id}: {e}", exc_info=True)

    async def play_next(self, chat_id: int, expected_index: int | None = None) -> None:
        lock = self.controller.get_lock(chat_id)
        try:
            async with lock:
                self.controller._pending_transitions.discard(chat_id)
                if expected_index is not None and self.controller._track_index.get(chat_id, 0) != expected_index:
                    logger.info(f"Skipping stale play_next for {chat_id}")
                    return

                self.controller._track_index[chat_id] = self.controller._track_index.get(chat_id, 0) + 1
                await self._play_next_impl(chat_id)
        finally:
            self.controller._pending_transitions.discard(chat_id)

    async def play_previous(self, chat_id: int) -> bool:
        lock = self.controller.get_lock(chat_id)
        async with lock:
            self.controller._pending_transitions.discard(chat_id)
            self.controller._track_index[chat_id] = self.controller._track_index.get(chat_id, 0) + 1

            media = queue.get_previous(chat_id)
            if not media:
                return False

            await self._play_next_impl(chat_id, is_previous=True)
            return True

    async def _play_next_impl(self, chat_id: int, is_previous: bool = False) -> None:
        try:
            if not await db.get_call(chat_id):
                return

            loop_mode = await db.get_loop(chat_id)

            if loop_mode == 1 and not is_previous:
                media = queue.get_current(chat_id)
                if media:
                    _lang = await lang.get_lang(chat_id)
                    try:
                        msg = await app.send_message(chat_id=chat_id, text=_lang["play_again"])
                        await self.controller._player._play_media_impl(chat_id, msg, media)
                    except errors.ChannelPrivate:
                        logger.warning(f"Bot removed from {chat_id}, cleaning up")
                        try:
                            await self.controller._controls._stop_impl(chat_id)
                        except (AttributeError, Exception) as leave_ex:
                            logger.debug(f"Could not leave call for {chat_id}: {leave_ex}")
                        await db.rm_chat(chat_id)
                    return

            last_media = queue.get_current(chat_id)
            if not is_previous:
                media = queue.get_next(chat_id)
            else:
                media = queue.get_current(chat_id)

            if not media and loop_mode == 10:
                queue.requeue_history(chat_id)
                all_items = queue.get_all(chat_id)
                if all_items:
                    first_track = all_items[0]
                    try:
                        msg = await app.send_message(chat_id=chat_id, text="🔁 Looping queue...")
                        if not first_track.file_path:
                            is_live = getattr(first_track, "is_live", False)
                            lock = self.controller.get_lock(chat_id)
                            current_session = self.controller._session_gen.get(chat_id, 0)
                            lock.release()
                            try:
                                first_track.file_path = await yt.stream_url(
                                    first_track.id,
                                    is_live=is_live,
                                    video=getattr(first_track, "video", False),
                                )
                            finally:
                                await lock.acquire()

                            if self.controller._session_gen.get(chat_id, 0) != current_session:
                                logger.info(f"Session invalidated during looping stream fetch for {chat_id}")
                                return
                            if queue.get_current(chat_id) != first_track:
                                logger.info(f"Queue altered during looping stream fetch for {chat_id}")
                                return
                        first_track.message_id = msg.id
                        await self.controller._player._play_media_impl(chat_id, msg, first_track)
                    except errors.ChannelPrivate:
                        logger.warning(f"Bot removed from {chat_id}, cleaning up")
                        await self.controller._controls._stop_impl(chat_id)
                        await db.rm_chat(chat_id)
                    return

            try:
                if not is_previous and last_media and getattr(last_media, "message_id", 0):
                    await app.edit_message_reply_markup(
                        chat_id=chat_id, message_id=last_media.message_id, reply_markup=None
                    )
                    last_media.message_id = 0
            except Exception as e:
                logger.debug(f"Could not clear old controls in {chat_id}: {e}")

            if not media and not is_previous:
                try:
                    from IstkharMusic.plugins.utilities.radio import radio_resume
                    if radio_resume(chat_id):
                        return
                except Exception as ex:
                    logger.debug(f"Radio hook skipped in {chat_id}: {ex}")

            if not media and not is_previous and await db.get_autoplay(chat_id):
                try:
                    from IstkharMusic.helpers._autoplay import autoplay
                    nxt = await autoplay.next_track(chat_id, last_media)
                    if nxt:
                        queue.add(chat_id, nxt)
                        media = queue.get_current(chat_id)
                except Exception as ex:
                    logger.warning(f"Autoplay failed in {chat_id}: {ex}")

            if not media:
                if config.QUEUE_END_MESSAGE:
                    _lang = await lang.get_lang(chat_id)
                    try:
                        await app.send_message(
                            chat_id=chat_id,
                            text=_lang.get(
                                "queue_end_message", "✅ Queue finished. Stream ended automatically."
                            ),
                        )
                    except Exception as e:
                        logger.debug(f"Could not send queue_end message in {chat_id}: {e}")
                return await self.controller._controls._stop_impl(chat_id)

            _lang = await lang.get_lang(chat_id)

            if not re.fullmatch(r"[A-Za-z0-9_-]{11}", media.id) or not getattr(media, "thumbnail", None):
                try:
                    is_spotify_track = getattr(media, "playlist_type", None) in ("playlist", "album", "artist")
                    resolved = await yt.search(media.id, 0, music=is_spotify_track)
                    if resolved:
                        media.id = resolved.id
                        if resolved.thumbnail:
                            media.thumbnail = resolved.thumbnail
                        if resolved.duration_sec:
                            media.duration_sec = resolved.duration_sec
                            media.duration = resolved.duration
                except Exception:
                    pass

            if not media.file_path:
                is_live = getattr(media, "is_live", False)
                lock = self.controller.get_lock(chat_id)
                current_session = self.controller._session_gen.get(chat_id, 0)
                lock.release()
                try:
                    media.file_path = await yt.stream_url(
                        media.id,
                        is_live=is_live,
                        video=getattr(media, "video", False),
                    )
                finally:
                    await lock.acquire()

                if self.controller._session_gen.get(chat_id, 0) != current_session:
                    logger.info(f"Session invalidated during play_next stream fetch for {chat_id}")
                    return
                if queue.get_current(chat_id) != media:
                    logger.info(f"Queue altered during play_next stream fetch for {chat_id}")
                    return
                if not media.file_path:
                    if len(queue.get_queue(chat_id)) > 1:
                        logger.warning(
                            f"Skipping unplayable track '{getattr(media, 'title', 'unknown')}' in {chat_id}"
                        )
                        return await self._play_next_impl(chat_id)
                    await self.controller._controls._stop_impl(chat_id)
                    try:
                        await app.send_message(
                            chat_id=chat_id,
                            text=_lang["error_no_file"].format(config.SUPPORT_CHAT),
                        )
                    except Exception:
                        pass
                    return

            try:
                msg = await app.send_message(chat_id=chat_id, text=_lang["play_next"])
            except errors.FloodWait as fw:
                logger.warning(
                    f"FloodWait in play_next for {chat_id}: skipping status message ({fw.value}s)"
                )
                msg = None
            except errors.ChannelPrivate:
                logger.warning(f"Bot removed from {chat_id}, cleaning up")
                await self.controller._controls._stop_impl(chat_id)
                await db.rm_chat(chat_id)
                return
            except Exception as e:
                logger.error(f"Failed to send play_next message for {chat_id}: {e}")
                msg = None

            media.message_id = msg.id if msg else 0
            if msg:
                await self.controller._player._play_media_impl(chat_id, msg, media)
            else:
                logger.info(f"Playing next track for {chat_id} without message update")
                await self.controller._player._play_media_impl(chat_id, None, media)

            pl_url = getattr(media, "playlist_url", None)
            pl_idx = getattr(media, "playlist_index", 0)
            pl_limit = getattr(config, "PLAYLIST_LIMIT", 30)
            pl_max = getattr(config, "PLAYLIST_MAX", 100)
            trigger_mod = max(1, pl_limit - 2) if pl_limit > 2 else 0
            if pl_url and pl_idx > 0 and pl_idx % pl_limit == (trigger_mod % pl_limit):
                next_offset = (pl_idx // pl_limit + 1) * pl_limit
                if next_offset < pl_max:
                    batch_limit = min(pl_limit, pl_max - next_offset)
                    asyncio.create_task(
                        self._fetch_next_playlist_batch(
                            chat_id=chat_id,
                            playlist_url=pl_url,
                            user=media.user,
                            offset=next_offset,
                            limit=batch_limit,
                        )
                    )
        except Exception as e:
            logger.error(f"Error in play_next for {chat_id}: {e}", exc_info=True)
            try:
                await self.controller._controls._stop_impl(chat_id)
            except Exception:
                pass

    async def _fetch_next_playlist_batch(
        self, chat_id: int, playlist_url: str, user: str, offset: int, limit: int = 30
    ) -> None:
        try:
            from IstkharMusic import spotify, queue
            if spotify.valid(playlist_url) and spotify.is_playlist(playlist_url):
                next_tracks = await spotify.playlist(limit, user, playlist_url, offset=offset)
                if next_tracks:
                    for track in next_tracks:
                        queue.add(chat_id, track)
                    logger.info(
                        f"📋 Autoloaded next {len(next_tracks)} playlist tracks (offset {offset}) for chat {chat_id}"
                    )
        except Exception as e:
            logger.debug(f"Could not autoload next playlist batch for {chat_id}: {e}")
