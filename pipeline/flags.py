"""MPC 4-hexdigit orbit flags (MPOrbitFormat.html, columns 162-165)."""
from __future__ import annotations

ORBIT_TYPE_MASK = 0x3F
NEO = 0x0800
NEO_1KM = 0x1000
ONE_OPPOSITION_EARLIER = 0x2000
CRITICAL_LIST = 0x4000
PHA = 0x8000

ORBIT_TYPES = {
    0: "Other (mostly main belt)",
    1: "Atira",
    2: "Aten",
    3: "Apollo",
    4: "Amor",
    5: "Mars-crosser (q < 1.665 au)",
    6: "Hungaria",
    7: "Type 7 (MPC internal)",
    8: "Hilda",
    9: "Jupiter Trojan",
    10: "Distant object",
}

FLAG_BITS = {
    "neo": NEO,
    "neo_1km": NEO_1KM,
    "one_opposition_earlier": ONE_OPPOSITION_EARLIER,
    "critical_list": CRITICAL_LIST,
    "pha": PHA,
}


def parse_flags(text: str | None) -> int:
    """Hex flag string to int; blank or malformed flags count as 0."""
    try:
        return int(str(text).strip(), 16) if text and str(text).strip() else 0
    except ValueError:
        return 0


def orbit_type(flags: int) -> int:
    return flags & ORBIT_TYPE_MASK
