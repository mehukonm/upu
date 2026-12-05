# ==============================================================================
# music_game.py - MUSIC GAME (gaana pehchano)
# ==============================================================================
# /musicgame [rounds]  : game shuru (sirf group owner/admins + bot ke sudo)
# /stopgame            : game band  (sirf group owner/admins + bot ke sudo)
# /gametop             : is group ka all-time leaderboard (sab dekh sakte hain)
#
# Kaise chalta hai:
#   - Game shuru hote hi voice chat me jo gaana chal raha ho wo band, queue poori saaf,
#     assistant voice chat se nikal kar dobara judta hai.
#   - Har round me assistant VOICE CHAT me ek popular gaane ka 4 second ka clip bajata hai.
#     Clip queue se nahi jata, isliye "Now Playing" message nahi banta (naam chhupa rehta hai).
#   - Game chalte waqt /play, /skip, /stop, /pause, /seek, /loop wagaira ruke rehte hain.
#   - Clip gaane ke "Most replayed" hisse se kata jata hai (YouTube ka heatmap).
#     Heatmap na mile to gaane ke ~35% hisse se (mukhde ke aas-paas).
#   - Group ka koi bhi member gaane ka naam likhe. Sabse pehle sahi = +1 point.
#   - 15 second par hint, 30 second par time up aur sahi jawab.
#   - Points MongoDB me (collection: music_game) - /gametop me dikhte hain.
#
# Gaana download aapki ShrutiBots API (yt.download) se hi hota hai. yt-dlp nahi.
# ==============================================================================

import asyncio
import html
import os
import random
import re
from difflib import SequenceMatcher

import aiohttp
from pyrogram import StopPropagation, enums, errors, filters, types
from py_yt import VideosSearch
from pytgcalls import types as call_types

from IstkharMusic import app, db, lang, logger, queue, tune, yt
from IstkharMusic.helpers import admin_check

# ---- GAME SETTINGS (yahin se badlo) -------------------------------------------
CLIP_SECONDS = 4          # kitne second ka clip
ROUND_SECONDS = 30        # jawab dene ka time
HINT_AT = 15              # kitne second baad hint
DEFAULT_ROUNDS = 10
MIN_ROUNDS, MAX_ROUNDS = 3, 20
GAP_SECONDS = 4           # do round ke beech ka aaram
SONG_MIN_SEC, SONG_MAX_SEC = 120, 480

# popular gaane kahan se uthaye (Hindi + Bengali mix)
SONG_QUERIES = (
    "bollywood superhit songs", "arijit singh hit songs", "trending hindi songs",
    "instagram reels viral hindi songs", "90s bollywood hit songs", "romantic hindi songs",
    "atif aslam hit songs", "shreya ghoshal hit songs", "jubin nautiyal songs",
    "bollywood party songs", "bengali superhit songs", "bengali romantic songs",
    "arijit singh bengali songs", "kolkata movie hit songs", "trending bengali songs",
)
BLOCKED = (
    "jukebox", "mashup", "nonstop", "non stop", "non-stop", "lofi", "lo-fi", "slowed",
    "reverb", "8d", "remix", "playlist", "top 10", "top 20", "top 50", "back to back",
    "live", "cover", "karaoke", "instrumental", "ringtone", "status", "shorts", "medley",
    "mix", "audio jukebox", "full album", "collection", "hour", "hrs",
)
BLOCKED_RE = re.compile(r"(?<![a-z])(" + "|".join(re.escape(b) for b in BLOCKED) + r")(?![a-z])")
# title me ye shabd jawab ka hissa nahi
GENERIC = {
    "official", "video", "audio", "lyrical", "lyrics", "lyric", "full", "song", "songs",
    "hd", "4k", "1080p", "new", "latest", "hindi", "bengali", "bangla", "movie", "film",
    "music", "feat", "ft", "with", "the", "trailer", "teaser", "title", "track", "version",
    "video song", "romantic", "superhit", "hit", "bollywood", "tollywood",
}

# "Singer - Song" wale title me singer ka naam jawab na bane
SINGERS = {
    "arijit", "shreya", "atif", "jubin", "neha", "sonu", "kk", "shaan", "armaan", "darshan",
    "pritam", "badshah", "honey", "yo", "sunidhi", "lata", "kishore", "kumar", "udit", "alka",
    "mohit", "vishal", "shekhar", "ankit", "b", "guru", "diljit", "ap", "anupam", "nachiketa",
    "rupankar", "iman", "lagnajita", "shilpa", "anirban", "nikhita", "palak", "asees", "sachet",
    "tulsi", "stebin", "javed", "rahat", "nusrat", "sukhwinder", "mika", "himesh", "amit",
    "vishal-shekhar", "salim", "sachin", "papon", "raghav", "king", "karan", "anuv", "prateek",
    "monali", "shalmali", "harshdeep", "jonita", "dhvani", "tony", "akhil", "zack", "pawandeep",
}
GAMES: dict[int, "Game"] = {}
CLIP_DIR = "downloads"


# ---- Hindi / Bengali akshar -> English akshar ------------------------------------
# YouTube par kai gaano ka naam Hindi/Bengali lipi me hota hai. Game me itna jaldi
# Hindi type nahi hota, isliye dono taraf (gaane ka naam + jawab) English akshar me
# badal kar milate hain. "केसरिया" / "Kesariya" / "Kesriya" sab sahi.
# Bengali block (U+0980) Devanagari (U+0900) se theek 0x80 aage hai, isliye ek hi table.
_VOW = {0x05: "a", 0x06: "aa", 0x07: "i", 0x08: "ii", 0x09: "u", 0x0A: "uu", 0x0B: "ri",
        0x0D: "e", 0x0E: "e", 0x0F: "e", 0x10: "ai", 0x11: "o", 0x12: "o", 0x13: "o", 0x14: "au"}
_CON = {0x15: "k", 0x16: "kh", 0x17: "g", 0x18: "gh", 0x19: "ng", 0x1A: "ch", 0x1B: "chh",
        0x1C: "j", 0x1D: "jh", 0x1E: "ny", 0x1F: "t", 0x20: "th", 0x21: "d", 0x22: "dh",
        0x23: "n", 0x24: "t", 0x25: "th", 0x26: "d", 0x27: "dh", 0x28: "n", 0x2A: "p",
        0x2B: "ph", 0x2C: "b", 0x2D: "bh", 0x2E: "m", 0x2F: "y", 0x30: "r", 0x32: "l",
        0x33: "l", 0x35: "v", 0x36: "sh", 0x37: "sh", 0x38: "s", 0x39: "h",
        0x58: "k", 0x59: "kh", 0x5A: "g", 0x5B: "z", 0x5C: "r", 0x5D: "rh", 0x5E: "f", 0x5F: "y"}
_MAT = {0x3E: "aa", 0x3F: "i", 0x40: "ii", 0x41: "u", 0x42: "uu", 0x43: "ri", 0x45: "e",
        0x46: "e", 0x47: "e", 0x48: "ai", 0x49: "o", 0x4A: "o", 0x4B: "o", 0x4C: "au", 0x57: "au"}
_BENGALI_EXTRA = {0x09CE: "t", 0x09F0: "r", 0x09F1: "v"}


def _roman(text: str) -> str:
    out: list[str] = []
    pending = False          # abhi likhe vyanjan ke saath "a" chhupa hai
    vowels_in_word = 0

    def end_word():
        nonlocal pending, vowels_in_word
        # aakhri chhupa "a" hatao: "दिल" -> dil (dila nahi)
        if pending and vowels_in_word > 1 and out and out[-1] == "a":
            out.pop()
        pending, vowels_in_word = False, 0

    for ch in text:
        cp = ord(ch)
        if 0x0900 <= cp <= 0x097F:
            off = cp - 0x0900
        elif 0x0980 <= cp <= 0x09FF:
            if cp in _BENGALI_EXTRA:
                out.append(_BENGALI_EXTRA[cp]); pending = False
                continue
            off = cp - 0x0980                  # ড় ঢ় য় bhi isi se 0x5C/0x5D/0x5F par aate hain
        else:
            if not ch.isalnum():
                end_word()
            out.append(ch)
            continue
        if off in _CON:
            out.append(_CON[off]); out.append("a"); pending = True; vowels_in_word += 1
        elif off in _MAT:
            if pending and out and out[-1] == "a":
                out.pop()
            out.append(_MAT[off]); pending = False
        elif off == 0x4D:                              # halant: chhupa "a" nahi
            if pending and out and out[-1] == "a":
                out.pop()
            pending = False; vowels_in_word = max(0, vowels_in_word - 1)
        elif off in _VOW:
            out.append(_VOW[off]); pending = False; vowels_in_word += 1
        elif off in (0x01, 0x02):                      # chandrabindu / anusvara
            out.append("n"); pending = False
        elif off == 0x03:
            out.append("h"); pending = False
        elif 0x66 <= off <= 0x6F:
            out.append(str(off - 0x66)); pending = False
        # nukta, danda wagaira: chhod do
    end_word()
    return "".join(out)


def _phon(text: str) -> str:
    """Spelling ka farq mitao: aa->a, ee->i, sh->s, z->j, dohre akshar ek..."""
    t = text
    for a, b in (("chh", "ch"), ("aa", "a"), ("ee", "i"), ("ii", "i"), ("oo", "u"), ("uu", "u"),
                 ("ph", "f"), ("sh", "s"), ("kh", "k"), ("gh", "g"), ("jh", "j"), ("th", "t"),
                 ("dh", "d"), ("bh", "b"), ("w", "v"), ("q", "k"), ("z", "j"), ("ck", "k")):
        t = t.replace(a, b)
    return re.sub(r"([a-z])\1+", r"\1", t)


def _skeleton(text: str) -> str:
    """Sirf vyanjan: 'kesariya' aur 'kesriya' dono -> 'ksry'."""
    return re.sub(r"[aeiou\s]", "", text)


# ---- title -> jawab -----------------------------------------------------------
def _norm(text: str) -> str:
    text = _roman(text).lower().replace("&", " and ")
    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _strip_generic(text: str) -> str:
    words = [w for w in _norm(text).split() if w not in GENERIC]
    return " ".join(words)


def answers_for(title: str, channel: str = "") -> list[str]:
    """YouTube title se gaane ke naam ke sahi jawab nikaalo (English akshar me)."""
    t = re.sub(r"\(.*?\)|\[.*?\]|【.*?】|\{.*?\}", " ", title)
    t = re.split(r"\||｜|//|\bfrom\b|\bfeat\.?\b|\bft\.?\b", t, flags=re.I)[0]
    sides = [s for s in re.split(r"\s[-–—]\s|\s-|-\s|:", t) if s.strip()] or [t]
    chan = set(_norm(channel.replace("- Topic", "")).split())
    out = []
    for side in sides:
        clean = _strip_generic(side)
        if len(clean) < 2:
            continue
        # artist/channel ka naam jawab nahi
        if chan and set(clean.split()) <= chan:
            continue
        if len(sides) > 1 and clean.split()[0] in SINGERS:
            continue
        out.append(clean)
    return out[:2] or ([_strip_generic(title)] if _strip_generic(title) else [])


PART_MIN_NAME_WORDS = 4     # itne ya zyada shabd wale naam me hissa likhna chalega
PART_MIN_GUESS_WORDS = 2    # hisse me kam se kam itne shabd


def _word_ok(x: str, y: str) -> bool:
    """Ek shabd: same, ya chhoti spelling galti (pehla akshar same hona chahiye)."""
    if x == y:
        return True
    if x[0] != y[0] or min(len(x), len(y)) < 3:
        return False
    return SequenceMatcher(None, x, y).ratio() >= 0.75 or _skeleton(x) == _skeleton(y)


def _part_match(gw: list[str], aw: list[str]) -> bool:
    if len(aw) < PART_MIN_NAME_WORDS or len(gw) < PART_MIN_GUESS_WORDS or len(gw) >= len(aw):
        return False
    n = len(gw)
    return any(all(_word_ok(x, y) for x, y in zip(gw, aw[i:i + n])) for i in range(len(aw) - n + 1))


def is_correct(guess: str, answers: list[str]) -> bool:
    g = _phon(_strip_generic(guess))                       # Hindi me likha ho to bhi chalega
    if len(g) < 2:
        return False
    for ans in answers:
        a = _phon(ans)
        if g == a or g.replace(" ", "") == a.replace(" ", ""):       # "tumhi ho" = "tum hi ho"
            return True
        if len(a) >= 3 and f" {a} " in f" {g} ":                    # pura naam + extra shabd
            return True
        if len(g) >= 4 and g in a and len(g) >= 0.7 * len(a):         # thoda chhota likha
            return True
        # lamba naam (4+ shabd): beech ke koi bhi 2+ lagataar shabd kaafi
        # "Pal Pal Dil Ke Paas" -> "pal pal" ya "dil ke paas" sahi
        if _part_match(g.split(), a.split()):
            return True
        # neeche wale dhilay niyam tabhi jab har shabd ka pehla akshar mile
        # (taaki "amake chai" ko "tomake chai" na maan le)
        gw, aw = g.split(), a.split()
        if len(gw) != len(aw) or any(x[0] != y[0] for x, y in zip(gw, aw)):
            continue
        if SequenceMatcher(None, g, a).ratio() >= 0.8:               # chhoti spelling galti
            return True
        sg, sa = _skeleton(g), _skeleton(a)
        if len(sa) >= 4 and sg == sa:                                # matra ka farq (kesriya)
            return True
    return False


def hint_for(answer: str) -> str:
    answer = _phon(answer)                     # "kesariyaa" -> "kesariya"
    return "   ".join(w[0].upper() + " _" * (len(w) - 1) for w in answer.split())


# ---- "Most replayed" ----------------------------------------------------------
async def most_replayed_ms(video_id: str) -> int | None:
    """YouTube watch page se sabse zyada dohraya gaya hissa (milliseconds)."""
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9",
        "Cookie": "CONSENT=YES+1; SOCS=CAI",
    }
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as s:
            async with s.get(f"https://www.youtube.com/watch?v={video_id}", headers=headers) as r:
                page = await r.text()
    except Exception as ex:
        logger.info(f"MusicGame: heatmap page failed for {video_id}: {ex}")
        return None
    return parse_most_replayed(page)


def parse_most_replayed(page: str) -> int | None:
    # 1) YouTube khud "Most replayed" ka nishaan deta hai
    m = re.search(r'"decorationTimeMillis"\s*:\s*"?(\d+)', page)
    if m:
        return int(m.group(1))
    # 2) heatmap ke tukde: sabse oonchi intensity wala
    marks = re.findall(
        r'"startMillis"\s*:\s*"(\d+)"\s*,\s*"durationMillis"\s*:\s*"(\d+)"\s*,\s*'
        r'"intensityScoreNormalized"\s*:\s*([\d.eE+-]+)', page)
    if not marks:
        marks = re.findall(
            r'"timeRangeStartMillis"\s*:\s*"?(\d+)"?\s*,\s*"markerDurationMillis"\s*:\s*"?(\d+)"?\s*,\s*'
            r'"heatMarkerIntensityScoreNormalized"\s*:\s*([\d.eE+-]+)', page)
    if not marks:
        return None
    marks = [(int(a), int(b), float(c)) for a, b, c in marks]
    total = max(a + b for a, b, _ in marks)
    usable = [x for x in marks if x[0] > total * 0.08] or marks     # intro chhodo
    start, dur, _ = max(usable, key=lambda x: x[2])
    return start + dur // 2


# ---- ek round ki taiyari --------------------------------------------------------
def _to_sec(text) -> int:
    if not isinstance(text, str) or ":" not in text:
        return 0
    sec = 0
    for part in text.split(":"):
        if not part.isdigit():
            return 0
        sec = sec * 60 + int(part)
    return sec


async def _make_clip(src: str, start: float, out: str) -> bool:
    proc = await asyncio.create_subprocess_exec(
        "ffmpeg", "-nostdin", "-y", "-v", "error", "-ss", f"{start:.2f}", "-t", str(CLIP_SECONDS),
        "-i", src, "-vn", "-ac", "1", "-ar", "48000", "-c:a", "libopus", "-b:a", "64k",
        "-af", "afade=t=in:d=0.15", out,
        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
    )
    _, err = await proc.communicate()
    if proc.returncode != 0:
        logger.warning(f"MusicGame: ffmpeg clip failed: {err.decode()[:200]}")
    return proc.returncode == 0 and os.path.exists(out) and os.path.getsize(out) > 500


class Game:
    def __init__(self, chat_id: int, rounds: int, started_by: str):
        self.chat_id = chat_id
        self.rounds = rounds
        self.started_by = started_by
        self.round = 0
        self.task: asyncio.Task | None = None
        self.used_ids: set[str] = set()
        self.used_keys: set[str] = set()
        self.scores: dict[int, list] = {}           # user_id -> [name, points]
        # round ki halat
        self.open = False
        self.answers: list[str] = []
        self.winner: types.User | None = None
        self.solved = asyncio.Event()

    async def pick_song(self) -> dict | None:
        queries = list(SONG_QUERIES)
        random.shuffle(queries)
        for q in queries[:5]:
            try:
                res = await VideosSearch(q, limit=20).next()
            except Exception as ex:
                logger.info(f"MusicGame: search failed '{q}': {ex}")
                continue
            items = []
            for it in (res or {}).get("result", []):
                vid, title = it.get("id"), it.get("title") or ""
                dur = _to_sec(it.get("duration"))
                low = title.lower()
                if not vid or vid in self.used_ids or not SONG_MIN_SEC <= dur <= SONG_MAX_SEC:
                    continue
                if BLOCKED_RE.search(low):
                    continue
                channel = (it.get("channel") or {}).get("name", "")
                ans = answers_for(title, channel)
                if not ans or ans[0] in self.used_keys:
                    continue
                items.append({"id": vid, "title": title, "dur": dur, "answers": ans,
                              "link": it.get("link") or f"https://youtu.be/{vid}"})
            if items:
                song = random.choice(items)
                self.used_ids.add(song["id"])
                self.used_keys.add(song["answers"][0])
                return song
        return None

    async def prepare(self) -> dict | None:
        """Gaana chuno, API se download, 4 sec clip banao. 3 baar koshish."""
        for _ in range(3):
            song = await self.pick_song()
            if not song:
                return None
            try:
                path = await yt.download(song["id"])
            except Exception as ex:
                logger.warning(f"MusicGame: download failed {song['id']}: {ex}")
                path = None
            if not path or not os.path.exists(str(path)):
                continue
            peak = await most_replayed_ms(song["id"])
            start = (peak / 1000 - CLIP_SECONDS / 2) if peak else song["dur"] * 0.35
            start = max(5.0, min(start, song["dur"] - CLIP_SECONDS - 2))
            os.makedirs(CLIP_DIR, exist_ok=True)
            clip = os.path.join(CLIP_DIR, f"game_{abs(self.chat_id)}_{song['id']}.ogg")
            if await _make_clip(str(path), start, clip):
                song["clip"] = clip
                song["from_peak"] = bool(peak)
                return song
        return None


# ---- voice chat ---------------------------------------------------------------
async def _ensure_assistant(chat_id: int, username: str | None) -> str | None:
    """Assistant group me na ho to join karao. Dikkat ho to user ke liye message lautao."""
    client = await db.get_client(chat_id)
    try:
        member = await app.get_chat_member(chat_id, client.id)
        if member.status not in (enums.ChatMemberStatus.BANNED, enums.ChatMemberStatus.RESTRICTED):
            return None
        await app.unban_chat_member(chat_id, client.id)
    except errors.UserNotParticipant:
        pass
    except errors.ChatAdminRequired:
        return "I need admin rights with <b>Invite Users via Link</b> and <b>Ban Users</b>."
    except Exception:
        pass
    try:
        link = username or (await app.get_chat(chat_id)).invite_link or await app.export_chat_invite_link(chat_id)
        await client.join_chat(link)
    except errors.UserAlreadyParticipant:
        pass
    except errors.InviteRequestSent:
        try:
            await app.approve_chat_join_request(chat_id, client.id)
        except Exception:
            return "Assistant's join request could not be approved."
    except errors.ChatAdminRequired:
        return "I need admin rights with <b>Invite Users via Link</b>."
    except Exception as ex:
        return f"Assistant could not join the group ({type(ex).__name__})."
    try:
        await client.resolve_peer(chat_id)
    except Exception:
        pass
    return None


async def _vc_play(chat_id: int, path: str) -> None:
    """Clip seedha voice chat me. Queue/Now Playing ko chhua hi nahi jata."""
    call = await db.get_assistant(chat_id)
    # clip khatam hone par bot ka "agla gaana" wala system na chale
    tune._pending_transitions.add(chat_id)
    stream = call_types.MediaStream(
        media_path=path,
        audio_parameters=call_types.AudioQuality.STUDIO,
        audio_flags=call_types.MediaStream.Flags.REQUIRED,
        video_flags=call_types.MediaStream.Flags.IGNORE,
    )
    await call.play(chat_id=chat_id, stream=stream, config=call_types.GroupCallConfig(auto_start=True))


async def _vc_silence() -> str:
    """Join ke liye 2 second ki khamoshi (pehle round ki shuruat na kate)."""
    os.makedirs(CLIP_DIR, exist_ok=True)
    out = os.path.join(CLIP_DIR, "game_silence.ogg")
    if not os.path.exists(out):
        proc = await asyncio.create_subprocess_exec(
            "ffmpeg", "-nostdin", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono",
            "-t", "2", "-c:a", "libopus", "-b:a", "32k", out,
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        )
        await proc.communicate()
    return out


async def _vc_reset(chat_id: int) -> None:
    """Chal raha gaana band + queue saaf + assistant voice chat se bahar."""
    try:
        await tune.stop(chat_id)
    except Exception as ex:
        logger.debug(f"MusicGame: stop failed in {chat_id}: {ex}")
    queue.clear(chat_id)


# ---- leaderboard ---------------------------------------------------------------
def _col():
    return db.db.music_game


async def _add_point(chat_id: int, user: types.User) -> None:
    try:
        await _col().update_one(
            {"_id": f"{chat_id}:{user.id}"},
            {"$inc": {"points": 1},
             "$set": {"chat_id": chat_id, "user_id": user.id, "name": user.first_name or "User"}},
            upsert=True,
        )
    except Exception as ex:
        logger.warning(f"MusicGame: point save failed: {ex}")


def _board(rows: list[tuple[str, int]], title: str) -> str:
    medals = ["🥇", "🥈", "🥉"]
    lines = [f"<u><b>{title}</b></u>\n"]
    if not rows:
        lines.append("<blockquote>No points yet.</blockquote>")
        return "\n".join(lines)
    body = []
    for i, (name, pts) in enumerate(rows[:10]):
        mark = medals[i] if i < 3 else f"{i + 1}."
        body.append(f"{mark} {html.escape(name)} — <b>{pts}</b> point{'s' if pts != 1 else ''}")
    lines.append("<blockquote>" + "\n".join(body) + "</blockquote>")
    return "\n".join(lines)


def _game_rows(game: Game) -> list[tuple[str, int]]:
    return sorted(((n, p) for n, p in game.scores.values()), key=lambda x: -x[1])


# ---- game loop -------------------------------------------------------------------
async def _run(game: Game) -> None:
    chat = game.chat_id
    nxt = asyncio.create_task(game.prepare())
    try:
        while game.round < game.rounds:
            song = await nxt
            if not song:
                await app.send_message(chat, "<blockquote>❌ Could not load a song. Game stopped.</blockquote>")
                break
            game.round += 1
            # agle round ka gaana abhi se taiyar (intezaar kam)
            nxt = asyncio.create_task(game.prepare()) if game.round < game.rounds else None

            game.answers, game.winner, game.open = song["answers"], None, True
            game.solved.clear()
            try:
                await _vc_play(chat, song["clip"])
            except Exception as ex:
                game.open = False
                logger.warning(f"MusicGame: VC play failed in {chat}: {ex}")
                await app.send_message(
                    chat, f"<blockquote>❌ Could not play in the voice chat ({type(ex).__name__}).\n"
                          f"Start the voice chat and try /musicgame again.</blockquote>")
                break
            await app.send_message(
                chat, f"<b>🎧 ROUND {game.round}/{game.rounds}</b>\n"
                      f"<blockquote>Listen in the voice chat and type the song name here!\n"
                      f"⏱ {ROUND_SECONDS} seconds</blockquote>")

            try:
                await asyncio.wait_for(game.solved.wait(), timeout=HINT_AT)
            except asyncio.TimeoutError:
                await app.send_message(chat, f"<blockquote>💡 Hint: <code>{hint_for(song['answers'][0])}</code></blockquote>")
                try:
                    await asyncio.wait_for(game.solved.wait(), timeout=ROUND_SECONDS - HINT_AT)
                except asyncio.TimeoutError:
                    pass
            game.open = False
            try:
                os.remove(song["clip"])
            except OSError:
                pass

            name = html.escape(song["title"])
            if game.winner:
                u = game.winner
                pts = game.scores.setdefault(u.id, [u.first_name or "User", 0])
                pts[1] += 1
                await _add_point(chat, u)
                text = (f"<b>✅ {u.mention} got it! +1 point</b>\n"
                        f"<blockquote>🎵 <a href=\"{song['link']}\">{name}</a></blockquote>")
            else:
                text = (f"<b>⏰ Time up! Nobody guessed it.</b>\n"
                        f"<blockquote>🎵 <a href=\"{song['link']}\">{name}</a></blockquote>")
            await app.send_message(chat, text)
            if game.round < game.rounds:
                await asyncio.sleep(GAP_SECONDS)

        await app.send_message(chat, _board(_game_rows(game), "🏆 GAME OVER — RESULTS"))
    except asyncio.CancelledError:
        if nxt and not nxt.done():
            nxt.cancel()
        raise
    except Exception as ex:
        logger.error(f"MusicGame crashed in {chat}: {ex}", exc_info=True)
        try:
            await app.send_message(chat, "<blockquote>❌ Game stopped because of an error.</blockquote>")
        except Exception:
            pass
    finally:
        if GAMES.get(chat) is game:
            GAMES.pop(chat, None)
        # game khatam: assistant voice chat se bahar, bot ka normal system wapas
        tune._pending_transitions.discard(chat)
        await _vc_reset(chat)
        for f in os.listdir(CLIP_DIR) if os.path.isdir(CLIP_DIR) else []:
            if f.startswith(f"game_{abs(chat)}_"):
                try:
                    os.remove(os.path.join(CLIP_DIR, f))
                except OSError:
                    pass


# ---- commands ------------------------------------------------------------------
async def _del(m: types.Message) -> None:
    try:
        await m.delete()
    except Exception:
        pass


@app.on_message(filters.command(["musicgame"]) & filters.group & ~app.bl_users)
@lang.language()
@admin_check
async def _start_game(_, m: types.Message):
    await _del(m)
    if m.chat.id in GAMES:
        return await m.reply_text("<blockquote>🎮 A game is already running. Use /stopgame to end it.</blockquote>")
    try:
        from IstkharMusic.plugins.utilities.radio import CHATS as RADIO_CHATS
        if m.chat.id in RADIO_CHATS:
            return await m.reply_text("<blockquote>📻 Radio is on. Use /stopradio first, then start the game.</blockquote>")
    except Exception:
        pass
    rounds = DEFAULT_ROUNDS
    if len(m.command) > 1 and m.command[1].isdigit():
        rounds = max(MIN_ROUNDS, min(MAX_ROUNDS, int(m.command[1])))
    who = m.from_user.mention if m.from_user else "Admin"
    game = Game(m.chat.id, rounds, who)
    GAMES[m.chat.id] = game          # pehle hi rakh do taaki beech me /play na ghuse

    status = await m.reply_text("<blockquote>🎮 Getting the voice chat ready...</blockquote>")
    # 1) chal raha gaana band + queue saaf + assistant VC se bahar
    await _vc_reset(m.chat.id)
    # 2) assistant group me ho
    problem = await _ensure_assistant(m.chat.id, m.chat.username)
    if problem:
        GAMES.pop(m.chat.id, None)
        return await status.edit_text(f"<blockquote>❌ {problem}</blockquote>")
    # 3) assistant dobara voice chat me
    try:
        await _vc_play(m.chat.id, await _vc_silence())
    except Exception as ex:
        GAMES.pop(m.chat.id, None)
        tune._pending_transitions.discard(m.chat.id)
        logger.warning(f"MusicGame: VC join failed in {m.chat.id}: {ex}")
        return await status.edit_text(
            f"<blockquote>❌ Assistant could not join the voice chat ({type(ex).__name__}).\n"
            f"Start the voice chat, then try again.</blockquote>")
    try:
        await status.delete()
    except Exception:
        pass
    await m.reply_text(
        f"<b>🎮 MUSIC GAME STARTED</b>\n"
        f"<blockquote>Started by {who} • {rounds} rounds\n\n"
        f"🎧 I will play a {CLIP_SECONDS}-second clip of a popular song in the voice chat.\n"
        f"✍️ Type the song name in this chat.\n"
        f"🥇 First correct answer gets 1 point.\n"
        f"💡 Hint after {HINT_AT}s • ⏱ {ROUND_SECONDS}s per round</blockquote>\n"
        f"<i>Music commands are paused until the game ends. First round is loading...</i>"
    )
    game.task = asyncio.create_task(_run(game))


@app.on_message(filters.command(["stopgame"]) & filters.group & ~app.bl_users)
@lang.language()
@admin_check
async def _stop_game(_, m: types.Message):
    await _del(m)
    game = GAMES.pop(m.chat.id, None)
    if not game:
        return await m.reply_text("<blockquote>No music game is running.</blockquote>")
    game.open = False
    if game.task:
        game.task.cancel()
    who = m.from_user.mention if m.from_user else "Admin"
    await m.reply_text(f"<b>🛑 Game stopped by {who}</b>\n\n" + _board(_game_rows(game), "🏆 RESULTS"))


@app.on_message(filters.command(["gametop"]) & filters.group & ~app.bl_users)
@lang.language()
async def _game_top(_, m: types.Message):
    await _del(m)
    try:
        cur = _col().find({"chat_id": m.chat.id}).sort("points", -1).limit(10)
        rows = [(d.get("name", "User"), int(d.get("points", 0))) async for d in cur]
    except Exception as ex:
        return await m.reply_text(f"<blockquote>❌ Leaderboard error: {type(ex).__name__}</blockquote>")
    await m.reply_text(_board(rows, f"🏆 MUSIC GAME LEADERBOARD — {html.escape(m.chat.title or '')}"))


# ---- jawab pakadna (har text message) ---------------------------------------------
@app.on_message(filters.group & filters.text & ~filters.via_bot, group=11)
async def _guess(_, m: types.Message):
    game = GAMES.get(m.chat.id)
    if not game or not game.open or not m.from_user or m.from_user.is_bot:
        return
    if m.text.startswith("/"):
        return
    if is_correct(m.text, game.answers) and game.open:
        game.open = False              # sirf pehla sahi jawab
        game.winner = m.from_user
        game.solved.set()


# ---- game ke dauraan music commands band ---------------------------------------
BLOCK_DURING_GAME = [
    "play", "playforce", "vplay", "vplayforce", "cplay", "cplayforce", "cvplay", "cvplayforce",
    "skip", "next", "end", "stop", "pause", "resume", "seek", "seekforward", "seekback",
    "loop", "karaoke", "studio",
]


@app.on_message(filters.command(BLOCK_DURING_GAME) & filters.group, group=-5)
async def _block_music(_, m: types.Message):
    if m.chat.id not in GAMES:
        return                       # game nahi chal raha: command normal chalega
    try:
        await m.reply_text("<blockquote>🎮 A music game is running. Use /stopgame first.</blockquote>")
    except Exception:
        pass
    raise StopPropagation
