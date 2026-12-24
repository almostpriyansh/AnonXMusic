from os import getenv
from dotenv import load_dotenv

load_dotenv()


def _bool(name: str, default: str = "False") -> bool:
    return getenv(name, default).lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int = 0) -> int:
    raw = getenv(name, "")
    if raw is None or str(raw).strip() == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _urls(name: str) -> list[str]:
    raw = getenv(name, "") or ""
    parts = []
    for chunk in raw.replace(",", " ").split():
        if chunk.startswith("http://") or chunk.startswith("https://"):
            parts.append(chunk.strip())
    return parts


class Config:
    def __init__(self):
        self.API_ID = _int("API_ID", 0)
        self.API_HASH = getenv("API_HASH")

        self.BOT_TOKEN = getenv("BOT_TOKEN")
        self.MONGO_URL = getenv("MONGO_URL")

        self.LOGGER_ID = _int("LOGGER_ID", 0)
        self.OWNER_ID = _int("OWNER_ID", 0)

        self.DURATION_LIMIT = _int("DURATION_LIMIT", 60) * 60
        self.QUEUE_LIMIT = _int("QUEUE_LIMIT", 20)
        self.PLAYLIST_LIMIT = _int("PLAYLIST_LIMIT", 20)

        self.SESSION1 = getenv("SESSION", None)
        self.SESSION2 = getenv("SESSION2", None)
        self.SESSION3 = getenv("SESSION3", None)

        self.SUPPORT_CHANNEL = getenv("SUPPORT_CHANNEL", "https://t.me/fallenx")
        self.SUPPORT_CHAT = getenv("SUPPORT_CHAT", "https://t.me/DevilsHeavenMF")

        self.AUTO_LEAVE: bool = _bool("AUTO_LEAVE", "False")
        self.AUTO_END: bool = _bool("AUTO_END", "False")

        self.THUMB_GEN: bool = _bool("THUMB_GEN", "True")
        self.VIDEO_PLAY: bool = _bool("VIDEO_PLAY", "True")

        self.LANG_CODE = getenv("LANG_CODE", "en")

        # Accept any http(s) cookie URL. COOKIES_URL is kept for compatibility.
        self.COOKIES_URL = _urls("COOKIES_URL")
        self.COOKIES_FILE = getenv("COOKIES_FILE", "") or ""
        self.PROXY = getenv("PROXY", "") or getenv("YTDLP_PROXY", "") or ""
        self.YTDLP_PLAYER_CLIENTS = [
            c.strip()
            for c in getenv("YTDLP_PLAYER_CLIENTS", "default,tv,android,web_safari").split(",")
            if c.strip()
        ]
        self.CONCURRENT_FRAGMENTS = max(1, _int("CONCURRENT_FRAGMENTS", 8))
        self.USE_ARIA2: bool = _bool("USE_ARIA2", "True")

        self.CACHE_TTL = max(60, _int("CACHE_TTL", 6 * 3600))
        self.CACHE_MAX_MB = max(64, _int("CACHE_MAX_MB", 2048))
        self.VIDEO_QUALITY = getenv("VIDEO_QUALITY", "480").strip() or "480"
        self.AUDIO_QUALITY = getenv("AUDIO_QUALITY", "high").strip().lower() or "high"
        self.PERSIST_QUEUE: bool = _bool("PERSIST_QUEUE", "False")

        self.SPOTIFY_CLIENT_ID = getenv("SPOTIFY_CLIENT_ID", "") or ""
        self.SPOTIFY_CLIENT_SECRET = getenv("SPOTIFY_CLIENT_SECRET", "") or ""

        self.DEFAULT_THUMB = getenv(
            "DEFAULT_THUMB", "https://te.legra.ph/file/3e40a408286d4eda24191.jpg"
        )
        self.PING_IMG = getenv("PING_IMG", "https://files.catbox.moe/haagg2.png")
        self.START_IMG = getenv("START_IMG", "https://files.catbox.moe/zvziwk.jpg")

        extra_leave = getenv("AUTO_LEAVE_SKIP", "") or ""
        self.AUTO_LEAVE_SKIP = []
        for item in extra_leave.replace(",", " ").split():
            try:
                self.AUTO_LEAVE_SKIP.append(int(item))
            except ValueError:
                continue

    def check(self):
        missing = [
            var
            for var in ["API_ID", "API_HASH", "BOT_TOKEN", "MONGO_URL", "LOGGER_ID", "OWNER_ID", "SESSION1"]
            if not getattr(self, var)
        ]
        if missing:
            raise SystemExit(f"Missing required environment variables: {', '.join(missing)}")
