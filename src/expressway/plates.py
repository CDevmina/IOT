"""Reading Sri Lankan number plates out of raw OCR text.

A current Sri Lankan plate looks like ``WP CAB-1234``:

* a small two-letter province code (``WP`` = Western Province), stacked
  vertically on the left of the plate,
* two or three series letters,
* the Sinhala "ශ්‍රී" mark (or a dash) as a separator,
* four digits.

Older plates use one to three digits instead of letters (``65-4321``).

OCR on a small, angled plate is noisy: ``0`` comes back as ``O``, the "ශ්‍රී"
mark can be read as ``R``, ``W`` or ``F``, and the province code is sometimes
glued to the front of the series letters. This module turns that noise back
into a plate, or returns ``None`` when the text can't be a plate.

Nothing here imports OpenCV or the models, so it is cheap to test.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

PROVINCES = {
    "WP": "Western",
    "CP": "Central",
    "SP": "Southern",
    "NP": "Northern",
    "EP": "Eastern",
    "NW": "North Western",
    "NC": "North Central",
    "UP": "Uva",
    "SG": "Sabaragamuwa",
}

# Characters OCR commonly confuses, in each direction.
_TO_DIGIT = str.maketrans(
    {
        "O": "0",
        "Q": "0",
        "D": "0",
        "U": "0",
        "@": "0",
        "I": "1",
        "L": "1",
        "J": "1",
        "Z": "2",
        "S": "5",
        "B": "8",
        "G": "6",
        "T": "7",
        "A": "4",
    }
)
_TO_LETTER = str.maketrans({"0": "O", "1": "I", "2": "Z", "4": "A", "5": "S", "6": "G", "7": "T", "8": "B"})

# What OCR tends to make of the "ශ්‍රී" separator when it glues it to the letters.
_SEPARATOR_MISREADS = set("RWFY")


@dataclass(frozen=True)
class Plate:
    letters: str
    digits: str
    province: str | None = None

    @property
    def text(self) -> str:
        """The plate as it is usually written, without the province: ``CAB-1234``."""
        return f"{self.letters}-{self.digits}"

    @property
    def full(self) -> str:
        """The plate with its province code when we have one: ``WP CAB-1234``."""
        return f"{self.province} {self.text}" if self.province else self.text

    @property
    def province_name(self) -> str | None:
        return PROVINCES.get(self.province) if self.province else None


def clean(text: str) -> str:
    """Upper-case and keep only letters, digits and ``@`` (a common misread of 0)."""
    return re.sub(r"[^A-Z0-9@]", "", text.upper())


def parse_plate(text: str, province: str | None = None) -> Plate | None:
    """Turn raw OCR text into a :class:`Plate`, or ``None`` if it isn't one.

    ``province`` is a province code if the caller read one separately. A code
    glued to the front of ``text`` ("WPCAB1234") is found and split off.
    """
    s = clean(text)
    if len(s) < 5:
        return None

    digits = s[-4:].translate(_TO_DIGIT)
    if not digits.isdigit():
        return None
    head = s[:-4]

    # Vintage plates: one to three digits, then four digits (65-4321).
    if head.isdigit() and 1 <= len(head) <= 3:
        return Plate(head, digits, _valid_province(province))

    # A province code glued on the front: "WPCAB1234".
    for code in PROVINCES:
        if head.startswith(code) and len(head) - len(code) >= 2:
            province = province or code
            head = head[len(code) :]
            break

    head = head.translate(_TO_LETTER)
    if len(head) == 4:
        # Either a separator misread on the end ("CALW") or one stray
        # character on the front ("MKLF" -> "KLF" is wrong, "MKL" + "F" is not).
        head = head[:-1] if head[-1] in _SEPARATOR_MISREADS else head[1:]
    elif len(head) == 5:
        head = head[1:-1] if head[-1] in _SEPARATOR_MISREADS else head[2:]

    if not (2 <= len(head) <= 3 and head.isalpha()):
        return None
    return Plate(head, digits, _valid_province(province))


def _valid_province(code: str | None) -> str | None:
    return code if code in PROVINCES else None
