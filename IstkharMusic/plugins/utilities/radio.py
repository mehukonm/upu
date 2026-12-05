# ==============================================================================
# radio.py - 24/7 RADIO (asli radio jaisa)
# ==============================================================================
# /radio      : station chuno (8 buttons)      - group owner/admins + bot sudo
# /stopradio  : is group me radio band          - group owner/admins + bot sudo
#
# Asli radio jaisa:
#   - Har station ka EK hi timeline hai. Jitne bhi group ek station sun rahe hain,
#     sab ek hi waqt par ek hi gaana sunte hain. Beech me judne wala group gaana
#     wahin se sunta hai jahan baaki sun rahe hain.
#   - Station tabhi chalta hai jab koi group use sun raha ho (warna API credit bachta hai).
#   - Ek gaana ek baar download hota hai aur sab groups ke kaam aata hai.
#   - Har naye gaane par group me "Now on air" message.
#
# /play ke saath:
#   - Radio chalte waqt /play -> gaana queue me. Radio ka chalu gaana poora hone ke
#     baad /play wale gaane bajte hain (normal Now Playing ke saath).
#   - Queue khatam -> radio apne aap wapas, live position se.
#   - /end, /stop radio band nahi karte (sirf /stopradio).
#
# Gaana download aapki ShrutiBots API (yt.download) se. yt-dlp nahi.
# ==============================================================================

import asyncio
import html
import os
import random
import re
import time
from collections import deque

from pyrogram import StopPropagation, filters, types
from py_yt import VideosSearch
from pytgcalls import types as call_types

from IstkharMusic import app, db, lang, logger, queue, tune, yt
from IstkharMusic.helpers import Track, admin_check
from IstkharMusic.plugins.utilities.music_game import GAMES, _ensure_assistant

# ---- STATIONS (yahin se badlo / jodo) ------------------------------------------
# key: (naam, emoji, search queries, title/channel me ye shabd zaroori ho to)
STATIONS = {
    "hits": ("Bollywood Hits", "🔥", (
        "latest bollywood songs", "trending hindi songs", "new hindi songs",
        "bollywood hit songs this year", "top hindi songs instagram reels",
    ), None),
    "90s": ("90s Gold", "📼", (
        "90s bollywood hit songs", "kumar sanu hit songs", "udit narayan alka yagnik songs",
        "90s hindi romantic songs", "sonu nigam 90s songs",
    ), None),
    "romantic": ("Romantic", "💞", (
        "romantic hindi songs", "bollywood love songs", "hindi romantic songs jubin nautiyal",
        "romantic songs atif aslam", "hindi love songs new",
    ), None),
    "arijit": ("Arijit Special", "🎙", (
        "arijit singh hit songs", "arijit singh romantic songs", "arijit singh sad songs",
        "arijit singh new song", "arijit singh best songs",
    ), ("arijit",)),
    "sad": ("Sad & Broken", "💔", (
        "sad hindi songs", "broken heart hindi songs", "bollywood sad songs",
        "hindi sad songs new", "emotional hindi songs",
    ), None),
    "bengali": ("Bengali", "🪷", (
        "bengali superhit songs", "bengali romantic songs", "new bengali songs",
        "bengali movie songs", "bangla hit songs",
    ), None),
    "punjabi": ("Punjabi", "🥁", (
        "punjabi hit songs", "new punjabi songs", "punjabi party songs",
        "punjabi romantic songs", "diljit dosanjh songs",
    ), None),
    "classics": ("Old Classics", "🎞", (
        "kishore kumar hit songs", "lata mangeshkar hit songs", "mohammed rafi hit songs",
        "old hindi songs", "asha bhosle hit songs",
    ), None),
}
SONG_MIN_SEC, SONG_MAX_SEC = 120, 480
RECENT_MEMORY = 80            # station par itne pichle gaane dobara nahi
BLOCKED = (
    "jukebox", "mashup", "nonstop", "non stop", "non-stop", "lofi", "lo-fi", "slowed",
    "reverb", "8d", "remix", "playlist", "top 10", "top 20", "top 50", "back to back",
    "live", "cover", "karaoke", "instrumental", "ringtone", "status", "shorts", "medley",
    "mix", "full album", "collection", "hour", "hrs", "trailer", "teaser",
)
BLOCKED_RE = re.compile(r"(?<![a-z])(" + "|".join(re.escape(b) for b in BLOCKED) + r")(?![a-z])")
RADIO_USER = "📻 Radio"

# chat_id -> {"station": key, "state": "live" | "queue", "msg": message_id}
CHATS: dict[int, dict] = {}


# ---- station engine -------------------------------------------------------------
def _fmt(sec: float) -> str:
    sec = int(sec)
    return f"{sec // 60}:{sec % 60:02d}"


def _to_sec(text) -> int:
    if not isinstance(text, str) or ":" not in text:
        return 0
    sec = 0
    for part in text.split(":"):
        if not part.isdigit():
            return 0
        sec = sec * 60 + int(part)
    return sec


async def _probe(path: str) -> float:
    try:
        proc = await asyncio.create_subprocess_exec(
            "ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
        )
        out, _ = await proc.communicate()
        return float(out.decode().strip() or 0)
    except Exception:
        return 0.0


class Station:
    def __init__(self, key: str):
        self.key = key
        self.name, self.emoji, self.queries, self.must = STATIONS[key]
        self.listeners: set[int] = set()
        self.current: dict | None = None
        self.recent: deque = deque(maxlen=RECENT_MEMORY)
        self.task: asyncio.Task | None = None

    @property
    def label(self) -> str:
        return f"{self.emoji} {self.name}"

    def elapsed(self) -> float:
        return time.time() - self.current["started"] if self.current else 0.0

    def remaining(self) -> float:
        return self.current["dur"] - self.elapsed() if self.current else 0.0

    async def fetch(self) -> dict | None:
        """Station ke liye naya gaana: search -> API download -> duration."""
        queries = list(self.queries)
        random.shuffle(queries)
        for q in queries[:4]:
            try:
                res = await VideosSearch(q, limit=20).next()
            except Exception as ex:
                logger.info(f"Radio[{self.key}]: search failed '{q}': {ex}")
                continue
            items = []
            for it in (res or {}).get("result", []):
                vid, title = it.get("id"), it.get("title") or ""
                channel = (it.get("channel") or {}).get("name", "")
                dur = _to_sec(it.get("duration"))
                low = f"{title} {channel}".lower()
                if not vid or vid in self.recent or not SONG_MIN_SEC <= dur <= SONG_MAX_SEC:
                    continue
                if BLOCKED_RE.search(title.lower()):
                    continue
                if self.must and not any(w in low for w in self.must):
                    continue
                items.append({"id": vid, "title": title, "dur": dur,
                              "link": it.get("link") or f"https://youtu.be/{vid}"})
            random.shuffle(items)
            for song in items[:3]:
                self.recent.append(song["id"])
                try:
                    path = await yt.download(song["id"])
                except Exception as ex:
                    logger.warning(f"Radio[{self.key}]: stream URL failed {song['id']}: {ex}")
                    continue
                if not path:
                    logger.warning(f"Radio[{self.key}]: stream URL khali {song['id']}")
                # yt.download() ab FILE nahi, seedha stream URL lautata hai.
                # Pehle yahan os.path.exists() tha - URL par wo hamesha False hota
                # hai, isliye har gaana chhant jata tha aur station chup rehta tha.
                path = str(path or "")
                is_url = path.startswith(("http://", "https://"))
                if not path or (not is_url and not os.path.exists(path)):
                    continue
                # URL par ffprobe network se padhta hai (dheema). Search se mili
                # duration pehle se theek hai, isliye URL par probe nahi karte.
                real = 0.0 if is_url else await _probe(path)
                song["path"] = path
                song["dur"] = real if real > 30 else song["dur"]
                song["thumb"] = f"https://i.ytimg.com/vi/{song['id']}/hqdefault.jpg"
                return song
        return None

    def ensure_running(self) -> None:
        if not self.task or self.task.done():
            self.task = asyncio.create_task(self._loop())

    async def _loop(self) -> None:
        nxt: asyncio.Task | None = None
        fails = 0
        try:
            while self.listeners:
                song = await nxt if nxt else await self.fetch()
                nxt = None
                if not song:
                    fails += 1
                    if fails >= 3:
                        for chat in list(self.listeners):
                            await _stop_chat(chat, f"❌ {self.label} station is not available right now. Radio stopped.")
                        break
                    await asyncio.sleep(5)
                    continue
                fails = 0
                song["started"] = time.time()
                self.current = song
                await asyncio.gather(*(_on_new_song(chat, self) for chat in list(self.listeners)),
                                     return_exceptions=True)
                nxt = asyncio.create_task(self.fetch())     # agla gaana abhi se taiyar
                while self.listeners and self.remaining() > 0:
                    await asyncio.sleep(min(2.0, max(0.2, self.remaining())))
        except asyncio.CancelledError:
            raise
        except Exception as ex:
            logger.error(f"Radio[{self.key}] loop crashed: {ex}", exc_info=True)
        finally:
            if nxt and not nxt.done():
                nxt.cancel()
            self.current = None
            if self.listeners:      # band hote-hote koi naya group juda
                asyncio.get_event_loop().call_soon(self.ensure_running)


STATION_OBJS = {key: Station(key) for key in STATIONS}


# ---- group playback -------------------------------------------------------------
def _placeholder(st: Station, song: dict) -> Track:
    """Queue ka 'abhi baj raha' slot, taaki /play wala gaana radio ke BAAD aaye."""
    return Track(
        id=song["id"], channel_name=st.name, duration=_fmt(song["dur"]),
        duration_sec=int(song["dur"]), title=f"📻 {song['title']}"[:60], url=song["link"],
        file_path=song["path"], thumbnail=song["thumb"], user=RADIO_USER,
    )


async def _announce(chat: int, st: Station, song: dict, back: bool = False) -> None:
    info = CHATS.get(chat)
    if not info:
        return
    if info.get("msg"):
        try:
            await app.delete_messages(chat, info["msg"])
        except Exception:
            pass
    head = "📻 BACK TO RADIO" if back else "📻 NOW ON AIR"
    caption = (
        f"<b>{head} • {st.label}</b>\n"
        f"<blockquote>🎵 <a href=\"{song['link']}\">{html.escape(song['title'][:80])}</a>\n"
        f"⏱ {_fmt(song['dur'])}  •  👥 {len(st.listeners)} group{'s' if len(st.listeners) != 1 else ''} listening</blockquote>\n"
        f"<i>/play adds your song after this one • /stopradio to stop</i>"
    )
    try:
        msg = await app.send_photo(chat, song["thumb"], caption=caption)
    except Exception:
        try:
            msg = await app.send_message(chat, caption)
        except Exception:
            msg = None
    info["msg"] = msg.id if msg else 0


async def _play_live(chat: int, st: Station, offset: float = 0.0, back: bool = False) -> None:
    """Station ka chalu gaana is group ke VC me, live position se."""
    song = st.current
    info = CHATS.get(chat)
    if not song or not info:
        return
    call = await db.get_assistant(chat)
    tune._pending_transitions.add(chat)       # gaana khatam hone par bot ka "next" na chale
    kwargs = {
        "media_path": song["path"],
        # audio_path bhi dena zaroori hai, warna awaaz beech me gayab ho jati hai
        "audio_path": song["path"],
        "audio_parameters": call_types.AudioQuality.STUDIO,
        "audio_flags": call_types.MediaStream.Flags.REQUIRED,
        "video_flags": call_types.MediaStream.Flags.IGNORE,
    }
    # Gaana ab network se stream hota hai (file nahi). Network ki zara si rukawat
    # par awaaz na kate, iske liye reconnect + gehra buffer + PTS smoothing.
    params = []
    if str(song["path"]).startswith(("http://", "https://")):
        params.append("-reconnect 1 -reconnect_at_eof 1 -reconnect_streamed 1 "
                      "-reconnect_delay_max 5 -rw_timeout 15000000")
    params.append("-thread_queue_size 1024 -fflags +genpts+discardcorrupt")
    if offset > 1:
        params.append(f"-ss {offset:.1f}")
    if str(song["path"]).startswith(("http://", "https://")):
        params.append('-vn -sn -dn -filter_complex "aresample=async=1:first_pts=0"')
    kwargs["ffmpeg_parameters"] = " ".join(params)
    await call.play(chat_id=chat, stream=call_types.MediaStream(**kwargs),
                    config=call_types.GroupCallConfig(auto_start=True))
    await db.add_call(chat)
    queue.clear(chat)
    queue.add(chat, _placeholder(st, song))
    info["state"] = "live"
    info["joined"] = True
    await _announce(chat, st, song, back)


async def _on_new_song(chat: int, st: Station) -> None:
    info = CHATS.get(chat)
    if not info or info["station"] != st.key:
        return
    if info.get("joined") and not await db.get_call(chat):
        # voice chat band hua / assistant nikala gaya
        return await _stop_chat(chat, "📻 Radio stopped because the voice chat ended.", leave=False)
    if info["state"] == "queue":
        return                                   # abhi /play wale gaane chal rahe hain
    if len(queue.get_queue(chat)) > 1:
        # radio ka gaana poora hua, ab /play wale gaane (normal Now Playing ke saath)
        info["state"] = "queue"
        asyncio.create_task(_handoff(chat))
        return
    try:
        await _play_live(chat, st, 0)
    except Exception as ex:
        logger.warning(f"Radio: play failed in {chat}: {ex}")
        await _stop_chat(chat, f"❌ Radio could not play in the voice chat ({type(ex).__name__}).")


async def _handoff(chat: int) -> None:
    # thoda ruko taaki radio wale gaane ka "stream ended" signal pehle nikal jaye,
    # warna /play ka pehla gaana skip ho sakta hai. play_next khud flag hata deta hai.
    await asyncio.sleep(1.5)
    if CHATS.get(chat, {}).get("state") == "queue":
        await tune.play_next(chat)


async def _stop_chat(chat: int, note: str | None = None, leave: bool = True) -> None:
    info = CHATS.pop(chat, None)
    for st in STATION_OBJS.values():
        st.listeners.discard(chat)
    tune._pending_transitions.discard(chat)
    if leave:
        try:
            await tune.stop(chat)
        except Exception:
            pass
    queue.clear(chat)
    if info and info.get("msg"):
        try:
            await app.delete_messages(chat, info["msg"])
        except Exception:
            pass
    if note:
        try:
            await app.send_message(chat, f"<blockquote>{note}</blockquote>")
        except Exception:
            pass


def radio_resume(chat: int) -> bool:
    """call_manager isse bulata hai jab queue khatam ho. True = radio ne sambhal liya."""
    info = CHATS.get(chat)
    if not info:
        return False
    asyncio.create_task(_resume(chat))
    return True


async def _resume(chat: int) -> None:
    await asyncio.sleep(0.5)
    info = CHATS.get(chat)
    if not info:
        return
    st = STATION_OBJS[info["station"]]
    info["state"] = "live"
    if not st.current or st.remaining() < 4:
        return                                   # station ka agla gaana khud aa jayega
    try:
        await _play_live(chat, st, st.elapsed(), back=True)
    except Exception as ex:
        logger.warning(f"Radio: resume failed in {chat}: {ex}")
        await _stop_chat(chat, f"❌ Radio could not resume ({type(ex).__name__}).")


async def start_radio(chat: int, username: str | None, key: str) -> str | None:
    """Group me station chalu karo. Dikkat ho to message lautao."""
    st = STATION_OBJS[key]
    old = CHATS.get(chat)
    if old and old["station"] == key:
        return None
    if old:
        STATION_OBJS[old["station"]].listeners.discard(chat)
    else:
        # chal raha gaana band + queue saaf + assistant VC se bahar (dobara judega)
        try:
            await tune.stop(chat)
        except Exception:
            pass
        queue.clear(chat)
        problem = await _ensure_assistant(chat, username)
        if problem:
            return problem
    CHATS[chat] = {"station": key, "state": "live", "msg": (old or {}).get("msg", 0),
                   "joined": bool(old and old.get("joined"))}
    st.listeners.add(chat)
    if st.current and st.remaining() > 4:
        try:
            await _play_live(chat, st, st.elapsed())
        except Exception as ex:
            await _stop_chat(chat)
            return f"Assistant could not join the voice chat ({type(ex).__name__}). Start the voice chat and try again."
    st.ensure_running()        # station so raha tha to ab jaagega aur pehla gaana sabko bajayega
    return None


# ---- commands -----------------------------------------------------------------
def _is_admin_sync(uid: int, admins: list[int]) -> bool:
    return uid in app.sudoers or uid in admins


def _menu(chat: int) -> types.InlineKeyboardMarkup:
    rows, row = [], []
    cur = CHATS.get(chat, {}).get("station")
    for key, st in STATION_OBJS.items():
        mark = "• " if key == cur else ""
        row.append(types.InlineKeyboardButton(f"{mark}{st.label}", callback_data=f"radio:{key}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([types.InlineKeyboardButton("✖ Close", callback_data="radio:close")])
    return types.InlineKeyboardMarkup(rows)


@app.on_message(filters.command(["radio"]) & filters.group & ~app.bl_users)
@lang.language()
@admin_check
async def _radio(_, m: types.Message):
    try:
        await m.delete()
    except Exception:
        pass
    if m.chat.id in GAMES:
        return await m.reply_text("<blockquote>🎮 A music game is running. Use /stopgame first.</blockquote>")
    info = CHATS.get(m.chat.id)
    now = f"\nNow playing here: <b>{STATION_OBJS[info['station']].label}</b>" if info else ""
    await m.reply_text(
        f"<b>📻 UNIVERSAL RADIO</b>\n<blockquote>Pick a station. It plays non-stop, live, "
        f"just like real radio: every group on a station hears the same song at the same time.{now}</blockquote>",
        reply_markup=_menu(m.chat.id),
    )


@app.on_callback_query(filters.regex(r"^radio:") & ~app.bl_users)
async def _radio_pick(_, q: types.CallbackQuery):
    chat = q.message.chat.id
    if not q.from_user or not _is_admin_sync(q.from_user.id, await db.get_admins(chat)):
        return await q.answer("Only group admins can change the radio.", show_alert=True)
    key = q.data.split(":", 1)[1]
    if key == "close":
        try:
            return await q.message.delete()
        except Exception:
            return
    if key not in STATION_OBJS:
        return await q.answer()
    if chat in GAMES:
        return await q.answer("A music game is running. Use /stopgame first.", show_alert=True)
    st = STATION_OBJS[key]
    await q.answer(f"Tuning in to {st.name}...")
    try:
        await q.message.edit_text(f"<blockquote>📻 Tuning in to <b>{st.label}</b>...</blockquote>")
    except Exception:
        pass
    problem = await start_radio(chat, q.message.chat.username, key)
    try:
        if problem:
            await q.message.edit_text(f"<blockquote>❌ {problem}</blockquote>")
        else:
            await q.message.delete()
    except Exception:
        pass


@app.on_message(filters.command(["stopradio"]) & filters.group & ~app.bl_users)
@lang.language()
@admin_check
async def _stopradio(_, m: types.Message):
    try:
        await m.delete()
    except Exception:
        pass
    info = CHATS.get(m.chat.id)
    if not info:
        return await m.reply_text("<blockquote>Radio is not on in this group.</blockquote>")
    who = m.from_user.mention if m.from_user else "Admin"
    if info["state"] == "queue":
        # /play wale gaane chal rahe hain: wo chalte rahenge, bas radio wapas nahi aayega
        CHATS.pop(m.chat.id, None)
        for st in STATION_OBJS.values():
            st.listeners.discard(m.chat.id)
        return await m.reply_text(f"<blockquote>📻 Radio turned off by {who}. Your queue keeps playing.</blockquote>")
    await _stop_chat(m.chat.id)
    await m.reply_text(f"<blockquote>📻 Radio stopped by {who}.</blockquote>")


# ---- radio ke dauraan kuch commands ---------------------------------------------
ALWAYS_BLOCK = {"end", "stop", "playforce", "vplayforce", "cplayforce", "cvplayforce"}
LIVE_BLOCK = {"seek", "seekforward", "seekback", "loop", "karaoke", "studio"}


@app.on_message(filters.command(list(ALWAYS_BLOCK | LIVE_BLOCK)) & filters.group, group=-4)
async def _radio_guard(_, m: types.Message):
    info = CHATS.get(m.chat.id)
    if not info:
        return
    cmd = m.command[0].lower().split("@")[0]
    if cmd in ALWAYS_BLOCK:
        text = ("📻 Radio is on. Use /stopradio to stop it."
                if cmd in ("end", "stop") else
                "📻 Radio is on. Use /play: your song plays right after the current radio song.")
    elif info["state"] == "live":
        text = "📻 This doesn't work on live radio. Use /stopradio first."
    else:
        return
    try:
        await m.reply_text(f"<blockquote>{text}</blockquote>")
    except Exception:
        pass
    raise StopPropagation
