import os
import re
from typing import List
from PIL import Image, ImageEnhance, ImageFilter
import pytesseract

def arabic_to_latin_digits(text: str) -> str:
    """
    Преобразует арабские цифры в латинские (0-9)
    """
    arabic_digits = '٠١٢٣٤٥٦٧٨٩'
    latin_digits = '0123456789'
    trans = str.maketrans(arabic_digits, latin_digits)
    return text.translate(trans)

def fix_ocr_common_errors(text: str) -> str:
    """
    Исправляет частые OCR-ошибки для цифр
    """
    corrections = {
        'O': '0', 'o': '0',
        'I': '1', 'l': '1', '|': '1',
        'S': '5', 's': '5',
        'B': '8',
        'Z': '2',
        ' ': '', '-': '', '_': '', '.': '', ',': ''
    }
    for wrong, right in corrections.items():
        text = text.replace(wrong, right)
    return text

def preprocess_image(image_path: str) -> Image.Image:
    """
    Предобработка изображения: увеличение контраста, ч/б, увеличение резкости
    """
    img = Image.open(image_path)
    img = img.convert('L')  # grayscale
    img = ImageEnhance.Contrast(img).enhance(2.0)
    img = ImageEnhance.Sharpness(img).enhance(2.0)
    img = img.filter(ImageFilter.MedianFilter())
    return img

def extract_phone_numbers_from_image(image_path: str) -> List[str]:
    img = preprocess_image(image_path)
    text = pytesseract.image_to_string(img, lang='eng+ara')
    print(f"\n[DEBUG] OCR text for {os.path.basename(image_path)}:\n{text}\n")
    text = arabic_to_latin_digits(text)
    text = fix_ocr_common_errors(text)
    # Египетские мобильные номера: 11 цифр, начинаются на 01
    return re.findall(r"01\d{9}", text)

def process_images_in_folder(folder: str) -> None:
    for filename in os.listdir(folder):
        if filename.lower().endswith(('.png', '.jpg', '.jpeg')):
            path = os.path.join(folder, filename)
            numbers = extract_phone_numbers_from_image(path)
            print(f"{filename}: {numbers if numbers else 'Номера не найдены'}")

if __name__ == "__main__":
    process_images_in_folder('tmp')
