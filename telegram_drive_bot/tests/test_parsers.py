import pytest

from drive import extract_wallet, extract_shop, detect_country, extract_receiver


def test_extract_wallet_found():
    text = "Payment to 1234567890 at Store"
    assert extract_wallet(text) == "1234567890"


def test_extract_wallet_not_found():
    text = "No numbers here"
    assert extract_wallet(text) == "не найден"


def test_extract_shop_store():
    text = "Line1\nAwesome Store Downtown\nEnd"
    assert "Store" in extract_shop(text)


def test_extract_shop_not_found():
    text = "Random\nText"
    assert extract_shop(text) == "не найден"


def test_detect_country_bangladesh():
    text = "Some text৳ and others"
    assert detect_country(text) == "bangladesh"


def test_detect_country_egypt():
    text = "Arabic ضص symbols"
    assert detect_country(text) == "egypt"


def test_detect_country_unknown():
    text = "latin text only"
    assert detect_country(text) == "unknown"


def test_extract_shop_near_number():
    text = "Niranjan Store\nInv No: 3c014c4b-e168-4...\n01839585854"
    assert "Niranjan" in extract_shop(text)


def test_extract_shop_with_icon_and_number():
    text = "🛒 Nironjon Store 01839585854"
    shop = extract_shop(text)
    assert "Nironjon" in shop or "Niranjan" in shop


def test_extract_receiver_name():
    text = "\nNusrat Fashion\nNusrat Fashion\n"
    assert extract_receiver(text) == "Nusrat Fashion"


def test_extract_receiver_ignored_payment_only():
    text = "Payment only\n01839585854"
    assert extract_receiver(text) == "не найден"
