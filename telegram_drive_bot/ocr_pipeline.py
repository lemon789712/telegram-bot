import logging
import os
import re
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageEnhance, ImageOps

import config


logger = logging.getLogger(__name__)

_ocr_engines: Dict[str, "PaddleOCR"] = {}
_ocr_mode = None


def set_ocr_mode(mode: Optional[str]) -> None:
    """Сохраняем режим OCR (egypt/bangladesh) без изменения внешнего API."""
    global _ocr_mode
    _ocr_mode = mode


def _normalize_digits(text: str) -> str:
    if not text:
        return ""
    digit_map = str.maketrans(
        "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷৮۹০১২৩৪৫৬৭৮৯",
        "012345678901234567890123456789",
    )
    return text.translate(digit_map)


def _clean_numeric(text: str) -> str:
    text = _normalize_digits(text)
    return re.sub(r"[ \t\-]", "", text)


def _normalize_lang(lang: Optional[str]) -> str:
    return config.normalize_paddle_lang(lang or config.PADDLE_OCR_LANG)


def _lang_from_mode(mode: Optional[str]) -> str:
    if not mode:
        return _normalize_lang(config.PADDLE_OCR_LANG)
    mode = mode.lower()
    if "egypt" in mode or mode == "eg":
        return "ar"
    if "bangladesh" in mode or mode == "bd":
        return "bn"
    return _normalize_lang(config.PADDLE_OCR_LANG)


def get_ocr_engine(lang: Optional[str] = None):
    """Возвращает кешированный PaddleOCR без неподдерживаемых аргументов."""
    lang = _normalize_lang(lang)
    if lang not in _ocr_engines:
        from paddleocr import PaddleOCR

        _ocr_engines[lang] = PaddleOCR(
            use_angle_cls=True,
            lang=lang,
        )
    return _ocr_engines[lang]


def _crop_percent(image: Image.Image, top: float, bottom: float, left: float, right: float) -> Image.Image:
    width, height = image.size
    x1 = int(width * left)
    x2 = int(width * (1 - right))
    y1 = int(height * top)
    y2 = int(height * (1 - bottom))
    x1 = max(0, min(x1, width - 1))
    y1 = max(0, min(y1, height - 1))
    x2 = max(x1 + 1, min(x2, width))
    y2 = max(y1 + 1, min(y2, height))
    return image.crop((x1, y1, x2, y2))


def preprocess_image(path: str) -> Image.Image:
    image = Image.open(path)
    image = ImageOps.exif_transpose(image)
    image = _crop_percent(
        image,
        config.OCR_CROP_TOP_PCT,
        config.OCR_CROP_BOTTOM_PCT,
        config.OCR_CROP_LEFT_PCT,
        config.OCR_CROP_RIGHT_PCT,
    )
    width, height = image.size
    image = image.resize((width * 2, height * 2), Image.LANCZOS)
    image = image.convert("L")
    image = ImageOps.autocontrast(image, cutoff=2)
    image = ImageEnhance.Contrast(image).enhance(1.3)

    try:
        gray = np.array(image)
        binarized = cv2.adaptiveThreshold(
            gray,
            255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY,
            31,
            10,
        )
        image = Image.fromarray(binarized)
    except Exception:
        logger.debug("Не удалось применить биноризацию, оставляем авто-контраст", exc_info=True)

    # Гарантируем RGB (3 канала) перед OCR
    return image.convert("RGB")


def normalize_ocr_text(text: str) -> str:
    if not text:
        return ""
    text = _normalize_digits(text)
    text = re.sub(r"[\u200e\u200f\u202a-\u202e\u2066-\u2069]", "", text)
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def mask_sensitive(text: str) -> str:
    if not text:
        return ""

    def _mask(match: re.Match) -> str:
        value = match.group(0)
        if len(value) <= 4:
            return value
        return f"{'*' * (len(value) - 4)}{value[-4:]}"

    return re.sub(r"\d{5,}", _mask, text)


def _ocr_with_paddle(image: Image.Image, lang: Optional[str] = None) -> str:
    lang = _normalize_lang(lang)
    ocr = get_ocr_engine(lang)
    try:
        result = ocr.ocr(np.array(image))
    except Exception:
        logger.exception("Ошибка PaddleOCR (lang=%s)", lang)
        return ""
    lines = []
    if result and isinstance(result, list):
        blocks = result[0] if result and isinstance(result[0], list) else []
        for block in blocks:
            if len(block) > 1 and block[1]:
                lines.append(block[1][0])
    return "\n".join(lines).strip()


def extract_egypt_phone(path: str) -> Optional[str]:
    image = preprocess_image(path)
    width, height = image.size
    roi = image.crop(
        (int(width * 0.10), 0, int(width * 0.95), int(height * 0.40))
    )  # ROI для номера
    text = _ocr_with_paddle(roi, lang="ar")
    normalized = _clean_numeric(text or "")
    match = re.search(r"\b01\d{9}\b", normalized)
    if match:
        return match.group(0)
    match = re.search(r"\b01[\d]{9,13}\b", normalized)
    if match:
        digits = re.sub(r"\D", "", match.group(0))
        return digits[:11] if len(digits) >= 11 else None
    full_text = _ocr_with_paddle(image, lang="ar")
    normalized = _clean_numeric(full_text or "")
    match = re.search(r"\b01\d{9}\b", normalized)
    return match.group(0) if match else None


def _detect_egypt_status(text: str) -> str:
    if not text:
        return "успех"
    text = normalize_ocr_text(text)
    if any(k in text for k in ["خطأ", "تحذير", "غير مسجل", "غير مسجلة", "لا يوجد محفظة", "يرجى المحاولة لاحقًا"]):
        if "تحذير" in text:
            return "предупреждение"
        return "ошибка"
    return "успех"


def extract_bd_phone(text: str) -> Optional[str]:
    normalized = _clean_numeric(text)
    match = re.search(r"\b01\d{9}\b", normalized)
    return match.group(0) if match else None


def _extract_bd_amount(text: str) -> Optional[str]:
    text = _normalize_digits(text)
    match = re.search(r"৳\s*([0-9][0-9,\.]*)", text)
    if match:
        return match.group(1).replace(",", "")
    match = re.search(r"(Amount|পরিমাণ)\s*[:\-]?\s*([0-9][0-9,\.]*)", text, re.I)
    if match:
        return match.group(2).replace(",", "")
    return None


def _extract_bd_balance(text: str) -> Optional[str]:
    text = _normalize_digits(text)
    match = re.search(r"(Available Balance|ব্যবহারযোগ্য ব্যালেন্স)\s*[:\-]?\s*([0-9][0-9,\.]*)", text, re.I)
    if match:
        return match.group(2).replace(",", "")
    return None


def _extract_txn_id(text: str) -> Optional[str]:
    match = re.search(r"(TxnId|Txn|Transaction)\s*[:#\-]?\s*([A-Za-z0-9\-]+)", text, re.I)
    return match.group(2) if match else None


def _detect_bd_status(text: str) -> str:
    if not text:
        return "успех"
    lowered = text.lower()
    if any(k in lowered for k in ["failed", "error", "সম্ভব নয়", "চেষ্টা করুন"]):
        return "ошибка"
    return "успех"


def run_ocr(path: str) -> str:
    image = preprocess_image(path)
    mode = (_ocr_mode or "").lower()
    lang = _lang_from_mode(mode)
    text = _ocr_with_paddle(image, lang=lang)
    return normalize_ocr_text(text)


def run_ocr_with_blocks(path: str) -> List[Tuple[str, float, float]]:
    image = preprocess_image(path)
    lang = _lang_from_mode(_ocr_mode)
    ocr = get_ocr_engine(lang)
    try:
        result = ocr.ocr(np.array(image))
    except Exception:
        logger.exception("Ошибка PaddleOCR blocks (lang=%s)", lang)
        return []
    blocks: List[Tuple[str, float, float]] = []
    if not result or not isinstance(result, list):
        return blocks
    width, _height = image.size
    raw_blocks = result[0] if result and isinstance(result[0], list) else []
    for block in raw_blocks:
        if len(block) < 2:
            continue
        bbox, (text, confidence) = block
        if not bbox:
            continue
        xs = [p[0] for p in bbox]
        center_x = (min(xs) + max(xs)) / 2 if xs else 0
        norm_x = center_x / width if width else 0
        blocks.append((normalize_ocr_text(text), float(confidence or 0.0), norm_x))
    return blocks


def extract_candidate_phones(text: str) -> List[str]:
    if not text:
        return []
    candidates = re.findall(r"\+?\d{6,16}", text)
    return sorted(set(candidates))


def extract_candidate_ids(text: str) -> List[str]:
    if not text:
        return []
    tagged = re.findall(
        r"(?:txid|transaction|trx|ref|reference|invoice|inv|id|no)[\s:#-]*([A-Za-z0-9-]{4,})",
        text,
        flags=re.I,
    )
    numeric = re.findall(r"\b\d{6,}\b", text)
    return sorted(set(tagged + numeric))


def log_ocr_result(path: str, text: str) -> None:
    size = os.path.getsize(path) if os.path.exists(path) else 0
    snippet_len = config.OCR_SNIPPET_LENGTH
    snippet = text[:snippet_len]
    logger.info("OCR файл: %s (size=%s bytes)", path, size)
    logger.info("OCR длина текста: %s", len(text))
    if snippet:
        logger.info("OCR фрагмент: %s", mask_sensitive(snippet))
