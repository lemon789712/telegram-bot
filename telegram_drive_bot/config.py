import os

# dotenv optional: если пакет не установлен, просто пропустим загрузку .env
try:
	from dotenv import load_dotenv
	load_dotenv()
except Exception:
	pass

# Токен бота Telegram. Если переменная окружения не задана, используется захардкоженное значение.
# Внимание: хранение токена в коде небезопасно, рекомендуется использовать .env или переменные окружения.
BOT_TOKEN = os.getenv("BOT_TOKEN", "8323370317:AAF4s59tNdxmwQ3Ky_R3-76JqsKcgcKTu_A")

# Путь к service account json для Google Drive API (можно оставить по умолчанию)
SERVICE_FILE = os.getenv("SERVICE_FILE", "secret-medium-482203-u6-d9fd06560236.json")

# ID общего диска (Shared drive)
DRIVE_ID = os.getenv("DRIVE_ID", "0AJVkdGNhd-rRUk9PVA")

# Корневая папка на диске
ROOT_NAME = os.getenv("ROOT_NAME", "disk")

# Языки для easyocr через запятую, например: "en,as,bn"
OCR_LANGS = [s.strip() for s in os.getenv("OCR_LANGS", "en,as,bn").split(",") if s.strip()]

# Области доступа для Google Drive API
SCOPES = ["https://www.googleapis.com/auth/drive"]

# Время ожидания (сек) для объединения фото в альбом перед отправкой сообщения
ALBUM_WAIT = float(os.getenv("ALBUM_WAIT", "2.0"))
