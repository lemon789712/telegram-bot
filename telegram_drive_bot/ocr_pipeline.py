import logging
import os
import re
from typing import List, Tuple

import cv2
import numpy as np
from PIL import Image, ImageEnhance, ImageOps

import config


logger = logging.getLogger(__name__)

_ocr_engine = None


def get_ocr_engine():
    global _ocr_engine
    if _ocr_engine is None:
        from paddleocr import PaddleOCR

        _ocr_engine = PaddleOCR(
            use_angle_cls=True,
            lang=config.PADDLE_OCR_LANG,
        )
    return _ocr_engine


def preprocess_image(path: str) -> Image.Image:
    image = Image.open(path)
    image = ImageOps.exif_transpose(image)
    image = image.convert("L")
    width, height = image.size
    if min(width, height) < config.OCR_MIN_DIM:
        image = image.resize((width * 2, height * 2), Image.LANCZOS)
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
    digit_map = str.maketrans(
        "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹",
        "01234567890123456789",
    )
    text = text.translate(digit_map)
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


def run_ocr(path: str) -> str:
    image = preprocess_image(path)
    ocr = get_ocr_engine()
    result = ocr.ocr(np.array(image))
    lines = []
    if result and isinstance(result, list):
        blocks = result[0] if result and isinstance(result[0], list) else []
        for block in blocks:
            if len(block) > 1 and block[1]:
                lines.append(block[1][0])
    return "\n".join(lines).strip()


def run_ocr_with_blocks(path: str) -> List[Tuple[str, float, float]]:
    image = preprocess_image(path)
    ocr = get_ocr_engine()
    result = ocr.ocr(np.array(image))
    blocks = []
    if not result or not isinstance(result, list):
        return blocks
    width, height = image.size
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
