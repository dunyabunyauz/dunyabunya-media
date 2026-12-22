"""Barcha sozlamalar .env / Render environment'dan o'qiladi."""
import os
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

load_dotenv()


def _bool(key: str, default: str = "false") -> bool:
    return os.getenv(key, default).strip().lower() in ("1", "true", "yes", "ha")


def _int_list(key: str) -> list[int]:
    raw = os.getenv(key, "").strip()
    if not raw:
        return []
    return [int(x) for x in raw.replace(" ", "").split(",") if x]


# ---------- Telegram ----------
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
ADMIN_IDS = _int_list("ADMIN_IDS")
MEDIA_GROUP_ID = os.getenv("MEDIA_GROUP_ID", "").strip()
REPORT_GROUP_ID = os.getenv("REPORT_GROUP_ID", "").strip()
TELEGRAM_CHANNEL_ID = os.getenv("TELEGRAM_CHANNEL_ID", "").strip()


def _int_or_zero(key: str, default: str) -> int:
    try:
        return int(os.getenv(key, default) or 0)
    except ValueError:
        return 0


# ---------- Topiklar (forum thread_id) ----------
# Har topik o'z formatiga ketadi. Render env'dan o'zgartirish mumkin.
TOPIC_VIDEO = _int_or_zero("TOPIC_VIDEO", "31")       # 🎬 Video post -> Reels + TG + FB
TOPIC_STORIES = _int_or_zero("TOPIC_STORIES", "32")   # 📸 Stories -> IG Story + TG
TOPIC_CAROUSEL = _int_or_zero("TOPIC_CAROUSEL", "33") # 🖼 Carusel -> IG Carousel + TG album

# ---------- Tools brendi (2-TG kanal, IG esa asosiy) ----------
# "tools" topik: shu topikdagi post boshqa TG kanalga boradi; IG o'sha asosiy (IG_USER_ID).
TOPIC_TOOLS = _int_or_zero("TOPIC_TOOLS", "0")                 # tools topik thread_id
TOOLS_CHANNEL_ID = os.getenv("TOOLS_CHANNEL_ID", "").strip()   # tools TG kanali (@username yoki -100..)
TOOLS_IG_USER_ID = os.getenv("TOOLS_IG_USER_ID", "").strip()   # bo'sh bo'lsa asosiy IG ishlatiladi

# ---------- Vaqt ----------
TIMEZONE_NAME = os.getenv("TIMEZONE", "Asia/Tashkent")
TZ = ZoneInfo(TIMEZONE_NAME)
POST_TIMES = [t.strip() for t in os.getenv("POST_TIMES", "19:00,20:30").split(",") if t.strip()]

# ---------- R2 ----------
R2_ACCOUNT_ID = os.getenv("R2_ACCOUNT_ID", "")
R2_ACCESS_KEY_ID = os.getenv("R2_ACCESS_KEY_ID", "")
R2_SECRET_ACCESS_KEY = os.getenv("R2_SECRET_ACCESS_KEY", "")
R2_BUCKET = os.getenv("R2_BUCKET", "dunyabunya-media")
R2_PUBLIC_BASE_URL = os.getenv("R2_PUBLIC_BASE_URL", "").rstrip("/")
R2_ENDPOINT = f"https://{R2_ACCOUNT_ID}.r2.cloudflarestorage.com" if R2_ACCOUNT_ID else ""

# ---------- Meta ----------
IG_USER_ID = os.getenv("IG_USER_ID", "")
FB_PAGE_ID = os.getenv("FB_PAGE_ID", "")
META_PAGE_ACCESS_TOKEN = os.getenv("META_PAGE_ACCESS_TOKEN", "")
META_API_VERSION = os.getenv("META_API_VERSION", "v21.0")
META_BASE = f"https://graph.facebook.com/{META_API_VERSION}"

# ---------- YouTube ----------
YOUTUBE_CLIENT_ID = os.getenv("YOUTUBE_CLIENT_ID", "")
YOUTUBE_CLIENT_SECRET = os.getenv("YOUTUBE_CLIENT_SECRET", "")
YOUTUBE_REFRESH_TOKEN = os.getenv("YOUTUBE_REFRESH_TOKEN", "")
YOUTUBE_PRIVACY = os.getenv("YOUTUBE_PRIVACY", "public")

# ---------- Platforma kalitlari ----------
POST_TO_TELEGRAM = _bool("POST_TO_TELEGRAM", "true")
POST_TO_INSTAGRAM_REELS = _bool("POST_TO_INSTAGRAM_REELS", "true")
POST_TO_INSTAGRAM_STORY = _bool("POST_TO_INSTAGRAM_STORY", "true")
POST_TO_FACEBOOK = _bool("POST_TO_FACEBOOK", "true")
POST_TO_YOUTUBE = _bool("POST_TO_YOUTUBE", "true")

# ---------- Userbot (katta fayllar uchun, >20MB) ----------
TG_API_ID = os.getenv("TG_API_ID", "")
TG_API_HASH = os.getenv("TG_API_HASH", "")
TG_SESSION_STRING = os.getenv("TG_SESSION_STRING", "")

# ---------- Web ----------
PORT = int(os.getenv("PORT", "10000"))


def missing_required() -> list[str]:
    """Ishga tushganda yetishmayotgan muhim kalitlarni qaytaradi (ogohlantirish uchun)."""
    required = {
        "TELEGRAM_BOT_TOKEN": TELEGRAM_BOT_TOKEN,
        "ADMIN_IDS": ADMIN_IDS,
        "R2_ACCOUNT_ID": R2_ACCOUNT_ID,
        "R2_ACCESS_KEY_ID": R2_ACCESS_KEY_ID,
        "R2_SECRET_ACCESS_KEY": R2_SECRET_ACCESS_KEY,
    }
    return [k for k, v in required.items() if not v]
