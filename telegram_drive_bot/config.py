import importlib
import os
from importlib.util import find_spec

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - optional runtime dependency
    def load_dotenv(*_args, **_kwargs):
        return False

load_dotenv()

def normalize_paddle_lang(lang: str) -> str:
    if not lang:
        return "ar"
    mapping = {
        "arabic": "ar",
    }
    return mapping.get(lang.strip().lower(), lang.strip())

BOT_TOKEN = os.getenv("BOT_TOKEN") or os.getenv("TG_BOT_TOKEN")
SERVICE_FILE = os.getenv("SERVICE_FILE", "service_account.json")
DRIVE_ID = os.getenv("DRIVE_ID")
ROOT_NAME = os.getenv("ROOT_NAME", "disk")
OCR_LANGS = [s.strip() for s in os.getenv("OCR_LANGS", "en,ru").split(",") if s.strip()]
PADDLE_OCR_LANG = normalize_paddle_lang(os.getenv("PADDLE_OCR_LANG", "ar"))
OCR_MIN_DIM = int(os.getenv("OCR_MIN_DIM", "800"))
OCR_SNIPPET_LENGTH = int(os.getenv("OCR_SNIPPET_LENGTH", "800"))
OCR_MIN_TEXT_LENGTH = int(os.getenv("OCR_MIN_TEXT_LENGTH", "20"))
OCR_CROP_TOP_PCT = float(os.getenv("OCR_CROP_TOP_PCT", "0.05"))
OCR_CROP_BOTTOM_PCT = float(os.getenv("OCR_CROP_BOTTOM_PCT", "0.08"))
OCR_CROP_LEFT_PCT = float(os.getenv("OCR_CROP_LEFT_PCT", "0.02"))
OCR_CROP_RIGHT_PCT = float(os.getenv("OCR_CROP_RIGHT_PCT", "0.02"))
SCOPES = ["https://www.googleapis.com/auth/drive"]
ALBUM_WAIT = float(os.getenv("ALBUM_WAIT", "2.0"))
ADMIN_CHAT_ID = os.getenv("ADMIN_CHAT_ID")

DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY")
DEEPSEEK_API_URL = os.getenv("DEEPSEEK_API_URL", "https://api.deepseek.com/chat/completions")
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
DEEPSEEK_TIMEOUT = float(os.getenv("DEEPSEEK_TIMEOUT", "20"))

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()

if find_spec("config_local"):
    config_local = importlib.import_module("config_local")
    BOT_TOKEN = BOT_TOKEN or getattr(config_local, "BOT_TOKEN", None)
    SERVICE_FILE = os.getenv("SERVICE_FILE", getattr(config_local, "SERVICE_FILE", SERVICE_FILE))
    DRIVE_ID = os.getenv("DRIVE_ID", getattr(config_local, "DRIVE_ID", DRIVE_ID))
    ROOT_NAME = os.getenv("ROOT_NAME", getattr(config_local, "ROOT_NAME", ROOT_NAME))
    PADDLE_OCR_LANG = normalize_paddle_lang(getattr(config_local, "PADDLE_OCR_LANG", PADDLE_OCR_LANG))
