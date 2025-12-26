import sys
from pathlib import Path

from drive import extract_text, extract_wallet, extract_shop, extract_receiver, detect_country, parse_text_blocks, get_ocr_reader


def run(path):
    p = Path(path)
    if not p.exists():
        print("File not found:", path)
        return 1

    print("Processing:", p)
    try:
        # сначала получаем и распечатаем позиционные блоки, если easyocr доступен
        try:
            blocks = parse_text_blocks(str(p))
            print("--- OCR BLOCKS (text @ approx center_x) ---")
            for t, cx in blocks:
                print(f"{cx:.2f}: {t}")
        except Exception as e:
            print("blocks parsing unavailable:", e)

        text = extract_text(str(p))
    except Exception as e:
        print("OCR error:", e)
        return 2

    print("--- RAW TEXT ---")
    print(text)
    print("--- PARSERS ---")
    print("Wallet/Number:", extract_wallet(text))
    print("Shop:", extract_shop(text))
    print("Receiver:", extract_receiver(text))
    print("Country:", detect_country(text))
    return 0


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python local_test.py path/to/image.jpg")
        sys.exit(1)
    sys.exit(run(sys.argv[1]))
