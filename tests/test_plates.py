import pytest

from expressway.plates import Plate, clean, parse_plate


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("CAI0004", "CAI-0004"),
        ("CAH-9805", "CAH-9805"),
        ("KL 6036", "KL-6036"),
        ("cag5364", "CAG-5364"),
        # common OCR slips in the digits
        ("KRS77I", "KR-5771"),
        ("CAIOOO4", "CAI-0004"),
        # ...and in the letters
        ("K15771", "KI-5771"),
        # vintage numeric plates
        ("654321", "65-4321"),
        ("3001234", "300-1234"),
        # the "ශ්‍රී" separator read as a letter on the end of the series
        ("CALW0004", "CAL-0004"),
    ],
)
def test_reads_plates(raw, expected):
    plate = parse_plate(raw)
    assert plate is not None
    assert plate.text == expected


def test_province_glued_to_the_front():
    plate = parse_plate("WPCAB1234")
    assert plate == Plate("CAB", "1234", "WP")
    assert plate.full == "WP CAB-1234"
    assert plate.province_name == "Western"


def test_province_passed_in():
    assert parse_plate("KL6036", province="NW").full == "NW KL-6036"


def test_unknown_province_is_dropped():
    assert parse_plate("KL6036", province="XX").province is None


@pytest.mark.parametrize("raw", ["", "AB", "HELLO", "1234", "A1234", "ABCDEFG1234", "CAB12X4"])
def test_rejects_non_plates(raw):
    assert parse_plate(raw) is None


def test_clean_strips_noise():
    assert clean(' wp "cab"-12?34 ') == "WPCAB1234"
