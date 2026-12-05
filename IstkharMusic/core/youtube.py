# ==============================================================================
# youtube.py - YouTube Integration
# ==============================================================================
# Track search, DIRECT STREAMING (koi download nahi), autoplay aur cookies.
# ==============================================================================

import os
import re
import glob
import importlib
import yt_dlp
import random
import asyncio
import aiohttp
from dataclasses import replace
from pathlib import Path
from typing import Optional, Union

PROJECT_ROOT = Path(__file__).resolve().parents[1]


COOKIES_DIR = PROJECT_ROOT / "cookies"
ROOT_COOKIE_FILE = COOKIES_DIR / "cookies.txt"

# yt-dlp uses JavaScript runtimes for current YouTube extraction challenges.
deno_path = os.path.expanduser("~\\.deno\\bin")
if deno_path not in os.environ.get("PATH", "").split(os.pathsep):
    os.environ["PATH"] = os.environ.get("PATH", "") + os.pathsep + deno_path

AUTOPLAY_SEARCH_KEYWORDS = (
    "top global hits music",
    "popular Bollywood songs",
    "Bollywood latest hit songs",
    "Bollywood evergreen songs",
    "Hindi superhit songs",
    "bengali superhit songs",
)

AUTOPLAY_BLOCKED_TITLE_TERMS = (
    " live ", "radio", "podcast", "news", "talk show", "interview",
    "conversation", "speech", "audiobook", "bedtime story", "horror story", "short story", "mix",
    "playlist", "compilation", "full album", " nonstop", "non-stop",
    "24/7", "sleep music", "study music", "white noise", "sound effects",
)

# ---- AUTOPLAY RULES (yahin se badlo) -----------------------------------------
# Ab autoplay user ke gaane ka type/artist/country dekhkar milta-julta gaana bajata hai
# (dimaag helpers/_taste.py me hai). Neeche ka 5 Hindi -> 5 Bengali chakra sirf tab
# chalta hai jab abhi tak koi gaana nahi baja (bot restart ke baad).
# Jo gaana baj chuka hai wo dobara nahi.
AUTOPLAY_CYCLE = (("hindi", 5), ("bengali", 5))
AUTOPLAY_LANG_QUERIES = {
    "hindi": (
        "hindi songs", "bollywood hit songs", "hindi romantic songs", "hindi sad songs",
        "new hindi songs", "old hindi songs", "bollywood party songs", "hindi lofi songs",
        "90s hindi songs", "hindi acoustic songs", "arijit singh songs", "bollywood dance songs",
    ),
    "bengali": (
        "bengali songs", "bangla gaan", "bengali romantic songs", "bangla sad songs",
        "new bengali songs", "old bengali songs", "bangla movie songs", "bangla band songs",
        "rabindra sangeet", "bengali folk songs", "bangla hit gaan", "bengali dance songs",
    ),
}
AUTOPLAY_MIN_SEC, AUTOPLAY_MAX_SEC = 90, 600      # asli gaane (na short, na mix)
AUTOPLAY_AVOID_LAST_ARTISTS = 3
AUTOPLAY_MEMORY = 500                             # kitne bajay gaane yaad rakhe (per group)
AUTOPLAY_EXTRA_BLOCK = (
    "jukebox", "mashup", "1 hour", "reaction", "tutorial", "karaoke", "status",
    "shorts", "slowed", "reverb", "8d", "trailer", "teaser", "making of", "remix",
)


def _autoplay_norm(text: str) -> str:
    return re.sub(r"[^a-z0-9\u0900-\u097f\u0980-\u09ff]", "", (text or "").lower())


def _autoplay_song_key(title: str) -> str:
    """Ek hi gaane ke alag upload pakadne ke liye: title ka mukhya hissa."""
    core = re.split(r"[|(\[\-–—:]", title or "", maxsplit=1)[0]
    core = re.sub(r"\b(full|video|song|songs|official|audio|lyrical|lyrics|hd|4k)\b", "", core.lower())
    return _autoplay_norm(core)[:40]
# ------------------------------------------------------------------------------

from pyrogram import enums, types
from py_yt import Playlist, VideosSearch
from IstkharMusic import config, logger
from IstkharMusic.helpers import Track, utils
from IstkharMusic.helpers import _taste


def _youtube_extractor_args(player_clients=None):
    youtube_args = {}
    if player_clients:
        youtube_args["player_client"] = player_clients
    # getattr se: ye naam har config me nahi hote. Seedha chhune par
    # AttributeError aata tha aur stream URL milti hi nahi thi.
    use_po_token = getattr(config, "YTDLP_USE_PO_TOKEN", False)
    po_token = getattr(config, "YTDLP_PO_TOKEN", "")
    if use_po_token and po_token:
        youtube_args["po_token"] = [po_token]
    return {"youtube": youtube_args} if youtube_args else {}


def _youtube_cookie_options():
    browser = getattr(config, "COOKIES_FROM_BROWSER", "")
    if browser:
        return {"cookiesfrombrowser": (browser,)}

    configured_path = Path(getattr(config, "COOKIES_PATH", "") or "")
    candidates = []
    if configured_path:
        candidates.append(configured_path / "cookies.txt" if configured_path.is_dir() else configured_path)
    candidates.extend([
        COOKIES_DIR / "cookies.txt",
        ROOT_COOKIE_FILE,
        PROJECT_ROOT.parent / "cookies" / "cookies.txt",
    ])
    for candidate in candidates:
        if candidate.is_file():
            return {"cookiefile": str(candidate)}
    return {}


def _youtube_options(player_clients=None):
    options = {
        "quiet": True,
        "no_warnings": True,
        "js_runtimes": {"deno": {}, "node": {}},
        "geo_bypass": True,
        "nocheckcertificate": True,
        **_youtube_cookie_options(),
    }
    extractor_args = _youtube_extractor_args(player_clients)
    if extractor_args:
        options["extractor_args"] = extractor_args
    return options


class YouTube:
    def __init__(self):
        self.base = "https://www.youtube.com/watch?v="  # Base YouTube URL
        self.cookies = []  # List of available cookie files
        self.checked = False  # Whether cookies directory has been checked
        self.warned = False  # Whether missing cookies warning has been shown

        # Match YouTube URLs
        self.regex = re.compile(
            r"(https?://)?(www\.|m\.|music\.)?"
            r"(youtube\.com/(watch\?v=|shorts/|live/|embed/|playlist\?list=)|youtu\.be/)"
            r"([A-Za-z0-9_-]{11}|PL[A-Za-z0-9_-]+)([&?][^\s]*)?"
        )

        # Direct stream URL pehchanne ke liye (m3u8/mpd/ts ya /stream//live/ wale)
        self._stream_regex = re.compile(
            r"https?://[^\s]+\.(?:m3u8|mpd|ts)(\?[^\s]*)?"
            r"|https?://[^\s]*/(?:stream|live|hls|dash)[^\s]*",
            re.IGNORECASE,
        )

        # Cache results for 10 mins
        self.search_cache = {}  # {"query_video": (result, timestamp)}
        # (video_id, video) -> (direct_url, timestamp). URL kuch ghante me expire hoti hai
        self._stream_cache: dict[tuple, tuple] = {}
        self.cache_time = {}  # Deprecated, using tuple in search_cache instead
        self._autoplay_history: dict[int, list[str]] = {}
        self._autoplay_keys: dict[int, list[str]] = {}     # bajay gaano ke title-keys
        self._autoplay_artists: dict[int, list[str]] = {}  # pichhle artists/channels
        self._autoplay_pos: dict[int, int] = {}            # Hindi/Bengali chakra ki ginti
        self._autoplay_seeds: dict[int, list] = {}         # user ke pichhle 3 gaano ka mood (Taste)
        self._full_titles: dict[str, tuple] = {}           # video id -> (poora title, channel)

        # Ek saath kitne stream URL nikale ja sakte hain
        self._download_semaphore = asyncio.Semaphore(5)
        self._max_video_height = getattr(config, "VIDEO_MAX_HEIGHT", 1080)
        self._spotify = None

    @staticmethod
    def _is_autoplay_song(item: dict) -> bool:
        if not item or item.get("is_live") or item.get("live_status") in {"is_live", "is_upcoming"}:
            return False
        try:
            duration = int(item.get("duration"))
        except (TypeError, ValueError):
            return False
        title = f" {(item.get('title') or '').lower()} "
        return 30 <= duration <= 900 and not any(
            term in title for term in AUTOPLAY_BLOCKED_TITLE_TERMS
        )

    def _remember_autoplay_track(self, chat_id: int, track_id: str,
                                 title: str = "", artist: str = "") -> None:
        history = self._autoplay_history.setdefault(chat_id, [])
        if track_id and track_id not in history:
            history.append(track_id)
            del history[:-AUTOPLAY_MEMORY]
        key = _autoplay_song_key(title)
        if key:
            keys = self._autoplay_keys.setdefault(chat_id, [])
            if key not in keys:
                keys.append(key)
                del keys[:-AUTOPLAY_MEMORY]
        a = _autoplay_norm(artist)
        if a:
            artists = self._autoplay_artists.setdefault(chat_id, [])
            artists.append(a)
            del artists[:-AUTOPLAY_AVOID_LAST_ARTISTS]

    def _note_title(self, vid, title, channel) -> None:
        """Track ka title 25 akshar me kat jata hai; mood pehchanne ke liye poora yaad rakho."""
        if not vid or not title:
            return
        if len(self._full_titles) > 3000:
            for k in list(self._full_titles)[:500]:
                self._full_titles.pop(k, None)
        self._full_titles[vid] = (title, channel or "")

    def _taste_note(self, chat_id: int, title: str, artist: str) -> None:
        t = _taste.read(title, artist)
        if t.empty:
            return
        seeds = self._autoplay_seeds.setdefault(chat_id, [])
        seeds.insert(0, t)
        del seeds[3:]

    def _taste_pick(self, chat_id: int):
        seeds = self._autoplay_seeds.get(chat_id) or []
        if not seeds:
            return None
        return random.choices(seeds, weights=(60, 25, 15)[:len(seeds)])[0]

    def _autoplay_cycle(self, chat_id: int) -> str:
        total = sum(n for _, n in AUTOPLAY_CYCLE)
        pos = self._autoplay_pos.get(chat_id, 0) % total
        for name, n in AUTOPLAY_CYCLE:
            if pos < n:
                return name
            pos -= n
        return AUTOPLAY_CYCLE[0][0]

    def _autoplay_lang(self, chat_id: int) -> str:
        seeds = self._autoplay_seeds.get(chat_id)
        return seeds[0].label if seeds else self._autoplay_cycle(chat_id)

    def _autoplay_ok(self, chat_id: int, item: dict, exclude_id: str | None,
                     taste=None, need: str = "", ignore_artist: bool = False) -> bool:
        if not item.get("id") or item.get("id") == exclude_id:
            return False
        if item.get("is_live"):
            return False
        lo, hi = (taste.min_sec, taste.max_sec) if taste else (AUTOPLAY_MIN_SEC, AUTOPLAY_MAX_SEC)
        dur = item.get("duration") or 0
        if not (lo <= dur <= hi):
            return False
        allow = taste.allow if taste else frozenset()
        if _taste.is_blocked(item.get("title"), allow, AUTOPLAY_BLOCKED_TITLE_TERMS, AUTOPLAY_EXTRA_BLOCK):
            return False
        if item["id"] in self._autoplay_history.get(chat_id, []):
            return False                                   # yahi video pehle baj chuka
        key = _autoplay_song_key(item.get("title"))
        if key and key in self._autoplay_keys.get(chat_id, []):
            return False                                   # same gaana, dusra upload
        if need:
            want = _autoplay_norm(need)
            if want and want not in _autoplay_norm(f"{item.get('title')} {item.get('channel')}"):
                return False                               # wo artist hi hona chahiye
        if not ignore_artist:
            artist = _autoplay_norm(item.get("channel"))
            if artist and artist in self._autoplay_artists.get(chat_id, []):
                return False                               # pichhle artists se alag
        return True

    async def _autoplay_pick(self, chat_id: int, m_id: int = 0, exclude_id: str | None = None,
                             last_title: str | None = None, last_artist: str | None = None,
                             video: bool = False, last_user: str | None = None) -> Track | None:
        """User ke gaane ka type/artist/country dekhkar milta-julta gaana. Koi gaana dobara nahi."""
        full_title, full_artist = self._full_titles.get(exclude_id or "", (last_title or "", last_artist or ""))
        full_title, full_artist = full_title or last_title or "", full_artist or last_artist or ""
        if exclude_id or last_title:
            self._remember_autoplay_track(chat_id, exclude_id or "", full_title, full_artist)
        # user ka lagaya gaana naya mood hai; autoplay ka apna gaana mood nahi badalta
        if (full_title or full_artist) and last_user != "Autoplay":
            self._taste_note(chat_id, full_title, full_artist)

        taste = self._taste_pick(chat_id)
        plan = []
        if taste:
            recent = self._autoplay_artists.get(chat_id, [])
            me = _autoplay_norm(taste.artist)
            avoid_same = bool(me) and len(recent) >= 2 and all(me in r for r in recent[-2:])
            plan = _taste.build_plan(taste, avoid_same)
        label = taste.label if taste else self._autoplay_cycle(chat_id)
        if not plan:
            queries = list(AUTOPLAY_LANG_QUERIES.get(self._autoplay_cycle(chat_id)) or AUTOPLAY_LANG_QUERIES["hindi"])
            random.shuffle(queries)
            plan = [(q, "", False) for q in queries[:4]]

        for query, need, ignore_artist in plan:
            try:
                results = await VideosSearch(query, limit=15).next()
            except Exception as error:
                logger.warning(f"Autoplay search failed for '{query}': {error}")
                continue
            candidates = []
            for item in (results or {}).get("result", []):
                dur_text = item.get("duration")
                norm = {
                    "id": item.get("id"),
                    "title": item.get("title") or "Unknown Track",
                    "duration": utils.to_seconds(dur_text) if isinstance(dur_text, str) and dur_text != "LIVE" else 0,
                    "is_live": dur_text is None or dur_text == "LIVE",
                    "thumbnail": (item.get("thumbnails") or [{}])[-1].get("url", "").split("?")[0],
                    "channel": (item.get("channel") or {}).get("name", ""),
                    "view_count": (item.get("viewCount") or {}).get("short", ""),
                    "webpage_url": item.get("link"),
                }
                if self._autoplay_ok(chat_id, norm, exclude_id, taste, need, ignore_artist):
                    candidates.append(norm)
            if not candidates:
                continue

            item = random.choice(candidates)
            self._note_title(item["id"], item["title"], item["channel"])
            self._remember_autoplay_track(chat_id, item["id"], item["title"], item["channel"])
            self._autoplay_pos[chat_id] = self._autoplay_pos.get(chat_id, 0) + 1
            dur = int(item["duration"] or 0)
            return Track(
                id=item["id"],
                channel_name=item["channel"],
                duration=utils.format_duration(dur) if dur else "0:00",
                duration_sec=dur,
                message_id=m_id,
                title=item["title"][:25],
                thumbnail=item["thumbnail"],
                url=item["webpage_url"] or self._watch_url(item["id"]),
                user="Autoplay",
                view_count=str(item["view_count"] or ""),
                video=video,
            )
        logger.warning(f"Autoplay: no new [{label}] song found for chat {chat_id}")
        return None

    def _watch_url(self, video_id: str) -> str:
        return f"{self.base}{video_id}"

    def is_external_url(self, url: str) -> bool:
        lowered = url.lower()
        return "open.spotify.com/" in lowered or "music.apple.com/" in lowered

    def _get_spotify(self):
        client_id = getattr(config, "SPOTIFY_CLIENT_ID", "")
        client_secret = getattr(config, "SPOTIFY_CLIENT_SECRET", "")
        credentials_key = (client_id, client_secret)
        if not client_id or not client_secret:
            self._spotify = None
            self._spotify_credentials = None
            raise RuntimeError("Spotify credentials are not configured")
        if self._spotify is None or self._spotify_credentials != credentials_key:
            spotipy = importlib.import_module("spotipy")
            credentials = importlib.import_module("spotipy.oauth2")
            self._spotify = spotipy.Spotify(
                auth_manager=credentials.SpotifyClientCredentials(
                    client_id=client_id, client_secret=client_secret
                )
            )
            self._spotify_credentials = credentials_key
        return self._spotify

    @staticmethod
    def _spotify_track_query(track: dict) -> str | None:
        if not track or not track.get("name"):
            return None
        artists = track.get("artists") or []
        artist = artists[0].get("name") if artists else None
        return f"{track['name']} {artist}" if artist else track["name"]

    async def resolve_external(self, url: str, limit: int) -> list[str]:
        if "open.spotify.com/" in url.lower():
            return await self._resolve_spotify(url, limit)
        if "music.apple.com/" in url.lower():
            return await self._resolve_apple_music(url, limit)
        return []

    async def _resolve_spotify(self, url: str, limit: int) -> list[str]:
        def resolve() -> list[str]:
            client = self._get_spotify()
            kind = url.split("open.spotify.com/", 1)[1].split("/", 1)[0].split("?", 1)[0]
            if kind == "track":
                query = self._spotify_track_query(client.track(url))
                return [query] if query else []
            if kind == "album":
                response = client.album_tracks(url, limit=min(limit, 50))
            elif kind == "playlist":
                response = client.playlist_items(url, limit=min(limit, 50))
            else:
                return []
            queries = []
            while response and len(queries) < limit:
                for item in response.get("items", []):
                    query = self._spotify_track_query(
                        item.get("track") if kind == "playlist" else item
                    )
                    if query:
                        queries.append(query)
                if not response.get("next"):
                    break
                response = client.next(response)
            return queries[:limit]
        return await asyncio.to_thread(resolve)

    async def _resolve_apple_music(self, url: str, limit: int) -> list[str]:
        match = re.search(r"/(?:song|album)/[^/]+/(\d+)", url)
        if not match:
            return []
        api_url = f"https://itunes.apple.com/lookup?id={match.group(1)}&entity=song"
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(api_url, timeout=aiohttp.ClientTimeout(total=15)) as response:
                    if response.status != 200:
                        return []
                    payload = await response.json()
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
            return []
        return [
            f"{item['trackName']} {item['artistName']}" if item.get("artistName") else item["trackName"]
            for item in payload.get("results", [])
            if item.get("wrapperType") == "track" and item.get("trackName")
        ][:limit]

    def _locate_download_file(self, video_id: str, video: bool = False) -> Optional[str]:
        candidates = [
            path for path in glob.glob(str(PROJECT_ROOT / "downloads" / f"{video_id}*"))
            if not path.endswith((".part", ".ytdl", ".info.json", ".temp"))
            and not os.path.isdir(path)
        ]
        video_exts = {".mp4", ".mkv", ".webm", ".mov"}
        audio_exts = {".m4a", ".webm", ".opus", ".mp3", ".ogg", ".wav", ".flac"}
        allowed = video_exts if video else audio_exts | {".mp4", ".mkv", ".mov"}
        candidates = [path for path in candidates if Path(path).suffix.lower() in allowed]
        return max(candidates, key=os.path.getsize) if candidates else None

    def get_cookies(self) -> str | None:
        for cookie_path in reversed(self.cookies):
            if os.path.isfile(cookie_path):
                return cookie_path

        configured_path = Path(getattr(config, "COOKIES_PATH", ""))
        candidates = [
            configured_path / "cookies.txt" if configured_path.is_dir() else configured_path,
            COOKIES_DIR / "cookies.txt",
            ROOT_COOKIE_FILE,
            PROJECT_ROOT.parent / "cookies" / "cookies.txt",
        ]
        for candidate in candidates:
            if candidate.is_file():
                return str(candidate)
        return None

    def _cookie_options(self) -> dict:
        browser = getattr(config, "COOKIES_FROM_BROWSER", "")
        if browser:
            return {"cookiesfrombrowser": (browser,)}
        cookie_file = self.get_cookies()
        return {"cookiefile": cookie_file} if cookie_file else {}

    def _cookie_option_candidates(self) -> list[dict]:
        browser = getattr(config, "COOKIES_FROM_BROWSER", "")
        if browser:
            return [{"cookiesfrombrowser": (browser,)}]

        cookie_files = []
        for path in self.cookies:
            if os.path.isfile(path) and path not in cookie_files:
                cookie_files.append(path)

        configured_cookie = self.get_cookies()
        if configured_cookie and configured_cookie not in cookie_files:
            cookie_files.append(configured_cookie)

        configured_path = Path(getattr(config, "COOKIES_PATH", "") or "")
        local_roots = [configured_path, COOKIES_DIR, PROJECT_ROOT.parent / "cookies"]
        for root in local_roots:
            if root.is_dir():
                for pattern in ("cookies*.txt", "*.cookies.txt"):
                    for path in sorted(root.glob(pattern), key=lambda item: item.name.lower()):
                        resolved = str(path)
                        if path.is_file() and resolved not in cookie_files:
                            cookie_files.append(resolved)

        return [{"cookiefile": path} for path in cookie_files] or [{}]

    @staticmethod
    def _is_cookie_auth_error(error: Exception) -> bool:
        message = str(error).lower()
        return "sign in" in message or "cookie" in message or "authentication" in message

    @staticmethod
    def _is_transient_network_error(error: Exception) -> bool:
        message = str(error).lower()
        return any(term in message for term in ("timed out", "connection reset", "temporary failure", "network is unreachable"))

    def valid(self, url: str) -> bool:
        return bool(re.match(self.regex, url))

    def video_id(self, url: str) -> str | None:
        match = re.search(r"(?:v=|youtu\.be/|/shorts/|/live/|/embed/)([A-Za-z0-9_-]{11})", url)
        return match.group(1) if match else None

    def url(self, message_1: types.Message) -> Union[str, None]:
        messages = [message_1]
        if message_1.reply_to_message:
            messages.append(message_1.reply_to_message)
        for message in messages:
            text = message.text or message.caption or ""
            for entity in message.entities or []:
                if entity.type == enums.MessageEntityType.URL:
                    return text[entity.offset:entity.offset + entity.length].split("&si")[0]
            for entity in message.caption_entities or []:
                if entity.type == enums.MessageEntityType.TEXT_LINK:
                    return entity.url
        match = re.search(
            r"https?://(?:open\.spotify\.com|music\.apple\.com)/[^\s]+",
            message_1.text or message_1.caption or "", re.IGNORECASE,
        )
        return match.group(0).rstrip(".,)") if match else None

    async def search(self, query: str, m_id: int, music: bool = False) -> Track | None:
        # `music` abhi istemaal nahi hota; call_manager isse bhejta hai, isliye
        # yahan liya jata hai taki TypeError na aaye.
        cache_key = query
        current_time = asyncio.get_running_loop().time()
        if self.is_external_url(query):
            queries = await self.resolve_external(query, 1)
            if not queries:
                return None
            query = queries[0]
            cache_key = query
        if cache_key in self.search_cache:
            cached_result, cache_timestamp = self.search_cache[cache_key]
            if current_time - cache_timestamp < 600:
                fresh = replace(cached_result)
                fresh.message_id = m_id
                fresh.file_path = None
                fresh.user = None
                fresh.time = 0
                fresh.video = False
                return fresh
        try:
            api_query = self.video_id(query) if self.valid(query) else query
            if not api_query:
                return None
            results = await VideosSearch(api_query, limit=1).next()
            if not results or not results.get("result"):
                return None
            data = results["result"][0]
            duration = data.get("duration")
            is_live = duration is None or duration == "LIVE"
            self._note_title(data.get("id"), data.get("title"), (data.get("channel") or {}).get("name"))
            track = Track(
                id=data.get("id"),
                channel_name=data.get("channel", {}).get("name"),
                duration=duration if not is_live else "LIVE",
                duration_sec=0 if is_live else utils.to_seconds(duration),
                message_id=m_id,
                title=(data.get("title") or "")[:25],
                thumbnail=data.get("thumbnails", [{}])[-1].get("url", "").split("?")[0],
                url=data.get("link") or (self._watch_url(data["id"])),
                view_count=data.get("viewCount", {}).get("short"),
                is_live=is_live,
            )
            self.search_cache[cache_key] = (track, current_time)
            if len(self.search_cache) > 100:
                oldest = min(self.search_cache, key=lambda key: self.search_cache[key][1])
                del self.search_cache[oldest]
            return replace(track)
        except Exception as error:
            logger.warning("YouTube search failed for '%s': %s", query, error)
            return None

    async def random_autoplay_track(
        self,
        chat_id: int,
        m_id: int = 0,
        exclude_id: str | None = None,
    ) -> Track | None:
        """Autoplay: user ke gaane jaisa, koi gaana dobara nahi."""
        try:
            return await self._autoplay_pick(chat_id, m_id, exclude_id=exclude_id)
        except Exception as error:
            logger.warning(f"Autoplay fallback search failed for chat {chat_id}: {error}")
            return None

    async def related(
        self,
        video_id: str,
        m_id: int,
        parent_title: str | None = None,
        video: bool = False,
        chat_id: int | None = None,
    ) -> Track | None:
        """Autoplay ka agla gaana. Pehle ye current gaane ka naam search karta tha,
        isliye wahi gaana (dusra upload) baar-baar aata tha. Ab aapke rules lagte hain."""
        try:
            return await self._autoplay_pick(
                chat_id if chat_id is not None else 0, m_id,
                exclude_id=video_id, last_title=parent_title, video=video,
            )
        except Exception as e:
            logger.warning(f"⚠️ Autoplay next-song failed for '{video_id}': {e}")
            return None

    async def playlist(self, limit: int, user: str, url: str) -> list[Track]:
        try:
            plist = await Playlist.get(url)
            tracks = []

            # Check for videos
            if not plist or "videos" not in plist or not plist["videos"]:
                return []

            for data in plist["videos"][:limit]:
                try:
                    # Get thumbnail
                    thumbnails = data.get("thumbnails", [])
                    thumbnail_url = ""
                    if thumbnails and len(thumbnails) > 0:
                        thumbnail_url = thumbnails[-1].get(
                            "url", "").split("?")[0]

                    # Get link
                    link = data.get("link", "")
                    if "&list=" in link:
                        link = link.split("&list=")[0]

                    self._note_title(data.get("id"), data.get("title"), (data.get("channel") or {}).get("name"))
                    track = Track(
                        id=data.get("id", ""),
                        channel_name=data.get("channel", {}).get("name", ""),
                        duration=data.get("duration", "0:00"),
                        duration_sec=utils.to_seconds(
                            data.get("duration", "0:00")),
                        title=(data.get("title", "Unknown")[:25]),
                        thumbnail=thumbnail_url,
                        url=link,
                        user=user,
                        view_count="",
                    )
                    tracks.append(track)
                except Exception as e:
                    # Skip broken tracks
                    continue

            return tracks
        except KeyError as e:
            # YouTube API changed
            raise Exception(
                f"Failed to parse playlist. YouTube may have changed their structure.")
        except Exception as e:
            # Re-raise
            raise

    # ---- DIRECT STREAMING (koi download nahi) --------------------------------
    # Gaana disk par nahi aata. yt-dlp se seedha media ka URL nikalte hain aur
    # wahi pytgcalls/ffmpeg ko de dete hain - ffmpeg use network se padhta hai.

    STREAM_CACHE_SECONDS = 900      # nikali hui URL itni der dobara kaam me aa sakti hai
    STREAM_TIMEOUT = 30             # yt-dlp ko itne second se zyada nahi dete

    def is_direct_stream(self, url: str) -> bool:
        """URL pehle se hi seedha stream hai (m3u8/mpd/ts ya /stream//live/ wala)?"""
        if not url or self.valid(url):
            return False
        return bool(self._stream_regex.match(url))

    async def stream_url(self, video_id: str, is_live: bool = False,
                         video: bool = False) -> Optional[str]:
        """Bajane wali media URL. Kuch bhi download nahi hota."""
        media_url, _audio_url = await self.stream_pair(video_id, is_live, video)
        return media_url

    async def stream_pair(self, video_id: str, is_live: bool = False,
                          video: bool = False) -> tuple[Optional[str], Optional[str]]:
        """(media_url, audio_url) lautata hai.

        YouTube zyadatar video ki AWAAZ AUR TASVEER ALAG-ALAG rakhta hai - dono
        ek saath wali file sirf 360p tak milti hai. Isliye video ke liye donon
        URL alag-alag nikal kar pytgcalls ko media_path + audio_path me di jati
        hain. Isse quality 360p me nahi phansti aur awaaz bhi aati hai.
        Audio-only me audio_url None rehta hai.
        """
        if not video_id:
            return None, None
        if self.is_direct_stream(video_id):
            return video_id, None                # pehle se hi stream link hai

        target = (self._watch_url(video_id)
                  if re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id) else video_id)

        key = (video_id, bool(video))
        now = asyncio.get_running_loop().time()
        if not is_live:
            cached = self._stream_cache.get(key)
            if cached and now - cached[1] < self.STREAM_CACHE_SECONDS:
                return cached[0]

        async with self._download_semaphore:
            try:
                pair = await asyncio.wait_for(
                    asyncio.to_thread(self._extract_stream_sync, target, is_live, video),
                    timeout=self.STREAM_TIMEOUT,
                )
            except asyncio.TimeoutError:
                logger.warning("Stream URL timed out for %s", video_id)
                return None, None
            except Exception as error:
                logger.warning("Stream URL failed for %s: %s", video_id, error)
                return None, None

        if pair and pair[0] and not is_live:
            self._stream_cache[key] = (pair, now)
            if len(self._stream_cache) > 300:
                oldest = min(self._stream_cache,
                             key=lambda k: self._stream_cache[k][1])
                self._stream_cache.pop(oldest, None)
        return pair if pair else (None, None)

    def _extract_stream_sync(self, target_url: str, is_live: bool = False,
                             video: bool = False) -> tuple[Optional[str], Optional[str]]:
        """yt-dlp se media URL nikalo.

        Cookies / po_token / geo_bypass yahan ZAROORI hain: inke bina YouTube
        VPS ke IP se aksar mana kar deta hai ("Sign in to confirm you're not a bot").
        Pehle aam options se koshish, phir har mile hue cookie file ke saath.
        """
        base = {"noplaylist": True, "skip_download": True}
        if not video:
            # Audio me Opus (format 251, 48 kHz) pehle - AAC 128k se behtar
            base["format"] = "bestaudio[acodec=opus]/bestaudio/best"
        # Video me koi format shart NAHI. Shart lagane par yt-dlp
        # "Requested format is not available" de deta hai, kyunki awaaz+tasveer
        # ek saath wali file aksar hoti hi nahi. Saari formats lekar hum khud chunte hain.

        # Koshish ke raste: har player client x har cookie file.
        # YTDLP_PLAYER_CLIENTS config me daalo (jaise "android,web") to YouTube ke
        # mana karne par dusre client se bhi koshish hogi. Khali chhodo to aaj jaisa.
        client_sets: list = [None]
        configured = getattr(config, "YTDLP_PLAYER_CLIENTS", None) or []
        if isinstance(configured, str):
            configured = [part.strip() for part in configured.split(",") if part.strip()]
        client_sets.extend([[name] for name in configured])

        option_sets: list[dict] = []
        for clients in client_sets:
            for cookie_opts in self._cookie_option_candidates():
                merged = dict(_youtube_options(clients))
                merged.update(cookie_opts)
                if merged not in option_sets:
                    option_sets.append(merged)
        if not option_sets:
            option_sets = [dict(_youtube_options())]

        last_error = None
        for opts in option_sets:
            # Network ki pal bhar ki gadbad par usi raste se ek baar aur koshish
            for attempt in range(2):
                try:
                    with yt_dlp.YoutubeDL({**opts, **base}) as ydl:
                        info = ydl.extract_info(target_url, download=False)
                except Exception as error:
                    last_error = error
                    if attempt == 0 and self._is_transient_network_error(error):
                        continue          # wahi raste se dobara
                    info = None
                    break
                pair = self._pick_formats(info, video)
                if pair[0]:
                    return pair
                break                      # jawab to aaya par URL nahi - agla rasta

            if last_error and not (
                self._is_cookie_auth_error(last_error)
                or self._is_transient_network_error(last_error)
            ):
                break                      # asli gadbad - aur raste aazmane ka fayda nahi

        if last_error:
            logger.debug("yt-dlp stream extraction failed: %s", last_error)
        return None, None

    def _pick_formats(self, info: dict | None,
                      video: bool) -> tuple[Optional[str], Optional[str]]:
        """info me se (media_url, audio_url) chuno."""
        if not info:
            return None, None

        formats = [f for f in (info.get("formats") or []) if f.get("url")]
        if not formats:
            return info.get("url"), None

        def has_audio(f) -> bool:
            return bool(f.get("acodec")) and f.get("acodec") != "none"

        def has_video(f) -> bool:
            return bool(f.get("vcodec")) and f.get("vcodec") != "none"

        # Sabse acchi awaaz: Opus pehle (48 kHz), phir sabse zyada bitrate
        audio_only = [f for f in formats if has_audio(f) and not has_video(f)]
        audio_only.sort(key=lambda f: (
            str(f.get("acodec") or "").startswith("opus"), f.get("abr") or 0))
        best_audio = audio_only[-1]["url"] if audio_only else None

        if not video:
            if best_audio:
                return best_audio, None
            with_audio = [f for f in formats if has_audio(f)]
            return (with_audio[-1]["url"] if with_audio else info.get("url")), None

        cap = self._max_video_height or 1080
        fits = lambda f: (f.get("height") or 0) <= cap

        # Pehli pasand: alag tasveer + alag awaaz (quality 360p me nahi phansti)
        video_only = [f for f in formats if has_video(f) and not has_audio(f) and fits(f)]
        video_only.sort(key=lambda f: (f.get("height") or 0, f.get("tbr") or 0))
        if video_only and best_audio:
            return video_only[-1]["url"], best_audio

        # Dusri pasand: dono ek hi file me (aksar 360p)
        combined = [f for f in formats if has_video(f) and has_audio(f) and fits(f)]
        combined.sort(key=lambda f: (f.get("height") or 0, f.get("tbr") or 0))
        if combined:
            return combined[-1]["url"], combined[-1]["url"]

        # Aakhri sahara: jo tasveer mile wahi, awaaz jo mili wo
        any_video = [f for f in formats if has_video(f)]
        if any_video:
            any_video.sort(key=lambda f: (f.get("height") or 0, f.get("tbr") or 0))
            return any_video[-1]["url"], best_audio
        return info.get("url"), best_audio

    async def download(self, video_id: str, is_live: bool = False,
                       video: bool = False) -> Optional[str]:
        """Purana naam, naya kaam: ab ye bhi stream URL hi lautata hai.
        Kuch download nahi hota. Project me kai jagah yt.download() likha hai,
        isliye naam rakha gaya hai taki wo code bina badle chalta rahe."""
        return await self.stream_url(video_id, is_live=is_live, video=video)
