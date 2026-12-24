"""Gates a new build must pass before it may replace the published site."""
from __future__ import annotations

from dataclasses import asdict, dataclass

import pandas as pd

from pipeline.parse import ParseReport

MAX_FAILED_FRACTION = 1e-4      # 0.01 % of records
MAX_TOTAL_DROP = 0.01           # 1 % fewer objects than the previous build
MAX_INVALID_FRACTION = 1e-4
CERES_A_RANGE = (2.76, 2.77)


@dataclass
class Gate:
    name: str
    passed: bool
    detail: str

    def to_dict(self) -> dict:
        return asdict(self)


def run_gates(frame: pd.DataFrame, report: ParseReport, counts: dict[str, int],
              previous: dict | None) -> list[Gate]:
    gates: list[Gate] = []
    total = len(frame)

    failed = report.failed_rows / report.raw_rows if report.raw_rows else 1.0
    gates.append(Gate("parse failures", report.raw_rows > 0 and failed <= MAX_FAILED_FRACTION,
                      f"{report.failed_rows:,} of {report.raw_rows:,} records ({failed:.4%})"))

    invalid = int((frame["a_num"].isna() | (frame["a_num"] <= 0) |
                   frame["e_num"].isna() | (frame["e_num"] < 0) | (frame["e_num"] >= 1) |
                   frame["incl_num"].isna() | (frame["incl_num"] < 0) | (frame["incl_num"] > 180)).sum())
    gates.append(Gate("orbital elements in range", total > 0 and invalid / total <= MAX_INVALID_FRACTION,
                      f"{invalid:,} records with missing or out-of-range a, e or i"))

    mismatch = int((frame["is_numbered"] != (frame["section"] == 0)).sum())
    gates.append(Gate("numbered section consistent", mismatch == 0,
                      f"{mismatch:,} records where the packed number disagrees with the file section"))

    ceres = frame.loc[frame["number"] == 1, "a_num"]
    low, high = CERES_A_RANGE
    ceres_ok = len(ceres) == 1 and low <= float(ceres.iloc[0]) <= high
    gates.append(Gate("Ceres sanity check", ceres_ok,
                      f"a = {float(ceres.iloc[0]):.7f} au" if len(ceres) else "(1) Ceres not found"))

    if previous:
        before = previous.get("counts", {})
        prev_total, prev_numbered = before.get("total"), before.get("numbered")
        if prev_total:
            drop = (prev_total - counts["total"]) / prev_total
            gates.append(Gate("total not shrinking", drop <= MAX_TOTAL_DROP,
                              f"{prev_total:,} → {counts['total']:,} ({-drop:+.2%}) vs {previous.get('date')}"))
        if prev_numbered is not None:
            gates.append(Gate("numbered not decreasing", counts["numbered"] >= prev_numbered,
                              f"{prev_numbered:,} → {counts['numbered']:,} vs {previous.get('date')}"))
    return gates
