"""Column-wise parser for MPCORB.DAT (https://www.minorplanetcenter.net/iau/info/MPOrbitFormat.html)."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc

from pipeline import designations, flags

RECORD_WIDTH = 202
MIN_RECORD_WIDTH = 103  # through the semimajor axis

# name, 0-based start, end. Text is kept exactly as published so no precision is lost.
FIELDS: list[tuple[str, int, int]] = [
    ("packed", 0, 7), ("H", 8, 13), ("G", 14, 19), ("epoch", 20, 25), ("M", 26, 35),
    ("peri", 37, 46), ("node", 48, 57), ("incl", 59, 68), ("e", 70, 79), ("n", 80, 91),
    ("a", 92, 103), ("U", 105, 106), ("ref", 107, 116), ("nobs", 117, 122), ("nopp", 123, 126),
    ("arc", 127, 136), ("rms", 137, 141), ("perts", 142, 149), ("computer", 150, 160),
    ("flags", 161, 165), ("readable", 166, 194), ("last_obs", 194, 202),
]
TEXT_FIELDS = [name for name, _, _ in FIELDS]
NUMERIC_FIELDS = ["H", "G", "M", "peri", "node", "incl", "e", "n", "a", "nobs", "nopp", "rms"]

SECTION_NAMES = {0: "numbered", 1: "unnumbered", 2: "one-opposition"}
JUPITER_A = 5.2026  # au, for the Tisserand parameter

_NUMBERED_READABLE = re.compile(r"^\((\d+)\)\s*(.*)$")


@dataclass
class ParseReport:
    raw_rows: int = 0
    parsed_rows: int = 0
    failed_rows: int = 0
    errors: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Catalogue:
    frame: pd.DataFrame
    header: list[str]
    report: ParseReport


def read_records(path: Path) -> tuple[list[str], list[int], list[str], ParseReport]:
    """Split the file into header lines and fixed-width records, tracking the blank-line sections."""
    header: list[str] = []
    lines: list[str] = []
    sections: list[int] = []
    report = ParseReport()
    in_data, section, previous_blank = False, 0, False
    with path.open("r", encoding="ascii", errors="replace") as handle:
        for line_no, line in enumerate(handle, 1):
            text = line.rstrip("\r\n")
            if not in_data:
                if text.startswith("-----"):
                    in_data = True
                else:
                    header.append(text)
                continue
            if not text.strip():
                if lines and not previous_blank:
                    section += 1
                previous_blank = True
                continue
            previous_blank = False
            report.raw_rows += 1
            if len(text) < MIN_RECORD_WIDTH:
                report.failed_rows += 1
                if len(report.errors) < 100:
                    report.errors.append({"line": line_no, "reason": f"record too short ({len(text)} chars)"})
                continue
            lines.append(text.ljust(RECORD_WIDTH))
            sections.append(section)
    if not in_data:
        raise ValueError(f"{path} has no '-----' line ending the MPCORB header")
    return lines, sections, header, report


def _slice(records: pa.Array, start: int, end: int) -> pa.Array:
    return pc.utf8_trim_whitespace(pc.utf8_slice_codeunits(records, start, end))


def _numeric(values: pa.Array) -> np.ndarray:
    """Blank -> NaN; a malformed value becomes NaN instead of failing the whole column."""
    cleaned = pc.if_else(pc.equal(values, ""), pa.scalar(None, pa.string()), values)
    try:
        return pc.cast(cleaned, pa.float64()).to_numpy(zero_copy_only=False)
    except (pa.ArrowInvalid, pa.ArrowNotImplementedError):
        return pd.to_numeric(pd.Series(cleaned.to_pylist(), dtype=object),
                             errors="coerce").to_numpy(dtype=float)


def parse_mpcorb(path: Path) -> Catalogue:
    lines, sections, header, report = read_records(path)
    records = pa.array(lines, type=pa.string())
    del lines
    text = {name: _slice(records, start, end) for name, start, end in FIELDS}
    frame = pd.DataFrame({name: pd.Series(values, dtype=pd.ArrowDtype(pa.string()))
                          for name, values in text.items()})
    frame["section"] = np.asarray(sections, dtype=np.int8)
    for name in NUMERIC_FIELDS:
        frame[f"{name}_num"] = _numeric(text[name])
    add_derived(frame)
    report.parsed_rows = len(frame)
    return Catalogue(frame, header, report)


def _split_readable(readable: str) -> tuple[str | None, str | None]:
    """Readable designation -> (proper name, provisional designation)."""
    match = _NUMBERED_READABLE.match(readable)
    rest = match[2].strip() if match else readable.strip()
    if not rest:
        return None, None
    if designations.is_provisional(rest):
        return None, rest
    return (rest, None) if match else (None, rest)


def add_derived(frame: pd.DataFrame) -> None:
    packed = frame["packed"].astype(str).tolist()
    numbers = [designations.unpack_number(p) for p in packed]
    frame["number"] = pd.array(numbers, dtype="Int64")
    frame["is_numbered"] = frame["number"].notna().to_numpy()

    names, provisionals = zip(*(_split_readable(r) for r in frame["readable"].astype(str).tolist())) \
        if len(frame) else ((), ())
    provisionals = list(provisionals)
    for i, (number, value) in enumerate(zip(numbers, provisionals)):
        if number is None and not value:
            # No readable designation: fall back to unpacking the packed one.
            provisionals[i] = designations.unpack_provisional(packed[i]) or packed[i]
    frame["name"] = pd.Series(names, dtype=pd.ArrowDtype(pa.string()), index=frame.index)
    frame["provisional"] = pd.Series(provisionals, dtype=pd.ArrowDtype(pa.string()), index=frame.index)
    frame["key"] = pd.Series(
        [designations.designation_key(p) if p else None for p in provisionals],
        dtype=pd.ArrowDtype(pa.string()), index=frame.index)

    flag_values = np.fromiter((flags.parse_flags(f) for f in frame["flags"].astype(str).tolist()),
                              dtype=np.int64, count=len(frame))
    frame["flag_value"] = flag_values
    frame["orbit_type"] = (flag_values & flags.ORBIT_TYPE_MASK).astype(np.int16)
    for column, bit in flags.FLAG_BITS.items():
        frame[column] = (flag_values & bit) > 0

    arc = frame["arc"].astype(str)
    years = arc.str.extract(r"^(\d{4})-(\d{4})$")
    frame["first_obs_year"] = pd.to_numeric(years[0], errors="coerce").astype("Int64")
    frame["last_obs_year"] = pd.to_numeric(years[1], errors="coerce").astype("Int64")
    frame["arc_days"] = pd.to_numeric(arc.str.extract(r"^(\d+)\s*days$")[0], errors="coerce").astype("Int64")

    epochs = {value: designations.unpack_date(value) for value in frame["epoch"].astype(str).unique()}
    frame["epoch_date"] = frame["epoch"].astype(str).map(epochs)

    a, e, inc = frame["a_num"], frame["e_num"], np.radians(frame["incl_num"])
    frame["q"] = a * (1 - e)
    frame["Q"] = a * (1 + e)
    frame["period_years"] = a.where(a > 0) ** 1.5
    frame["tisserand_j"] = JUPITER_A / a + 2 * np.cos(inc) * np.sqrt((a / JUPITER_A) * (1 - e ** 2))
