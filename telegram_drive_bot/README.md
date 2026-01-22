# Telegram Drive OCR Bot

Бот принимает фотографии/альбомы, делает OCR (easyocr), извлекает магазин/получателя/номера, загружает файлы в Google Drive и (опционально) нормализует поля через DeepSeek.

## Требования

- Python 3.10+
- Ubuntu/VPS для production
- Доступ к Google Drive через service account

## Установка

```bash
cd /opt/telegram_drive_bot
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Переменные окружения

Создайте `.env` на основе `.env.example` (файл **не коммитится**):

```bash
cp .env.example .env
nano .env
```

Минимально необходимо задать:

```
BOT_TOKEN=your_telegram_bot_token
SERVICE_FILE=/opt/telegram_drive_bot/service_account.json
DRIVE_ID=your_shared_drive_id
```

DeepSeek (опционально):

```
DEEPSEEK_API_KEY=your_deepseek_key
```

Для обратной совместимости можно создать `config_local.py` (не коммитится),
но приоритет всегда за переменными окружения.

## Запуск вручную

```bash
source .venv/bin/activate
python drive.py
```

## systemd (production)

1. Скопируйте unit файл в `/etc/systemd/system`:

```bash
sudo cp tg-bot.service /etc/systemd/system/tg-bot.service
```

2. Обновите пути в unit файле, если каталог проекта отличается.

3. Запустите сервис:

```bash
sudo systemctl daemon-reload
sudo systemctl enable tg-bot.service
sudo systemctl start tg-bot.service
```

Логи:

```bash
journalctl -u tg-bot.service -f
```

## Файлы проекта

- [config.py](config.py) — конфигурация из окружения
- [drive.py](drive.py) — основной код бота
- [requirements.txt](requirements.txt) — зависимости
- [.env.example](.env.example) — пример переменных окружения
- [tg-bot.service](tg-bot.service) — systemd unit

## Примечания

- Без `DEEPSEEK_API_KEY` бот работает в штатном режиме и не вызывает DeepSeek.
- DeepSeek заполняет только отсутствующие поля и возвращает JSON.
