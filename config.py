from os import getenv
from typing import List
from dotenv import load_dotenv

load_dotenv()


class Config:
    def __init__(self):
        self.API_ID: int = self._parse_int_env("API_ID", "38680935")
        self.API_HASH: str = getenv("API_HASH", "03f7d4fa2cc03a46fe8864d10062770a")

        self.BOT_TOKEN: str = getenv("BOT_TOKEN", "")
        self.OWNER_ID: int = self._parse_int_env("OWNER_ID", "0")

        self.LOG_GROUP_ID: int = self._parse_int_env("LOG_GROUP_ID", "0")
        self.LOG_CHANNEL_ID: int = self._parse_int_env("LOG_CHANNEL_ID", "0")

        self.MONGO_URL: str = getenv("MONGO_DB_URI", "")

        self.DURATION_LIMIT: int = int(getenv("DURATION_LIMIT", "300")) * 60
        self.QUEUE_LIMIT: int = int(getenv("QUEUE_LIMIT", "30"))
        self.PLAYLIST_LIMIT: int = int(getenv("PLAYLIST_LIMIT", "20"))
        self.PLAYLIST_MAX: int = int(getenv("PLAYLIST_MAX", "60"))

        self.SESSION1: str = getenv("STRING_SESSION", "")
        self.SESSION2: str = getenv("STRING_SESSION2", "")
        self.SESSION3: str = getenv("STRING_SESSION3", "")

        self.YOUTUBE_API_KEY: str = getenv("YOUTUBE_API_KEY", "ShrutiBotsr68DrAMXSXVqg9sggI2G")

        self.SPOTIFY_CLIENT_ID: str = getenv("SPOTIFY_CLIENT_ID", "")
        self.SPOTIFY_CLIENT_SECRET: str = getenv("SPOTIFY_CLIENT_SECRET", "")

        self.APPLE_MUSIC_TEAM_ID: str = getenv("APPLE_MUSIC_TEAM_ID", "")
        self.APPLE_MUSIC_KEY_ID: str = getenv("APPLE_MUSIC_KEY_ID", "")
        self.APPLE_MUSIC_PRIVATE_KEY: str = getenv("APPLE_MUSIC_PRIVATE_KEY", "")

        self.COOKIES_URL: List[str] = self._parse_cookies()

        self.DEV_NAME: str = getenv("DEV_NAME", "Shreyansh Raghuvanshi")
        self.DEV_USERNAME: str = getenv("DEV_USERNAME", "@Shreyansh_Raghuvanshi01")
        self.DEV_GITHUB: str = getenv("DEV_GITHUB", "https://github.com/sm1302365-gif/OpenHeartsMusic.git")

        self.SUPPORT_CHANNEL: str = getenv("SUPPORT_CHANNEL", "https://t.me/betabot_hub")
        self.SUPPORT_CHAT: str = getenv("SUPPORT_CHAT", "https://t.me/betabot_support")

        self.QUEUE_END_MESSAGE: bool = self._str_to_bool(getenv("QUEUE_END_MESSAGE", "False"))
        self.AUTO_LEAVE: bool = self._str_to_bool(getenv("AUTO_LEAVE", "False"))
        self.THUMB_GEN: bool = self._str_to_bool(getenv("THUMB_GEN", "True"))
        self.VIDEO_MAX_HEIGHT: int = self._parse_video_height()

        self.DEFAULT_THUMB: str = getenv("DEFAULT_THUMB", "")
        self.PING_IMG: str = getenv("PING_IMG", "https://cdn.corenexis.com/f/8A7bU6dlIMn.jpg")
        self.START_IMG: str = getenv("START_IMG", "https://cdn.corenexis.com/f/V0NzaCMLCcp.jpg")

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
