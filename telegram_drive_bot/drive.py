# --- Функция для очистки и извлечения номера телефона из строки OCR ---
def ocr_phone_cleanup(text):
    import re
    text = text.upper()
    replace_map = {
        'O': '0', 'I': '1', 'L': '1', 'S': '5', 'Z': '2', 'B': '8'
    }
    for k, v in replace_map.items():
        text = text.replace(k, v)
    cleaned = re.sub(r'[^0-9]', '', text)
    match = re.search(r'\d{11}', cleaned)
    return match.group(0) if match else None
# --- Вспомогательная функция для OCR с координатами ---
def parse_text_blocks(path):
    """
    Выполняет OCR с координатами блоков текста с помощью easyocr.
    Возвращает список кортежей (text, center_x, center_y), где center_x и center_y — координаты центра блока (от 0 до 1).
    """
    reader = get_ocr_reader()
    result = reader.readtext(path, detail=1)
    blocks = []
    for bbox, text, conf in result:
        # bbox: [[x1, y1], [x2, y2], [x3, y3], [x4, y4]]
        xs = [p[0] for p in bbox]
        ys = [p[1] for p in bbox]
        center_x = (min(xs) + max(xs)) / 2
        center_y = (min(ys) + max(ys)) / 2
        # Нормализуем координаты (0..1) относительно размера изображения
        # Для этого нужно узнать размер изображения
        from PIL import Image
        with Image.open(path) as img:
            w, h = img.size
        norm_x = center_x / w if w else 0
        norm_y = center_y / h if h else 0
        blocks.append((text, norm_x, norm_y))
    return blocks

# === Вспомогательные функции ===
def split_compound_name(s: str) -> str:
    """
    Разделяет слитые названия магазинов по известным суффиксам и CamelCase.
    """
    import re
    if not s:
        return s
    if " " in s:
        return re.sub(r"\s+", " ", s).strip()
    up = s.upper()
    keywords = ["ENTERPRISE", "ENTERPRIZE", "STORE", "FASHION", "MART", "CENTER", "BAZAAR", "MARKET", "OUTLET", "LIMITED", "LTD"]
    for kw in keywords:
        if up.endswith(kw):
            return s[:-len(kw)].strip() + " " + s[-len(kw):].strip()
    for kw in keywords:
        if kw in up:
            idx = up.find(kw)
            left = s[:idx].strip()
            right = s[idx:].strip()
            if left:
                return f"{left} {right}".strip()
            return right
    split = re.sub(r'(?<=[a-zа-яё])(?=[A-ZА-ЯЁ])', ' ', s)
    if split != s:
        return split
    split2 = re.sub(r'([A-Z][a-z]+)', r' \1', s).strip()
    if split2 != s:
        return split2
    if len(s) > 12:
        parts = [s[i:i+8] for i in range(0, len(s), 8)]
        return " ".join(parts)
    return s

def normalize_shop_name(s: str) -> str:
    """
    Нормализует название магазина: убирает лишние пробелы, приводит к Title Case.
    """
    import re
    if not s:
        return s
    s = re.sub(r"\s+", " ", s).strip()
    return s.title()

def extract_text(path):
    reader = get_ocr_reader()
    r = reader.readtext(path, detail=0)
    return "\n".join(r)
import os
import re
import tempfile
from datetime import datetime
import re
import asyncio
import logging
import sys
from pathlib import Path
import traceback

from google.oauth2.service_account import Credentials
from google.auth.exceptions import RefreshError
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from telegram.ext import Application, MessageHandler, filters, CommandHandler, CallbackQueryHandler
from telegram import InlineKeyboardButton, InlineKeyboardMarkup

import config


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


# Конфигурация
BOT_TOKEN = config.BOT_TOKEN
SERVICE_FILE = config.SERVICE_FILE
DRIVE_ID = config.DRIVE_ID
ROOT_NAME = config.ROOT_NAME
albums = {}

################ GOOGLE ################

try:
    creds = Credentials.from_service_account_file(SERVICE_FILE, scopes=config.SCOPES)
    drive = build("drive", "v3", credentials=creds)
except Exception as e:
    logger.exception("Не удалось инициализировать Google Drive клиент: %s", e)
    drive = None


def get_or_create_folder(name, parent=None):
    if drive is None:
        raise RuntimeError("Google Drive client не инициализирован")

    query = f"name='{name}' and mimeType='application/vnd.google-apps.folder'"
    if parent:
        query += f" and '{parent}' in parents"

    try:
        res = drive.files().list(
            q=query,
            supportsAllDrives=True,
            includeItemsFromAllDrives=True,
            corpora="drive",
            driveId=DRIVE_ID
        ).execute()

        files = res.get("files", [])
        if files:
            return files[0]["id"]

        metadata = {
            "name": name,
            "mimeType": "application/vnd.google-apps.folder",
            "parents": [parent] if parent else [DRIVE_ID]
        }

        folder = drive.files().create(
            body=metadata,
            fields="id",
            supportsAllDrives=True
        ).execute()

        return folder["id"]
    except RefreshError as e:
        logger.exception("Ошибка авторизации Google Drive (RefreshError) при создании/поиске папки '%s': %s", name, e)
        # Подсказка: чаще всего причина — неверное системное время или повреждённый service account key
        raise RuntimeError("Google Drive auth error: проверьте системное время и service_account.json") from e
    except Exception:
        logger.exception("Ошибка при создании/поиске папки '%s'", name)
        raise


def upload_file(path, parent):
    if drive is None:
        raise RuntimeError("Google Drive client не инициализирован")

    file_metadata = {"name": os.path.basename(path), "parents": [parent]}
    media = MediaFileUpload(path, resumable=True)

    try:
        uploaded = drive.files().create(
            body=file_metadata,
            media_body=media,
            fields="id, webViewLink",
            supportsAllDrives=True
        ).execute()

        return uploaded.get("webViewLink")
    except RefreshError as e:
        logger.exception("Ошибка авторизации Google Drive (RefreshError) при загрузке файла %s: %s", path, e)
        raise RuntimeError("Google Drive auth error: проверьте системное время и service_account.json") from e
    except Exception:
        logger.exception("Ошибка загрузки файла %s", path)
        raise


################ OCR ################
# Ленивая инициализация easyocr.Reader
_ocr_reader = None
def get_ocr_reader():
    global _ocr_reader
    if _ocr_reader is None:
        import easyocr
        _ocr_reader = easyocr.Reader(['en', 'ru'], gpu=False)  # только поддерживаемые языки
    return _ocr_reader


def extract_wallet(text):
    """
    Ищет номер кошелька/телефона в тексте: 11-15 подряд идущих цифр (с дефисом/пробелом или без).
    Для Египта: 11 цифр, начинается с 01. Для Бангладеш: 11 цифр, начинается с 01 или 0, либо 13-15 цифр.
    Приоритет: строка рядом с Wallet No, затем любая строка только с цифрами.
    Возвращает номер без дефисов и пробелов, либо 'не найден'.
    """
    import re
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    # 0. Поиск по подписям "номер телефона" на разных языках
    phone_labels = [
        r"wallet\s*no",
        r"phone number",
        r"mobile number",
        r"номер телефона",
        r"номер получателя",
        r"رقم الهاتف المحول",   # араб. номер телефона получателя
        r"رقم الهاتف"           # араб. номер телефона
    ]
    for l in lines:
        for label in phone_labels:
            match = re.search(label, l, re.I)
            if match:
                # Берём только часть строки после подписи
                after_label = l[match.end():].strip()
                # Иногда номер может быть сразу после двоеточия или пробела
                # Например: 'رقم الهاتف المحول : 01036056491'
                m = re.search(r"(01\d{9}|0\d{10}|\d{11,15})", after_label)
                if m:
                    return m.group(0)
                # Иногда номер может быть в начале after_label (после пробела)
                # 1. Номер после подписи (номер получателя)
                receiver_number = None
                for l in lines:
                    for label in phone_labels:
                        match = re.search(label, l, re.I)
                        if match:
                            after_label = l[match.end():].strip()
                            m = re.search(r"(01\d{9}|0\d{10}|\d{11,15})", after_label)
                            if m:
                                receiver_number = m.group(0)
                                break
                    if receiver_number:
                        break

                # 2. Номер из поля для ввода (последний номер в тексте)
                input_number = None
                for l in reversed(lines):
                    l_clean = l.replace("-", "").replace(" ", "")
                    if re.fullmatch(r"01\d{9}", l_clean) or re.fullmatch(r"0\d{10}", l_clean) or re.fullmatch(r"\d{11,15}", l_clean):
                        input_number = l_clean
                        break

                return receiver_number or "не найден", input_number or "не найден"


def extract_shop(text):
    """
    Извлекает название магазина из текста по ключевым словам или по самой длинной строке с буквами.
    Возвращает строку или 'не найден'.
    """
    keywords = [
        "ENTERPRISE", "ENTERPRIZE", "STORE", "FASHION", "MART", "CENTER", "BAZAAR", "MARKET", "OUTLET", "LIMITED", "LTD", "SHOP"
    ]
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    # Сначала ищем по ключевым словам
    for l in lines:
        up = l.upper()
        for kw in keywords:
            if kw in up:
                # Обрезаем всё после ключевого слова
                idx = up.find(kw) + len(kw)
                candidate = l[:idx].strip()
                if len(candidate) >= 3:
                    return split_compound_name(candidate)
    # Если не нашли — ищем самую длинную строку с буквами
    candidates = [l for l in lines if re.search(r"[A-Za-zА-Яа-яЁё]", l)]
    if candidates:
        longest = max(candidates, key=len)
        if len(longest) >= 3:
            return split_compound_name(longest)
    return "не найден"

def extract_receiver(text):
    # Попытка 1: явные метки в тексте (без координат)
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    for l in lines:
        if re.search(r"\b(Receiver|Received by|Payee|Pay to|Paid to)\b", l, flags=re.I):
            m = re.split(r":|\-|–", l, maxsplit=1)
            if len(m) > 1 and m[1].strip():
                return m[1].strip()
            return re.sub(r"\b(Receiver|Received by|Payee|Pay to|Paid to)\b", "", l, flags=re.I).strip()

    # Попытка 2: если доступна позиционная OCR-информация, выберем блок справа
    try:
        # Если path-like строка передана вместо текста, пропускаем (this function expects text)
        # Поэтому мы вызываем parse_text_blocks только из контекста local_test или handle, где у нас есть путь.
        pass
    except Exception:
        pass

    # Попытка 3: без координат — как раньше, но более осторожно
    candidates = []
    for l in lines:
        # исключим явно технические метки и поля с account/number
        if re.search(r"payment|account|your\s+account|your|number|acct|your\s+nagad|your\s+bkash", l, flags=re.I):
            continue
        if len(l.split()) >= 1 and re.search(r"[A-Za-zА-Яа-яЁё]", l):
            if re.search(r"inv\b|invoice|no:|inv no|txid", l, flags=re.I):
                continue
            candidates.append(l)

    for c in candidates:
        parts = c.split()
        if 1 < len(parts) <= 4:
            return c

    if candidates:
        return candidates[0]

    return "не найден"


def detect_country(text, ocr_blocks=None):
    """Определяем страну по тексту и (опционально) по позиционным блокам OCR.
    Возвращает строку-код страны или 'unknown'."""
    # проверяем символы бенгальского письма
    if any(ch in text for ch in "৳ংযআক"):
        return "bangladesh"

    # если доступны блоки — посмотрим на верхнюю область и ключевые слова (Nagad, bKash и т.п.)
    if ocr_blocks:
        for t, cx, cy in ocr_blocks:
            up = t.lower()
            if cy < 0.35:
                if "nagad" in up or "নগদ" in t or "bkash" in up or "বিকাশ" in t:
                    return "bangladesh"
                # наличие бенгальских символов в верхней части
                if any(ch in t for ch in "৳ংযআক"):
                    return "bangladesh"

    if any(ch in text for ch in "ضصءحعغ"):
        return "egypt"
    return "unknown"


################ TELEGRAM ################


async def start(update, context):
    await update.message.reply_text("Бот запущен. Для выбора страны используйте /country")

async def country_menu(update, context):
    chat_id = update.effective_chat.id
    selected = None
    if chat_id in albums and 'selected_country' in albums[chat_id]:
        selected = albums[chat_id]['selected_country']
    country_names = {
        'bangladesh': 'Bangladesh WORK 🇧🇩',
        'egypt': 'Egypt 🇪🇬',
        'unknown': 'Unknown 🌍',
        'ban_bangladesh': 'BAN Bangladesh 🚫🇧🇩',
    }
    keyboard = [
        [InlineKeyboardButton("Bangladesh WORK 🇧🇩", callback_data='country_bangladesh')],
        [InlineKeyboardButton("BAN Bangladesh 🚫🇧🇩", callback_data='country_ban_bangladesh')],
        [InlineKeyboardButton("Egypt 🇪🇬", callback_data='country_egypt')],
        [InlineKeyboardButton("Unknown 🌍", callback_data='country_unknown')],
    ]
    if selected:
        keyboard.append([InlineKeyboardButton("Сбросить выбор страны", callback_data='country_reset')])
    reply_markup = InlineKeyboardMarkup(keyboard)
    msg = 'Выберите страну для работы:'
    if selected:
        msg += f"\nТекущий выбор: {country_names.get(selected, selected)}"
    await update.message.reply_text(msg, reply_markup=reply_markup)

async def country_button(update, context):
    query = update.callback_query
    await query.answer()
    country_map = {
        'country_bangladesh': 'bangladesh',
        'country_egypt': 'egypt',
        'country_unknown': 'unknown',
        'country_ban_bangladesh': 'ban_bangladesh',
    }
    chat_id = query.message.chat_id
    if query.data == 'country_reset':
        if chat_id in albums and 'selected_country' in albums[chat_id]:
            del albums[chat_id]['selected_country']
        await query.edit_message_text('Выбор страны сброшен. Пожалуйста, выберите страну для работы.')
        return
    country_code = country_map.get(query.data, 'unknown')
    if chat_id not in albums:
        albums[chat_id] = {}
    albums[chat_id]['selected_country'] = country_code
    country_names = {
        'bangladesh': 'Bangladesh 🇧🇩',
        'egypt': 'Egypt 🇪🇬',
        'unknown': 'Unknown 🌍',
        'ban_bangladesh': 'BAN Bangladesh 🚫🇧🇩',
    }
    await query.edit_message_text(f'Вы выбрали страну: {country_names.get(country_code, country_code)}')


async def handle(update, context):
    photos = update.message.photo
    if not photos:
        return

    chat_id = update.effective_chat.id
    media_id = update.message.media_group_id or f"single_{update.message.id}"
    # --- Запрет загрузки, если страна не выбрана ---
    if not (chat_id in albums and 'selected_country' in albums[chat_id]):
        await update.message.reply_text("Перед загрузкой скриншотов выберите страну через /country")
        return

    tg_file = await photos[-1].get_file()
    with tempfile.NamedTemporaryFile(delete=False, suffix=".jpg") as tmp:
        await tg_file.download_to_drive(tmp.name)
        path = tmp.name


    # --- Получение имени пользователя Telegram ---
    user = getattr(update.message, 'from_user', None)
    if user is not None:
        display_name = user.full_name if hasattr(user, 'full_name') else (user.first_name if hasattr(user, 'first_name') else str(user.id))
    else:
        display_name = "unknown"

    # --- Инициализация переменных по умолчанию ---
    shop = "не найден"
    receiver = "не найден"
    number_receiver = "не найден"
    number_input = "не найден"

    # --- Функция для отправки альбома (должна быть определена до finally) ---
    async def _send_album_after_delay(m_id, ctx):
        try:
            await asyncio.sleep(config.ALBUM_WAIT)
            data = albums.pop(m_id, None)
            if not data:
                return
            items = data["items"]
            print(f"[DEBUG] Всего элементов в альбоме: {len(items)}", file=sys.stderr)
            for idx, it in enumerate(items, 1):
                print(f"[DEBUG] {idx}: shop={it.get('shop')}, number={it.get('number')}, link={it.get('link')}", file=sys.stderr)

            found_shop = next((x['shop'] for x in items if x.get('shop') and x['shop'] != 'не найден' and x['shop'] != '' and x['shop'] != 'ошибка'), None)
            if found_shop:
                for x in items:
                    if not x.get('shop') or x['shop'] == 'не найден' or x['shop'] == 'ошибка':
                        x['shop'] = found_shop

            unique_shops = set(x['shop'] for x in items if x.get('shop') and x['shop'] not in ['не найден', '', 'ошибка'])
            msg = "📚 Альбом обработан\n\n"
            if len(unique_shops) == 1 and found_shop:
                msg += f"🏪 Магазин: {found_shop}\n\n"
                for i, x in enumerate(items, 1):
                    msg += (
                        f"===== {i} =====\n"
                            f"☎ Номер получателя: {x.get('number_receiver', 'не найден')}\n"
                            f"☎ Введённый номер: {x.get('number_input', 'не найден')}\n"
                        f"👤 Получатель: {x['receiver']}\n"
                        f"🌍 {x['country']}\n"
                        f"👤 Пользователь: {x['user']}\n"
                        f"📂 {x['folder']}\n"
                        f"🔗 {x['link']}\n\n"
                    )
            else:
                for i, x in enumerate(items, 1):
                    msg += (
                        f"===== {i} =====\n"
                            f"☎ Номер получателя: {x.get('number_receiver', 'не найден')}\n"
                            f"☎ Введённый номер: {x.get('number_input', 'не найден')}\n"
                        f"🏪 Магазин: {x['shop']}\n"
                        f"👤 Получатель: {x['receiver']}\n"
                        f"🌍 {x['country']}\n"
                        f"👤 Пользователь: {x['user']}\n"
                        f"📂 {x['folder']}\n"
                        f"🔗 {x['link']}\n\n"
                    )
            try:
                if data.get("progress_msg_id"):
                    await ctx.bot.delete_message(chat_id=data["chat"], message_id=data["progress_msg_id"])
            except Exception:
                pass
            await ctx.bot.send_message(chat_id=data["chat"], text=msg)
        except Exception:
            logger.exception("Ошибка при отправке альбома %s", m_id)

    text = ""
    blocks = []
    try:
        text = extract_text(path)
        try:
            blocks = parse_text_blocks(path)
            left_blocks = [t for t, cx, cy in blocks if cx < 0.55]
            right_blocks = [t for t, cx, cy in blocks if cx >= 0.55]
            top_blocks = [ (t, cx, cy) for t, cx, cy in blocks if cy < 0.30 ]

            if top_blocks:
                top_blocks_sorted = sorted(top_blocks, key=lambda x: len(x[0]), reverse=True)
                candidate = None
                for t, cx, cy in top_blocks_sorted:
                    if re.search(r"[A-Za-zА-Яа-яЁё]", t) and len(t.strip()) > 10:
                        candidate = t
                        break
                if not candidate:
                    candidate = top_blocks_sorted[0][0]
                if re.search(r"[A-Za-zА-Яа-яЁё]", candidate):
                    shop = re.sub(r"[\W_]*\d+[\d\W_]*$", "", candidate).strip()
                    shop = normalize_shop_name(shop)

            if shop == "не найден":
                for lb in left_blocks:
                    for k in ["Store", "Fashion", "Shop", "Mart", "Center", "Bazaar", "Market", "Outlet"]:
                        if k.lower() in lb.lower():
                            shop = re.sub(r"[\W_]*\d+[\d\W_]*$", "", lb).strip()
                            shop = normalize_shop_name(shop)
                            break
                    else:
                        continue
                    break

            if right_blocks:
                for rb in right_blocks:
                    if re.search(r"account|your\s+account|your|number|acct|your\s+nagad|your\s+bkash", rb, re.I):
                        continue
                    if re.search(r"[A-Za-zА-Яа-яЁё]", rb) and not re.search(r"payment", rb, re.I):
                        text_alpha = re.sub(r"[^A-Za-zА-Яа-яЁё\s]", "", rb).strip()
                        if len(text_alpha) >= 3:
                            receiver = rb.strip()
                            break
        except Exception:
            logger.debug("Positional OCR не сработал", exc_info=True)


        # --- Страна только из выбранной ---
        selected_country = albums[chat_id]['selected_country']
        country = selected_country
        shop_parent_name = None


        # Ещё более надёжное извлечение номера телефона из OCR-блоков и текста
        number = None
        number_input = None
        # --- Приоритет: номер после подписи ---
        phone_labels = [
            r"номер телефона", r"phone number", r"mobile number", r"رقم الهاتف المحول", r"رقم الهاتف"
        ]
        found_label = False
        # Для Египта: ищем только по подписи, fallback — только если вообще ничего не найдено
        if selected_country and 'egypt' in selected_country:
            # Египет: принимаем только номера 11 цифр, начинающиеся на 010/011/012/015 и оканчивающиеся на 34
            def _clean_egypt_digits(raw: str) -> str:
                fix_map = {'O': '0', 'o': '0', 'I': '1', 'i': '1', 'l': '1'}
                for k, v in fix_map.items():
                    raw = raw.replace(k, v)
                return re.sub(r'\D', '', raw)

            def _is_valid_egypt(num: str) -> bool:
                return bool(re.fullmatch(r'(010|011|012|015)\d{6}34', num))

            def _extract_egypt_number(parts):
                for part in parts:
                    cleaned = _clean_egypt_digits(part)
                    if _is_valid_egypt(cleaned):
                        return cleaned
                return None

            phone_labels_egypt = phone_labels + [r"فودافون", r"رقم فودافون", r"فودافون كاش", r"vodafone"]
            found_egypt_number = None

            for idx, (t, cx, cy) in enumerate(blocks):
                for label in phone_labels_egypt:
                    if re.search(label, t, re.I):
                        after = re.split(label, t, flags=re.I)[-1]
                        candidate = _extract_egypt_number([after])
                        if candidate:
                            found_egypt_number = candidate
                            break
                        if idx + 1 < len(blocks):
                            next_t = blocks[idx + 1][0]
                            candidate = _extract_egypt_number([next_t])
                            if candidate:
                                found_egypt_number = candidate
                                break
                if found_egypt_number:
                    break

            if not found_egypt_number:
                lines = [l.strip() for l in text.split("\n") if l.strip()]
                for idx, l in enumerate(lines):
                    for label in phone_labels_egypt:
                        if re.search(label, l, re.I):
                            after = re.split(label, l, flags=re.I)[-1]
                            candidate = _extract_egypt_number([after])
                            if candidate:
                                found_egypt_number = candidate
                                break
                            if idx + 1 < len(lines):
                                next_l = lines[idx + 1]
                                candidate = _extract_egypt_number([next_l])
                                if candidate:
                                    found_egypt_number = candidate
                                    break
                    if found_egypt_number:
                        break

            if not found_egypt_number:
                block_candidates = [t for t, cx, cy in blocks]
                line_candidates = [l.strip() for l in text.split("\n") if l.strip()]
                found_egypt_number = _extract_egypt_number(block_candidates + line_candidates)

            number_receiver = found_egypt_number if found_egypt_number else None
            number = None
            number_input = found_egypt_number if found_egypt_number else None
        else:
            # Старое поведение для других стран
            found_label = False
            for idx, (t, cx, cy) in enumerate(blocks):
                for label in phone_labels:
                    if re.search(label, t, re.I):
                        after = re.split(label, t, flags=re.I)[-1]
                        num = ocr_phone_cleanup(after)
                        if num:
                            number = num
                            number_input = num
                            found_label = True
                            break
                        if idx + 1 < len(blocks):
                            next_t = blocks[idx + 1][0]
                            num2 = ocr_phone_cleanup(next_t)
                            if num2:
                                number = num2
                                number_input = num2
                                found_label = True
                                break
                if found_label:
                    break
            if not number:
                lines = [l.strip() for l in text.split("\n") if l.strip()]
                for idx, l in enumerate(lines):
                    for label in phone_labels:
                        if re.search(label, l, re.I):
                            after = re.split(label, l, flags=re.I)[-1]
                            num = ocr_phone_cleanup(after)
                            if num:
                                number = num
                                number_input = num
                                break
                            if idx + 1 < len(lines):
                                next_l = lines[idx + 1]
                                num2 = ocr_phone_cleanup(next_l)
                                if num2:
                                    number = num2
                                    number_input = num2
                                    break
                    if number:
                        break
        # 3. Если всё равно ничего — ищем ближайший к подписи номер в блоках (особенно для арабских скриншотов)
        if not number:
            # Сначала ищем все номера в блоках
            all_nums = []
            for t, cx, cy in blocks:
                num = ocr_phone_cleanup(t)
                if num:
                    all_nums.append((num, cy, t))
            # Если есть подпись, ищем ближайший номер выше или ниже по вертикали
            label_cy = None
            for t, cx, cy in blocks:
                for label in phone_labels:
                    if re.search(label, t, re.I):
                        label_cy = cy
                        break
                if label_cy is not None:
                    break
            if label_cy is not None and all_nums:
                # Сортируем по расстоянию по вертикали
                all_nums_sorted = sorted(all_nums, key=lambda x: abs(x[1] - label_cy))
                number = all_nums_sorted[0][0]
                number_input = all_nums_sorted[0][0]
            elif all_nums:
                # Если подписи нет, берём первый номер сверху (наименьший cy)
                all_nums_sorted = sorted(all_nums, key=lambda x: x[1])
                number = all_nums_sorted[0][0]
                number_input = all_nums_sorted[0][0]
        # 3b. Для Бангладеш: если номер не найден — ищем номер в строках с названием магазина (Store, Shop и т.д.)
        if selected_country and 'bangladesh' in selected_country:
            store_keywords = ["store", "shop", "mart", "bazaar", "market", "outlet", "limited", "ltd"]
            for t, cx, cy in blocks:
                if any(kw in t.lower() for kw in store_keywords):
                    num = ocr_phone_cleanup(t)
                    if num:
                        # Для Бангладеш: номер из строки магазина — только в number_receiver
                        number_receiver = num
                        shop = t.strip()
                        # number_input не трогаем, чтобы не было дублирования
                        break
        # 4. Если всё равно ничего — fallback к extract_wallet (старый способ)
        if not number or not number_input:
            res = extract_wallet(text)
            if isinstance(res, tuple):
                if not number:
                    number = res[0]
                if not number_input:
                    number_input = res[1]
            else:
                if not number:
                    number = res
                if not number_input:
                    number_input = res
        if not shop or shop == "не найден":
            shop = extract_shop(text)
        if not receiver or receiver == "не найден":
            receiver = extract_receiver(text)

        try:
            existing = albums.get(media_id, {}).get("items", [])
            if shop and shop != "не найден":
                for it in existing:
                    if it.get("shop") and it.get("shop") == shop:
                        shop = ""
                        break
            if number and number != "не найден":
                for it in existing:
                    if it.get("number") and it.get("number") == number:
                        number = ""
                        break
        except Exception:
            logger.debug("Ошибка при проверке дублирования в альбоме", exc_info=True)

        today = datetime.now().strftime("%Y-%m-%d")

        root = get_or_create_folder(ROOT_NAME, DRIVE_ID)
        country_folder = get_or_create_folder(country, root)
        user_folder = get_or_create_folder(display_name, country_folder)

        # BAN/WORK логика: для Bangladesh — BAN/WORK, для Egypt всегда WORK
        if selected_country == 'ban_bangladesh':
            shop_parent = get_or_create_folder('BAN', user_folder)
            shop_parent_name = 'BAN'
        elif selected_country == 'bangladesh':
            shop_parent = get_or_create_folder('WORK', user_folder)
            shop_parent_name = 'WORK'
        elif selected_country == 'egypt':
            shop_parent = get_or_create_folder('WORK', user_folder)
            shop_parent_name = 'WORK'
        else:
            shop_parent = user_folder
            shop_parent_name = None

        day_folder = get_or_create_folder(today, shop_parent)

        link = upload_file(path, day_folder)

        # Безопасная инициализация albums[media_id], если не существует
        if media_id not in albums:
            albums[media_id] = {"items": [], "task": None, "chat": chat_id, "progress_msg_id": None}
        else:
            # Если ключ chat отсутствует (например, после старых ошибок), добавим его
            if "chat" not in albums[media_id]:
                albums[media_id]["chat"] = chat_id
            if "progress_msg_id" not in albums[media_id]:
                albums[media_id]["progress_msg_id"] = None
        albums[media_id]["items"].append({
              "number_receiver": number_receiver,
              "number_input": number_input,
            "shop": shop,
            "receiver": receiver,
            "country": country,
            "user": display_name,
            "folder": f"{country}/{display_name}/{shop_parent_name or 'BAN'}/{today}",
            "link": link
        })
        try:
            total = getattr(update.message, 'media_group_id', None)
            current = len(albums[media_id]["items"])
            max_photos = 4
            if albums[media_id]["progress_msg_id"] is not None and "progress_total" in albums[media_id]:
                max_photos = albums[media_id]["progress_total"]
            else:
                albums[media_id]["progress_total"] = max_photos
            percent = int(current / max_photos * 100)
            bar_len = 10
            filled = int(bar_len * current / max_photos)
            remaining = max(0, max_photos - current)

            # спиннер для эффекта движения
            spinner_chars = ['⠋','⠙','⠚','⠞','⠖','⠦','⠴','⠲','⠳','⠓']
            spinner = spinner_chars[current % len(spinner_chars)]

            # цветной бар: используем градиент цвета в виде эмодзи
            if percent < 25:
                fill_emoji = '🟥'
            elif percent < 50:
                fill_emoji = '🟧'
            elif percent < 75:
                fill_emoji = '🟨'
            else:
                fill_emoji = '🟩'

            empty_emoji = '▫️'

            # строим бар и сдвигаем для лёгкой анимации
            bar_raw = fill_emoji * filled + empty_emoji * (bar_len - filled)
            offset = current % bar_len
            bar = bar_raw[offset:] + bar_raw[:offset] if bar_len > 0 else bar_raw

            progress_text = (
                f"{spinner} Загрузка альбома: {bar} {current}/{max_photos} ({percent}%)\n"
                f"Осталось: {remaining} шт."
            )
            if albums[media_id]["progress_msg_id"] is None:
                msg = await update.message.reply_text(progress_text)
                albums[media_id]["progress_msg_id"] = msg.message_id
            else:
                try:
                    await context.bot.edit_message_text(
                        chat_id=chat_id,
                        message_id=albums[media_id]["progress_msg_id"],
                        text=progress_text
                    )
                except Exception:
                    pass
        except Exception:
            logger.debug("Не удалось отправить/обновить прогресс загрузки", exc_info=True)
    except Exception:
        tb = traceback.format_exc()
        print(f"\n---\n{datetime.now()}\nОшибка при обработке изображения (media_id={media_id}):\n{tb}\n", file=sys.stderr)
        logger.exception("Ошибка при обработке изображения: %s", tb)
        try:
            albums[media_id]["items"].append({
                "number": "ошибка",
                "shop": "ошибка",
                "receiver": "ошибка",
                "country": "ошибка",
                "user": display_name,
                "folder": "ошибка",
                "link": "ошибка"
            })
        except Exception:
            print("[DEBUG] Не удалось добавить ошибочный элемент в альбом", file=sys.stderr)
        try:
            await update.message.reply_text("Произошла ошибка при обработке изображения. Попробуйте ещё раз или пришлите лог.")
        except Exception:
            logger.exception("Не удалось отправить сообщение об ошибке пользователю")

        try:
            admin_id = getattr(config, "ADMIN_CHAT_ID", None)
            if admin_id:
                short_tb = tb[-1500:] if len(tb) > 1500 else tb
                info = f"Ошибка при обработке изображения в чате {getattr(update, 'effective_chat', None)} (media_id={media_id}):\n{short_tb}"
                await context.bot.send_message(chat_id=admin_id, text=info)
        except Exception:
            logger.exception("Не удалось отправить сообщение об ошибке администратору")
    finally:
        try:
            if os.path.exists(path):
                os.remove(path)

        except Exception:
            logger.exception("Не удалось удалить временный файл %s", path)

        # Безопасная инициализация albums[media_id], если не существует
        if media_id not in albums:
            albums[media_id] = {"items": [], "task": None}
        albums[media_id]["task"] = asyncio.create_task(_send_album_after_delay(media_id, context))



def main():
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("country", country_menu))
    app.add_handler(CommandHandler("reset", country_menu))
    app.add_handler(CallbackQueryHandler(country_button, pattern=r'^country_'))
    app.add_handler(MessageHandler(filters.PHOTO, handle))

    # Установим список команд для автоподсказки Telegram
    async def set_commands(app):
        await app.bot.set_my_commands([
            ("start", "Запустить бота"),
            ("country", "Выбрать страну для загрузки"),
            ("reset", "Сбросить выбор страны")
        ])
    app.post_init = set_commands

    print("=== BOT STARTED ===")
    app.run_polling()


if __name__ == "__main__":
    main()
