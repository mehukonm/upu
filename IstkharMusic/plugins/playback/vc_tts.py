import os
import re
import uuid
import asyncio
import aiohttp
from gtts import gTTS
from pyrogram import filters, raw
from pyrogram.types import Message
from pytgcalls import types, exceptions
from ntgcalls import ConnectionNotFound

from IstkharMusic import app, db, logger, tune, userbot

ACTIVE_TTS_CHATS = set()
CALL_ID_TO_CHAT = {}
TTS_LOCKS = {}
RECENT_MSG_KEYS = set()

VC_TTS_DEFAULT_LANG = "bn"

TRANSLIT_URL = "https://inputtools.google.com/request"
_translit_cache: dict[tuple, str] = {}

CHAT_LANG: dict[int, str] = {}
LAST_LANG: dict[int, str] = {}

BANGLA_WORDS = {
    "ami", "amar", "amake", "amra", "tumi", "tomar", "tomake", "tomra", "apni",
    "apnar", "ache", "achi", "acho", "achen", "chilo", "chilam", "hobe", "hoye",
    "hoyeche", "hocche", "bhalo", "bhalobashi", "kemon", "kothay", "kobe", "keno",
    "korchi", "korbo", "korecho", "korle", "korte", "bolchi", "bolte", "khub",
    "onek", "ektu", "aar", "ebong", "theke", "jonno", "niye", "dekhi", "esho",
    "elo", "gelo", "khabo", "kheyecho", "shobai", "sobai", "bondhu", "didi",
    "dada", "nai", "naai", "hyan", "hya", "porechi", "bujhechi", "bujhi", "jani",
    "janina", "chai", "chao", "lagche", "lage", "ajke", "kalke", "ekhon",
    "tahole", "amader", "tomader", "oder", "eta", "ota", "ekta", "gaan", "shonao",
    "kaj", "naam",
}
HINDI_WORDS = {
    "main", "mai", "mujhe", "mera", "meri", "mere", "hum", "hamara", "tum",
    "tumhe", "tumhara", "aap", "aapka", "aapko", "woh", "yeh", "hai", "hain",
    "hoon", "tha", "thi", "kya", "kaise", "kaisa", "kyun", "kyu", "kahan",
    "kitna", "kitne", "karo", "karna", "karta", "karti", "raha", "rahi", "rahe",
    "nahi", "nahin", "lekin", "phir", "bahut", "thoda", "zyada", "abhi", "log",
    "chalo", "aao", "khana", "paani", "dost", "yaar", "mast", "haan", "han",
    "matlab", "kuch", "kuchh", "jaise", "sahi", "galat", "samjha", "samjhe",
    "batao", "bata", "suno", "hoga", "hogi", "karenge", "karunga", "mila",
    "diya", "liya", "gaya", "theek", "pasand", "baat", "karte", "kaam",
}
_SHARED_WORDS = BANGLA_WORDS & HINDI_WORDS
BANGLA_WORDS -= _SHARED_WORDS
HINDI_WORDS -= _SHARED_WORDS

VC_DEBUG = False


TTS_CACHE_DIR = "cache/tts"
os.makedirs(TTS_CACHE_DIR, exist_ok=True)


def get_tts_lock(chat_id: int) -> asyncio.Lock:
    if chat_id not in TTS_LOCKS:
        TTS_LOCKS[chat_id] = asyncio.Lock()
    return TTS_LOCKS[chat_id]


def cleanup_tts_chat(chat_id: int) -> None:
    ACTIVE_TTS_CHATS.discard(chat_id)
    CHAT_LANG.pop(chat_id, None)
    LAST_LANG.pop(chat_id, None)
    for cid, mapped_chat in list(CALL_ID_TO_CHAT.items()):
        if mapped_chat == chat_id:
            CALL_ID_TO_CHAT.pop(cid, None)


def _is_duplicate(key: str) -> bool:
    if key in RECENT_MSG_KEYS:
        return True
    RECENT_MSG_KEYS.add(key)
    if len(RECENT_MSG_KEYS) > 300:
        RECENT_MSG_KEYS.clear()
    return False


async def is_admin_or_owner(chat_id: int, user_id: int) -> bool:
    try:
        if user_id in app.sudoers:
            return True
        member = await app.get_chat_member(chat_id, user_id)
        return member.status.name in ("OWNER", "ADMINISTRATOR")
    except Exception:
        return False


def _clean_text_for_tts(text: str) -> str:
    text = re.sub(r"http\S+|www\.\S+", "", text)
    text = re.sub(r"[@#]", "", text)
    text = re.sub(r"[^\w\s\u0980-\u09FF\u0900-\u097F.,?!'-]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _detect_lang(text: str) -> str:
    if re.search(r"[\u0980-\u09FF]", text):
        return "bn"
    if re.search(r"[\u0900-\u097F]", text):
        return "hi"
    return "en"


def _roman_lang(text: str, chat_id: int | None = None) -> tuple[str, bool]:
    words = re.findall(r"[a-z]+", text.lower())
    bangla = sum(1 for w in words if w in BANGLA_WORDS)
    hindi = sum(1 for w in words if w in HINDI_WORDS)
    if bangla > hindi:
        return "bn", True
    if hindi > bangla:
        return "hi", True
    if chat_id is not None and LAST_LANG.get(chat_id):
        return LAST_LANG[chat_id], False
    return VC_TTS_DEFAULT_LANG, False


async def _romanized_to_script(text: str, lang: str) -> str:
    key = (lang, text)
    if key in _translit_cache:
        return _translit_cache[key]

    params = {
        "text": text, "itc": f"{lang}-t-i0-und", "num": "1",
        "cp": "0", "cs": "1", "ie": "utf-8", "oe": "utf-8",
    }
    try:
        timeout = aiohttp.ClientTimeout(total=8)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(TRANSLIT_URL, params=params) as resp:
                if resp.status != 200:
                    logger.warning("VC TTS: transliteration HTTP %s", resp.status)
                    return ""
                data = await resp.json(content_type=None)
    except Exception as error:
        logger.warning("VC TTS: transliteration fail (%s): %s", lang, error)
        return ""

    try:
        if not data or data[0] != "SUCCESS":
            return ""
        out = str(data[1][0][1][0]).strip()
    except (IndexError, KeyError, TypeError, ValueError):
        return ""
    if not out:
        return ""
    if len(_translit_cache) > 500:
        _translit_cache.clear()
    _translit_cache[key] = out
    return out


def _synthesize_tts_sync(text: str, lang: str, file_path: str) -> str:
    tts = gTTS(text=text, lang=lang, slow=False)
    tts.save(file_path)
    return file_path


async def generate_tts_audio(text: str, lang: str = "en") -> str:
    file_path = os.path.join(TTS_CACHE_DIR, f"tts_{uuid.uuid4().hex}.mp3")
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, _synthesize_tts_sync, text, lang, file_path)


_RESOLVED_TRIED: set = set()


async def _refresh_call_ids() -> None:
    for chat_id in list(ACTIVE_TTS_CHATS):
        try:
            client = await db.get_assistant(chat_id)
            if not client:
                continue
            ub = client.mtproto_client
            full_chat = await ub.invoke(
                raw.functions.channels.GetFullChannel(channel=await ub.resolve_peer(chat_id))
            )
            call = getattr(full_chat.full_chat, "call", None)
            if call is not None:
                CALL_ID_TO_CHAT[call.id] = chat_id
        except Exception as error:
            logger.debug("VC TTS: call_id refresh fail %s: %s", chat_id, error)
async def _route_vc_message(call_id, text: str) -> None:
    target = CALL_ID_TO_CHAT.get(call_id)
    if target is None and ACTIVE_TTS_CHATS and call_id not in _RESOLVED_TRIED:
        _RESOLVED_TRIED.add(call_id)
        if len(_RESOLVED_TRIED) > 200:
            _RESOLVED_TRIED.clear()
        await _refresh_call_ids()
        target = CALL_ID_TO_CHAT.get(call_id)

    if target is None or target not in ACTIVE_TTS_CHATS:
        logger.debug("VC TTS: call_id %s kisi chalu TTS group ka nahi - chhod diya", call_id)
        return
    await _speak_in_vc(target, text)


async def _speak_in_vc(chat_id: int, raw_text: str) -> None:
    logger.info("VCDBG: bolne ki koshish %s -> %.40s", chat_id, raw_text)
    if chat_id not in ACTIVE_TTS_CHATS:
        logger.warning("VCDBG: %s TTS list me nahi hai, chhod diya", chat_id)
        return

    cleaned_text = _clean_text_for_tts(raw_text)
    if not cleaned_text:
        return

    if len(cleaned_text) > 250:
        cleaned_text = cleaned_text[:250]

    lock = get_tts_lock(chat_id)
    async with lock:
        if chat_id not in ACTIVE_TTS_CHATS:
            return

        audio_path = None
        try:
            client = await db.get_assistant(chat_id)
            if not client:
                return

            tune._pending_transitions.add(chat_id)
            lang_code = _detect_lang(cleaned_text)
            if lang_code == "en":
                forced = CHAT_LANG.get(chat_id)
                if forced:
                    guess, sure = forced, True
                else:
                    guess, sure = _roman_lang(cleaned_text, chat_id)
                    if sure:
                        LAST_LANG[chat_id] = guess
                if guess in ("bn", "hi"):
                    native = await _romanized_to_script(cleaned_text, guess)
                    if native:
                        logger.info(
                            "VCDBG: lipi badli (%s%s) %r -> %r",
                            guess, "" if sure else ", andaza",
                            cleaned_text, native,
                        )
                        cleaned_text, lang_code = native, guess
                    else:
                        logger.warning("VCDBG: lipi nahi badal payi, angrezi me hi bolenge")

            logger.info("VCDBG: gTTS lang=%s text=%r", lang_code, cleaned_text)
            audio_path = await generate_tts_audio(cleaned_text, lang=lang_code)

            stream = types.MediaStream(
                media_path=audio_path,
                audio_parameters=types.AudioQuality.HIGH,
                audio_flags=types.MediaStream.Flags.REQUIRED,
                video_flags=types.MediaStream.Flags.IGNORE,
            )

            await client.play(
                chat_id=chat_id,
                stream=stream,
                config=types.GroupCallConfig(auto_start=True),
            )

            wait_sec = max(1.8, min(len(cleaned_text) * 0.11, 18.0))
            await asyncio.sleep(wait_sec)

        except (exceptions.NoActiveGroupCall, exceptions.NotInCallError, ConnectionNotFound):
            cleanup_tts_chat(chat_id)
        except Exception as e:
            logger.warning(f"TTS playback error in {chat_id}: {e}")
        finally:
            tune._pending_transitions.discard(chat_id)
            if audio_path and os.path.exists(audio_path):
                try:
                    os.remove(audio_path)
                except Exception:
                    pass


@app.on_message(filters.command(["joinvc"]) & filters.group)
async def join_vc_tts(_, message: Message):
    if not message.from_user:
        return

    chat_id = message.chat.id
    if not await is_admin_or_owner(chat_id, message.from_user.id):
        return await message.reply_text("❌ Only group admins or the owner can use this command.")

    lang_arg = message.command[1].lower() if len(message.command) > 1 else ""
    if lang_arg in ("bn", "hi", "en"):
        CHAT_LANG[chat_id] = lang_arg
    else:
        CHAT_LANG.pop(chat_id, None)

    if chat_id in ACTIVE_TTS_CHATS:
        return await message.reply_text("🎙️ **VC Speaking** is already active! Send messages inside the Video Chat message box or use `/say <text>`.")

    status_msg = await message.reply_text("⏳ Connecting assistant to the voice chat...")

    welcome_audio = None
    try:
        try:
            await tune.stop(chat_id)
        except Exception:
            pass

        client = await db.get_assistant(chat_id)
        if not client:
            return await status_msg.edit_text("❌ No assistant found for this chat.")

        try:
            ub = client.mtproto_client
            full_chat = await ub.invoke(
                raw.functions.channels.GetFullChannel(channel=await ub.resolve_peer(chat_id))
            )
            call = getattr(full_chat.full_chat, "call", None)
            if call is not None:
                CALL_ID_TO_CHAT[call.id] = chat_id
            else:
                logger.warning("VC TTS: %s ka call_id nahi mila (VC chalu hai?)", chat_id)
        except Exception as error:
            logger.warning("VC TTS: %s ka call_id padhne me dikkat: %s", chat_id, error)

        ACTIVE_TTS_CHATS.add(chat_id)
        tune._pending_transitions.add(chat_id)

        welcome_audio = await generate_tts_audio("VC speaking mode activated.", lang="en")
        stream = types.MediaStream(
            media_path=welcome_audio,
            audio_parameters=types.AudioQuality.HIGH,
            audio_flags=types.MediaStream.Flags.REQUIRED,
            video_flags=types.MediaStream.Flags.IGNORE,
        )

        await client.play(
            chat_id=chat_id,
            stream=stream,
            config=types.GroupCallConfig(auto_start=True),
        )

        await status_msg.edit_text(
            "✅ **VC Speaking has been activated!**\n\n"
            "• Type inside the **Video Chat Message box** to speak live.\n"
            "• Or use `/say <text>` in group chat.\n"
            "• Use `/leavevc` to disable."
        )
        await asyncio.sleep(2.5)

    except exceptions.NoActiveGroupCall:
        cleanup_tts_chat(chat_id)
        await status_msg.edit_text("❌ No active voice chat found in this group. Please start a voice chat first.")
    except Exception as e:
        cleanup_tts_chat(chat_id)
        logger.error(f"Error in /joinvc for {chat_id}: {e}", exc_info=True)
        await status_msg.edit_text(f"❌ Failed to join voice chat: `{str(e)[:80]}`")
    finally:
        tune._pending_transitions.discard(chat_id)
        if welcome_audio and os.path.exists(welcome_audio):
            try:
                os.remove(welcome_audio)
            except Exception:
                pass


@app.on_message(filters.command(["say"]) & filters.group)
async def say_vc_tts(_, message: Message):
    chat_id = message.chat.id
    if chat_id not in ACTIVE_TTS_CHATS:
        return await message.reply_text("❌ VC Speaking is not active. Use `/joinvc` first.")

    if len(message.command) < 2:
        return await message.reply_text("Usage: `/say Hello everyone`")

    text = message.text.split(None, 1)[1]
    asyncio.create_task(_speak_in_vc(chat_id, text))


@app.on_message(filters.command(["leavevc"]) & filters.group)
async def leave_vc_tts(_, message: Message):
    if not message.from_user:
        return

    chat_id = message.chat.id
    if not await is_admin_or_owner(chat_id, message.from_user.id):
        return await message.reply_text("❌ Only group admins or the owner can use this command.")

    cleanup_tts_chat(chat_id)

    try:
        client = await db.get_assistant(chat_id)
        if client:
            await client.leave_call(chat_id, close=False)
        await message.reply_text("👋 **VC Speaking has been deactivated** and the assistant has left the voice chat.")
    except (ConnectionNotFound, exceptions.NotInCallError):
        await message.reply_text("✅ **VC Speaking mode has been deactivated.**")
    except Exception as e:
        logger.error(f"Error in /leavevc for {chat_id}: {e}")
        await message.reply_text("❌ Failed to leave the voice chat.")


def _attach_vc_handlers(tg_client):
    client_name = getattr(tg_client, "name", None) or type(tg_client).__name__

    @tg_client.on_raw_update(group=1)
    async def _vc_debug_updates(client, update, users, chats):
        if not VC_DEBUG:
            return
        name = type(update).__name__
        if "GroupCall" not in name:
            return
        logger.info("VCDBG [%s] %s", client_name, name)
        if name in ("UpdateGroupCallMessage", "UpdateGroupCallEncryptedMessage"):
            logger.info("VCDBG [%s] poora update: %s", client_name, update)

    @tg_client.on_raw_update(group=15)
    async def _on_vc_raw_update(client, update, users, chats):
        if not ACTIVE_TTS_CHATS:
            return

        if isinstance(update, raw.types.UpdateGroupCallMessage):
            msg_obj = getattr(update, "message", None)
            content = getattr(msg_obj, "message", None) if msg_obj else None
            if isinstance(content, str):
                text = content
            else:
                text = getattr(content, "text", None)
            if not text or not isinstance(text, str) or text.startswith("/"):
                return

            call_obj = getattr(update, "call", None)
            call_id = getattr(call_obj, "id", None)
            msg_id = getattr(msg_obj, "id", None) or text

            if _is_duplicate(f"raw_call:{call_id}:{msg_id}"):
                return

            asyncio.create_task(_route_vc_message(call_id, text))


def _register_all_vc_listeners():
    _attach_vc_handlers(app)

    clients = list(getattr(userbot, "clients", []))
    if not clients:
        for attr in ("one", "two", "three", "four", "five"):
            c = getattr(userbot, attr, None)
            if c:
                clients.append(c)

    for ub in clients:
        _attach_vc_handlers(ub)
    logger.info("VC TTS: handler lage -> bot + %d assistant", len(clients))


_register_all_vc_listeners()
