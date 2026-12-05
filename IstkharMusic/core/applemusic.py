# ==============================================================================
# applemusic.py - Apple Music links -> tracks
# ==============================================================================
# Apple Music ka gaana seedha stream nahi hota. Link se gaane ka naam + artist
# nikalte hain aur phir YouTube se wahi gaana chalate hain (Spotify jaisa).
#
# Do tareeke:
#   1) Official API  : APPLE_MUSIC_TEAM_ID + KEY_ID + PRIVATE_KEY set ho to
#                      (song / album / playlist sab chalta hai).
#   2) Bina API      : sirf single song link, page ke title se naam nikalta hai.
# ==============================================================================

import re
import time

import aiohttp

try:
    import jwt
except ImportError:  # pragma: no cover - optional runtime dependency
    jwt = None

from IstkharMusic import config, logger
from IstkharMusic.helpers._dataclass import Track

API = "https://api.music.apple.com/v1/catalog"
_URL = re.compile(
    r"https?://(?:embed\.)?music\.apple\.com/(?P<store>[a-z]{2})/"
    r"(?P<kind>album|song|playlist)/(?:[^/?#]+/)?(?P<id>[A-Za-z0-9._-]+)(?:\?(?P<query>[^#\s]*))?"
)


def _fmt(sec: int) -> str:
    return f"{sec // 60}:{sec % 60:02d}"


class AppleMusic:
    def __init__(self):
        self._token = None
        self._token_exp = 0

    # ---- helpers -------------------------------------------------------------
    @property
    def has_api(self) -> bool:
        return bool(config.APPLE_MUSIC_TEAM_ID and config.APPLE_MUSIC_KEY_ID and config.APPLE_MUSIC_PRIVATE_KEY)

    def valid(self, url: str) -> bool:
        return bool(url and _URL.search(url))

    def _developer_token(self) -> str:
        now = int(time.time())
        if self._token and now < self._token_exp - 300:
            return self._token
        if jwt is None:
            raise RuntimeError("PyJWT is required for Apple Music API support. Install it with: pip install 'PyJWT[crypto]' ")

        key = config.APPLE_MUSIC_PRIVATE_KEY.replace("\\n", "\n")
        self._token_exp = now + 3600 * 12
        self._token = jwt.encode(
            {"iss": config.APPLE_MUSIC_TEAM_ID, "iat": now, "exp": self._token_exp},
            key, algorithm="ES256", headers={"kid": config.APPLE_MUSIC_KEY_ID},
        )
        return self._token

    def _track(self, name: str, artist: str, ms: int, url: str, art: str, user: str, m_id: int = 0) -> Track:
        sec = int((ms or 0) / 1000)
        return Track(
            id=f"{name} {artist}".strip(),      # YouTube par isi naam se dhundha jayega
            channel_name=artist,
            duration=_fmt(sec),
            duration_sec=sec,
            title=name[:40],
            url=url,
            message_id=m_id,
            thumbnail=(art or "").replace("{w}", "640").replace("{h}", "640") or None,
            user=user,
        )

    # ---- public --------------------------------------------------------------
    async def tracks(self, url: str, limit: int, user: str, m_id: int = 0) -> list[Track]:
        """Link se tracks ki list (song = 1 track, album/playlist = kai)."""
        m = _URL.search(url)
        if not m:
            return []
        if self.has_api:
            try:
                return await self._via_api(m, url, limit, user, m_id)
            except Exception as ex:
                logger.warning(f"Apple Music API failed, using page fallback: {ex}")
        return await self._via_page(m, url, user, m_id)

    async def _get(self, session: aiohttp.ClientSession, path: str, params: dict | None = None) -> dict:
        headers = {"Authorization": f"Bearer {self._developer_token()}"}
        async with session.get(f"{API}/{path}", headers=headers, params=params) as r:
            r.raise_for_status()
            return await r.json()

    async def _via_api(self, m, url: str, limit: int, user: str, m_id: int) -> list[Track]:
        store, kind, _id = m["store"], m["kind"], m["id"]
        query = m["query"] or ""
        song_id = re.search(r"(?:^|&)i=(\d+)", query)
        timeout = aiohttp.ClientTimeout(total=15)
        out: list[Track] = []
        async with aiohttp.ClientSession(timeout=timeout) as s:
            if kind == "song" or song_id:
                data = await self._get(s, f"{store}/songs/{song_id[1] if song_id else _id}")
                items = data.get("data", [])
            elif kind == "album":
                data = await self._get(s, f"{store}/albums/{_id}", {"include": "tracks"})
                items = (data["data"][0].get("relationships", {}).get("tracks", {}).get("data", []))
            else:
                data = await self._get(s, f"{store}/playlists/{_id}", {"include": "tracks"})
                items = (data["data"][0].get("relationships", {}).get("tracks", {}).get("data", []))
        for it in items[:limit]:
            a = it.get("attributes", {})
            out.append(self._track(
                a.get("name", ""), a.get("artistName", ""), a.get("durationInMillis", 0),
                a.get("url") or url, (a.get("artwork") or {}).get("url"), user, m_id,
            ))
        for t in out[:1]:
            t.message_id = m_id
        return out

    async def _via_page(self, m, url: str, user: str, m_id: int) -> list[Track]:
        """API ke bina: page ke og:title se naam nikalo (sirf ek gaana)."""
        timeout = aiohttp.ClientTimeout(total=12)
        async with aiohttp.ClientSession(timeout=timeout, headers={"User-Agent": "Mozilla/5.0"}) as s:
            async with s.get(url) as r:
                html = await r.text()
        t = re.search(r'<meta property="og:title" content="([^"]+)"', html)
        if not t:
            return []
        title = re.sub(r"\s+on Apple Music$", "", t[1]).strip()
        # "Song by Artist" ya "Album by Artist"
        name, _, artist = title.rpartition(" by ")
        if not name:
            name, artist = title, ""
        if m["kind"] == "playlist":
            return []   # playlist ke liye API chahiye
        return [self._track(name, artist, 0, url, None, user, m_id)]
