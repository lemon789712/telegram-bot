# Telegram Drive OCR Bot

Коротко: бот принимает фотографии (чеки/накладные), извлекает текст через OCR (easyocr), парсит номер кошелька/магазин/получателя и загружает изображение в Google Drive.

Настройка:

1. Создайте виртуальное окружение и установите зависимости:

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

2. Подготовьте `service_account.json` для доступа к Google Drive и поместите в папку проекта (или укажите путь через переменную `SERVICE_FILE`).

3. Задайте переменные окружения (или создайте `.env`):

```
BOT_TOKEN=ваш_токен_telegram
SERVICE_FILE=service_account.json
DRIVE_ID=ID_общего_диска
```

4. Запустите бота:

```bash
python drive.py
```

Файлы:
- [config.py](config.py) — загрузка конфигурации из `.env`/окружения
- [drive.py](drive.py) — основной код бота
- [requirements.txt](requirements.txt) — зависимости

Дальнейшие улучшения: обработка ошибок API с ретраями, unit-тесты, CI, мониторинг.
