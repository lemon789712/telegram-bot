import logging
import os
import re
from typing import List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageEnhance, ImageOps

import config


logger = logging.getLogger(__name__)

_ocr_engine = None
_ocr_mode = None


def set_ocr_mode(mode: Optional[str]) -> None:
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


def get_ocr_engine():
    global _ocr_engine
    if _ocr_engine is None:
        from paddleocr import PaddleOCR

        _ocr_engine = PaddleOCR(
            use_angle_cls=True,
            lang=config.PADDLE_OCR_LANG,
        )
    return _ocr_engine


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


def _ocr_with_tesseract(image: Image.Image, lang: str) -> Optional[str]:
    try:
        import pytesseract
    except Exception:
        return None
    try:
        return pytesseract.image_to_string(image, lang=lang) or ""
    except Exception:
        logger.debug("Tesseract OCR failed", exc_info=True)
        return None


def _ocr_with_paddle(image: Image.Image, lang: Optional[str] = None) -> str:
    if lang and lang != config.PADDLE_OCR_LANG:
        try:
            from paddleocr import PaddleOCR

            ocr = PaddleOCR(use_angle_cls=True, lang=lang)
        except Exception:
            logger.debug("Не удалось инициализировать PaddleOCR для lang=%s", lang, exc_info=True)
            ocr = get_ocr_engine()
    else:
        ocr = get_ocr_engine()
    result = ocr.ocr(np.array(image))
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
    text = _ocr_with_tesseract(roi, "ara+eng")
    if text is None:
        text = _ocr_with_paddle(roi, lang="ar")
        if not text:
            text = _ocr_with_paddle(roi, lang="en")
    normalized = _clean_numeric(text or "")
    match = re.search(r"\b01\d{9}\b", normalized)
    if match:
        return match.group(0)
    match = re.search(r"\b01[\d]{9,13}\b", normalized)
    if match:
        digits = re.sub(r"\D", "", match.group(0))
        return digits[:11] if len(digits) >= 11 else None
    full_text = _ocr_with_tesseract(image, "ara+eng") or _ocr_with_paddle(image, lang="ar")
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
    text = ""
    if mode in ("egypt", "eg"):
        text = _ocr_with_tesseract(image, "ara+eng")
        if text is None:
            text = _ocr_with_paddle(image, lang="ar") or _ocr_with_paddle(image, lang="en")
        phone = extract_egypt_phone(path)
        status = _detect_egypt_status(text or "")
        summary_lines = [
            f"OCR_EGYPT_PHONE: {phone or 'не найден'}",
            f"OCR_EGYPT_STATUS: {status}",
        ]
        text = "\n".join([text.strip()] + summary_lines).strip()
    elif mode in ("bangladesh", "ban_bangladesh", "bd"):
        text = _ocr_with_tesseract(image, "ben+eng")
        if text is None:
            text = _ocr_with_paddle(image, lang="ben") or _ocr_with_paddle(image, lang="en")
        phone = extract_bd_phone(text or "")
        amount = _extract_bd_amount(text or "")
        balance = _extract_bd_balance(text or "")
        txn_id = _extract_txn_id(text or "")
        status = _detect_bd_status(text or "")
        summary_lines = [
            f"OCR_BD_PHONE: {phone or 'не найден'}",
            f"OCR_BD_AMOUNT: {amount or 'не найден'}",
            f"OCR_BD_BALANCE: {balance or 'не найден'}",
            f"OCR_BD_TXN: {txn_id or 'не найден'}",
            f"OCR_BD_STATUS: {status}",
        ]
        text = "\n".join([text.strip()] + summary_lines).strip()
    else:
        text = _ocr_with_tesseract(image, "eng") or _ocr_with_paddle(image)
    return normalize_ocr_text(text)


def run_ocr_with_blocks(path: str) -> List[Tuple[str, float, float]]:
    image = preprocess_image(path)
    ocr = get_ocr_engine()
    result = ocr.ocr(np.array(image))
    blocks = []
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
