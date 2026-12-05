# ==============================================================================
# config.py - Configuration
# ==============================================================================
# Sirf zaroori variables: API, tokens, IDs, DB, assistants, links.
# Bot ka koi logic yahan nahi hai. .env ko kabhi commit mat karna.
# ==============================================================================

from os import getenv
from typing import List
from dotenv import load_dotenv

load_dotenv()


class Config:
    def __init__(self):

        # TELEGRAM API CREDENTIALS
        self.API_ID: int = int(getenv("API_ID", "38680935"))
        self.API_HASH: str = getenv("API_HASH", "03f7d4fa2cc03a46fe8864d10062770a")

        # BOT CONFIGURATION
        self.BOT_TOKEN: str = getenv("BOT_TOKEN", "8933495731:AAHZhM-G3a1s8PGNiRIznLkQTzAWhD5iyVE")
        self.OWNER_ID: int = int(getenv("OWNER_ID", "8690513553"))

        # LOGGING
        # LOG_GROUP_ID : saare errors / logs / new user / new chat yahin aayenge
        # LOG_CHANNEL_ID : optional channel (sirf announcements / backup logs)
        self.LOG_GROUP_ID: int = self._parse_int_env("LOG_GROUP_ID", "-1003744565932")
        self.LOG_CHANNEL_ID: int = self._parse_int_env("LOG_CHANNEL_ID", "-1003455882397")

        # DATABASE
        self.MONGO_URL: str = getenv("MONGO_DB_URI", "mongodb+srv://ShreyanshRaghuvanshi:Irabanbhuti123@cluster0.qwjo5vb.mongodb.net/?appName=Cluster0")

        # MUSIC BOT LIMITS
        self.DURATION_LIMIT: int = int(getenv("DURATION_LIMIT", "300")) * 60
        self.QUEUE_LIMIT: int = int(getenv("QUEUE_LIMIT", "30"))
        self.PLAYLIST_LIMIT: int = int(getenv("PLAYLIST_LIMIT", "20"))
        self.PLAYLIST_MAX: int = int(getenv("PLAYLIST_MAX", "60"))

        # ASSISTANT SESSIONS (kam se kam ek zaroori)
        self.SESSION1: str = getenv("STRING_SESSION", "BQHBWlEAm0jqOyMWhSJuNAXj6231bNPLxIAXdt7-UpvO7r3bpIKGXJs9UfPVbGkQ0go2e6gPkqKo4zX6Ly0uEV3E87JBdv97e6K9evoy_77_kK5IdQiYYc3K3Er0lajWAyI003d2DsRgUgWfPqrpd2wZI5QyrBWPpds1PvoAlbghjYZVJtCDPPxV53biZPCozhZcGc835QtA4mPaE4hNqJZpCjjXkqh_V5rlNXZJi1Hrth7T1zE5CCqgHEQaFjls5esLVfHf4n-9gd1LF7d5w8NEJEDyMwXofy0T2fXC3CfjXSsQFAsCooA_9jeFQwqcy5aF8gMTkcR5bUvf4nU_msabB6FQvAAAAAIPCFEpAA")
        self.SESSION2: str = getenv("STRING_SESSION2", "BQHBWlEAq6UfnLtUnjr18wyuLw4zeOwwq2OFaXvhtE02Zuoe5LU74IOvKkBHW8z7TrZUauqDYlwFC_02DY5g4bw2nrqnN7W4oux-R-GUMc5TX2AFK65GNPb8kwBGCEvNgbJWFgYxJLpCBS9kgsMMX0OBfDLFD1RHdWGJK2EERJBiIhBT-Ml2_q6fBirFoQjPT9zWJCuBhwuH0e_Hpa8jg4FMWIsW2l7Cn1X840VoDBSyYjafD126CkNZ7SaHLaTK9tzfPjxirLNIvw0ZzYBHhHXaebfQFf1embIoY-LfsUIonQLqC2sdd9dZp6M034-80nhc_xiobYtMp21XpluaRyQrfz7y_AAAAAIQ_r59AA")
        self.SESSION3: str = getenv("STRING_SESSION3", "")

        # ============ MUSIC SOURCES / APIs ============
        # YouTube Data API v3 (optional - search fallback)
        self.YOUTUBE_API_KEY: str = getenv("YOUTUBE_API_KEY", "ShrutiBotsr68DrAMXSXVqg9sggI2G")

        # Spotify (https://developer.spotify.com/dashboard)
        self.SPOTIFY_CLIENT_ID: str = getenv("SPOTIFY_CLIENT_ID", "")
        self.SPOTIFY_CLIENT_SECRET: str = getenv("SPOTIFY_CLIENT_SECRET", "")

        # Apple Music (Apple Developer account se)
        self.APPLE_MUSIC_TEAM_ID: str = getenv("APPLE_MUSIC_TEAM_ID", "")
        self.APPLE_MUSIC_KEY_ID: str = getenv("APPLE_MUSIC_KEY_ID", "")
        self.APPLE_MUSIC_PRIVATE_KEY: str = getenv("APPLE_MUSIC_PRIVATE_KEY", "")

        # YouTube cookies (yt-dlp) - pastebin/batbin/paste.ee/rentry links
        self.COOKIES_URL: List[str] = self._parse_cookies()

        # ============ DEVELOPER INFO (/start me dikhega) ============
        self.DEV_NAME: str = getenv("DEV_NAME", "Shreyansh Raghuvanshi")
        self.DEV_USERNAME: str = getenv("DEV_USERNAME", "@Shreyansh_Raghuvanshi01")
        self.DEV_GITHUB: str = getenv("DEV_GITHUB", "https://github.com/sm1302365-gif/OpenHeartsMusic.git")

        # SUPPORT LINKS
        self.SUPPORT_CHANNEL: str = getenv("SUPPORT_CHANNEL", "https://t.me/betabot_hub")
        self.SUPPORT_CHAT: str = getenv("SUPPORT_CHAT", "https://t.me/betabot_support")

        # FEATURE FLAGS
        self.QUEUE_END_MESSAGE: bool = self._str_to_bool(getenv("QUEUE_END_MESSAGE", "False"))
        self.AUTO_LEAVE: bool = self._str_to_bool(getenv("AUTO_LEAVE", "False"))
        self.THUMB_GEN: bool = self._str_to_bool(getenv("THUMB_GEN", "True"))
        self.VIDEO_MAX_HEIGHT: int = self._parse_video_height()

        # IMAGE URLS
        self.DEFAULT_THUMB: str = getenv("DEFAULT_THUMB", "")
        self.PING_IMG: str = getenv("PING_IMG", "https://cdn.corenexis.com/f/8A7bU6dlIMn.jpg")
        self.START_IMG: str = getenv("START_IMG", "https://cdn.corenexis.com/f/V0NzaCMLCcp.jpg")

        # MODERATION
        self.EXCLUDED_CHATS: List[int] = self._parse_excluded_chats()
        self.EXCLUDED_USERNAMES: List[str] = getenv("EXCLUDED_USERNAMES", "").split()

    @property
    def DEV_LINK(self) -> str:
        user = self.DEV_USERNAME.lstrip("@")
        return f"https://t.me/{user}" if user else ""

    def _parse_video_height(self) -> int:
        default_height = 1080
        try:
            height = int(getenv("VIDEO_MAX_HEIGHT", str(default_height)))
        except (TypeError, ValueError):
            return default_height
        if height <= 0:
            return 0
        return max(360, min(height, 1080))

    def _parse_excluded_chats(self) -> List[int]:
        excluded = getenv("EXCLUDED_CHATS", "")
        chat_ids = []
        for chat_id in excluded.split(","):
            chat_id = chat_id.strip()
            if chat_id.lstrip("-").isdigit():
                chat_ids.append(int(chat_id))
        return chat_ids

    def _parse_cookies(self) -> List[str]:
        cookie_str = getenv("COOKIE_URL", "")
        if not cookie_str:
            return []
        valid_sources = ["batbin.me", "pastebin.com", "paste.ee", "rentry.co"]
        return [
            url.strip()
            for url in cookie_str.split()
            if url.strip() and any(source in url for source in valid_sources)
        ]

    @staticmethod
    def _parse_int_env(name: str, default: int = 0) -> int:
        value = getenv(name)
        if value is None or value == "":
            value = default
        try:
            return int(str(value).strip())
        except (TypeError, ValueError):
            try:
                return int(str(default).strip())
            except (TypeError, ValueError):
                return 0

    @staticmethod
    def _str_to_bool(value: str) -> bool:
        return value.lower() in ("true", "1", "yes", "y", "on")

    def check(self) -> None:
        required_vars = {
            "API_ID": self.API_ID,
            "API_HASH": self.API_HASH,
            "BOT_TOKEN": self.BOT_TOKEN,
            "MONGO_DB_URI": self.MONGO_URL,
            "OWNER_ID": self.OWNER_ID,
            "STRING_SESSION": self.SESSION1,
        }
        missing = [
            name for name, value in required_vars.items()
            if not value or (isinstance(value, int) and value == 0)
        ]
        if missing:
            raise SystemExit(
                f"❌ Missing required environment variables: {', '.join(missing)}\n"
                f"Please check your .env file and ensure all required variables are set."
            )
