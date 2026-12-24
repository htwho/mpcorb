"""MPC packed numbers, packed provisional designations and packed dates.

Reference: https://www.minorplanetcenter.net/iau/info/PackedDes.html
"""
from __future__ import annotations

import re

BASE62 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
CENTURY = {"I": 1800, "J": 1900, "K": 2000}
# Half-month letters skip I; the second letter of a provisional designation also skips I.
HALF_MONTH = "ABCDEFGHJKLMNOPQRSTUVWXY"
SECOND_LETTER = "ABCDEFGHJKLMNOPQRSTUVWXYZ"
SURVEYS = {"PLS": "P-L", "T1S": "T-1", "T2S": "T-2", "T3S": "T-3"}

PROVISIONAL_RE = re.compile(r"^(\d{4}) ([A-Z])([A-Z])(\d*)$")
SURVEY_RE = re.compile(r"^(\d{4}) (P-L|T-1|T-2|T-3)$")
# Old-style designations such as 'A900 MA' (1900 MA), used for a few numbered objects.
OLD_STYLE_RE = re.compile(r"^[AB]\d{3} [A-Z]{2}$")


def _base62(text: str) -> int | None:
    value = 0
    for char in text:
        index = BASE62.find(char)
        if index < 0:
            return None
        value = value * 62 + index
    return value


def unpack_number(packed: str) -> int | None:
    """'00433' -> 433, 'A0000' -> 100000, '~0000' -> 620000; None if not a packed number."""
    text = packed.strip()
    if len(text) != 5:
        return None
    if text.isdigit():
        return int(text)
    if text[0] == "~":
        value = _base62(text[1:])
        return None if value is None else 620_000 + value
    head = BASE62.find(text[0])
    if head < 10 or not text[1:].isdigit():
        return None
    return head * 10_000 + int(text[1:])


def pack_number(number: int) -> str:
    if number < 0:
        raise ValueError("number must be non-negative")
    if number < 100_000:
        return f"{number:05d}"
    if number < 620_000:
        return BASE62[number // 10_000] + f"{number % 10_000:04d}"
    value = number - 620_000
    if value >= 62 ** 4:
        raise ValueError("number too large to pack")
    chars = []
    for _ in range(4):
        chars.append(BASE62[value % 62])
        value //= 62
    return "~" + "".join(reversed(chars))


def unpack_provisional(packed: str) -> str | None:
    """'K13R94Y' -> '2013 RY94', '_EW0000' -> '2014 WA620', 'PLS4847' -> '4847 P-L'."""
    text = packed.strip()
    if len(text) != 7:
        return None
    if text[:3] in SURVEYS and text[3:].isdigit():
        return f"{int(text[3:])} {SURVEYS[text[:3]]}"
    if text[0] == "_":
        year_index, value = BASE62.find(text[1]), _base62(text[3:])
        if year_index < 0 or value is None or text[2] not in HALF_MONTH:
            return None
        cycle, letter = 620 + value // 25, SECOND_LETTER[value % 25]
        return f"{2000 + year_index} {text[2]}{letter}{cycle}"
    if text[0] not in CENTURY or not text[1:3].isdigit() or text[3] not in HALF_MONTH:
        return None
    tens = BASE62.find(text[4])
    if tens < 0 or not text[5].isdigit() or text[6] not in SECOND_LETTER:
        return None
    cycle = tens * 10 + int(text[5])
    year = CENTURY[text[0]] + int(text[1:3])
    return f"{year} {text[3]}{text[6]}{cycle if cycle else ''}"


def pack_provisional(readable: str) -> str | None:
    """Inverse of unpack_provisional for '2013 RY94', '2014 WA620' and '4847 P-L'."""
    text = " ".join(readable.split())
    survey = SURVEY_RE.match(text)
    if survey:
        code = {v: k for k, v in SURVEYS.items()}[survey[2]]
        return f"{code}{int(survey[1]):04d}"
    match = PROVISIONAL_RE.match(text)
    if not match:
        return None
    year, half, letter = int(match[1]), match[2], match[3]
    cycle = int(match[4]) if match[4] else 0
    if half not in HALF_MONTH or letter not in SECOND_LETTER:
        return None
    if cycle >= 620:
        value = (cycle - 620) * 25 + SECOND_LETTER.index(letter)
        if year < 2000 or year - 2000 >= 62 or value >= 62 ** 4:
            return None
        chars = []
        for _ in range(4):
            chars.append(BASE62[value % 62])
            value //= 62
        return f"_{BASE62[year - 2000]}{half}{''.join(reversed(chars))}"
    century = {v: k for k, v in CENTURY.items()}.get(year // 100 * 100)
    if century is None:
        return None
    return f"{century}{year % 100:02d}{half}{BASE62[cycle // 10]}{cycle % 10}{letter}"


def is_provisional(text: str) -> bool:
    text = " ".join(text.split())
    return bool(PROVISIONAL_RE.match(text) or SURVEY_RE.match(text) or OLD_STYLE_RE.match(text))


def designation_key(text: str) -> str:
    """Search key for a readable designation: no spaces, upper case ('2013 ry194' -> '2013RY194')."""
    return "".join(text.split()).upper()


def unpack_date(packed: str) -> str | None:
    """MPC packed date 'K2669' -> '2026-06-09'."""
    text = packed.strip()
    if len(text) != 5 or text[0] not in CENTURY or not text[1:3].isdigit():
        return None
    month, day = BASE62.find(text[3]), BASE62.find(text[4])
    if not (1 <= month <= 12 and 1 <= day <= 31):
        return None
    return f"{CENTURY[text[0]] + int(text[1:3]):04d}-{month:02d}-{day:02d}"
