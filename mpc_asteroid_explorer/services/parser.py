from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd

from mpc_asteroid_explorer.config import FLAG_CLASSES
from mpc_asteroid_explorer.models import ParseReport

Converter = Callable[[str], object]
FIELD_SPECS: dict[str, tuple[int, int, Converter]] = {
    "designation": (0, 7, str), "H": (8, 13, float), "G": (14, 19, float),
    "epoch": (20, 25, str), "M": (26, 35, float), "peri": (37, 46, float),
    "node": (48, 57, float), "i": (59, 68, float), "e": (70, 79, float),
    "n": (80, 91, float), "a": (92, 103, float), "uncertainty": (105, 106, str),
    "reference": (107, 116, str), "nobs": (117, 122, int),
    "nopp": (123, 126, int), "rms": (137, 141, float),
    "coarse_perturbers": (142, 145, str), "precise_perturbers": (146, 149, str),
    "computer": (150, 160, str), "flag": (161, 165, str),
    "name": (166, 194, str), "last_observation": (194, 202, str),
}
NUMERIC_COLUMNS = ["H", "G", "M", "peri", "node", "i", "e", "n", "a", "nobs", "nopp", "rms"]


def classify_orbit_flag(flag: object) -> str:
    value = str(flag).strip() if flag is not None else ""
    if not value:
        return "Unknown"
    return FLAG_CLASSES.get(value.zfill(4), "Other")


def _value(text: str, converter: Converter) -> object:
    value = text.strip()
    if not value:
        return np.nan if converter in (float, int) else None
    try:
        return converter(value)
    except (TypeError, ValueError):
        return np.nan if converter in (float, int) else value


def parse_line(line: str) -> dict[str, object]:
    if len(line.rstrip("\r\n")) < 103:
        raise ValueError(f"record too short ({len(line.rstrip())} characters)")
    record = {name: _value(line[start:end], converter)
              for name, (start, end, converter) in FIELD_SPECS.items()}
    record["designation"] = str(record["designation"] or "").strip()
    record["flag"] = str(record["flag"] or "").strip().zfill(4) if record["flag"] else ""
    record["name"] = str(record["name"] or "").strip() or None
    record["is_numbered"] = record["designation"].isdigit()
    record["object_id"] = hashlib.sha1(
        f"{record['designation']}|{record['name'] or ''}".encode()
    ).hexdigest()[:16]
    return record


def add_derived_columns(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty and not len(df.columns):
        df = pd.DataFrame(columns=[*FIELD_SPECS, "is_numbered", "object_id"])
    for column in NUMERIC_COLUMNS:
        df[column] = pd.to_numeric(df[column], errors="coerce")
    df["q"] = df["a"] * (1 - df["e"])
    df["Q"] = df["a"] * (1 + df["e"])
    df["orbital_period_year"] = df["a"].where(df["a"] > 0) ** 1.5
    df["orbit_class"] = df["flag"].map(classify_orbit_flag)
    df["is_valid_orbit"] = (
        df["a"].gt(0) & df["e"].ge(0) & df["e"].lt(1) &
        df["i"].ge(0) & df["i"].le(180) &
        df["q"].le(df["a"]) & df["a"].le(df["Q"])
    )
    df["has_name"] = df["name"].notna()
    df["has_absolute_magnitude"] = df["H"].notna()
    dates = pd.to_datetime(df["last_observation"], format="%Y%m%d", errors="coerce")
    df["has_recent_observation"] = dates.ge(pd.Timestamp.now() - pd.DateOffset(years=5))
    return df


def parse_mpcorb(path: Path, progress: Callable[[int], None] | None = None) -> tuple[pd.DataFrame, ParseReport]:
    records: list[dict[str, object]] = []
    report = ParseReport()
    in_data = False
    with path.open("r", encoding="ascii", errors="replace") as handle:
        for line_no, line in enumerate(handle, 1):
            if not in_data:
                if line.startswith("-----"):
                    in_data = True
                continue
            if not line.strip():
                continue
            report.raw_rows += 1
            try:
                records.append(parse_line(line))
            except Exception as exc:
                report.failed_rows += 1
                if len(report.errors) < 100:
                    report.errors.append({"line": line_no, "reason": str(exc)})
            if progress and report.raw_rows % 10_000 == 0:
                progress(report.raw_rows)
    df = add_derived_columns(pd.DataFrame.from_records(records))
    report.parsed_rows = len(df)
    report.invalid_orbits = int((~df["is_valid_orbit"]).sum()) if len(df) else 0
    report.validation_failures = {
        "invalid_a": int((df["a"].isna() | df["a"].le(0)).sum()),
        "invalid_e": int((df["e"].isna() | ~df["e"].between(0, 1, inclusive="left")).sum()),
        "invalid_i": int((df["i"].isna() | ~df["i"].between(0, 180)).sum()),
        "negative_nobs": int(df["nobs"].lt(0).sum()),
        "negative_nopp": int(df["nopp"].lt(0).sum()),
    }
    return df, report
