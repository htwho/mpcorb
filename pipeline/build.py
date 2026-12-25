"""Write the static site: web/ files plus data products under site/data/."""
from __future__ import annotations

import gzip
import hashlib
import json
import shutil
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from pipeline import flags
from pipeline.config import OBJECT_SHARD_SIZE, PROVISIONAL_SHARD_SIZE
from pipeline.parse import Catalogue

SCHEMA_VERSION = 1
OBJECT_COLUMNS = ["packed", "number", "readable", "section", "H", "G", "epoch", "M", "peri", "node",
                  "incl", "e", "n", "a", "U", "ref", "nobs", "nopp", "arc", "rms", "perts", "computer",
                  "flags", "last_obs"]
U_ORDER = [str(d) for d in range(10)] + ["E", "D", "F", ""]
# The a–e–i data file (elements/): U as an index into this list, and one bit per flag.
ELEMENT_U_CODES = [str(d) for d in range(10)] + ["E", "D", "F"]
ELEMENT_FLAG_BITS = {"neo": 1, "neo_1km": 2, "pha": 4, "critical_list": 8, "one_opposition_earlier": 16, "named": 32}
SECTION_LABELS = ["numbered", "unnumbered", "one-opposition"]


def jd_from_date(date: str) -> float:
    """Julian date at 0h of an ISO calendar date (Gregorian)."""
    year, month, day = (int(x) for x in date.split("-"))
    if month <= 2:
        year, month = year - 1, month + 12
    century = year // 100
    b = 2 - century + century // 4
    return int(365.25 * (year + 4716)) + int(30.6001 * (month + 1)) + day + b - 1524.5


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Writer:
    """Writes files under the data directory and records size and sha256 for the manifest."""

    def __init__(self, root: Path):
        self.root = root
        self.files: dict[str, dict[str, Any]] = {}
        self.shard_sets: dict[str, dict[str, Any]] = {}

    def write(self, relative: str, data: bytes, rows: int | None = None, shard_set: str | None = None) -> None:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        digest = _sha256(data)
        rows = int(rows) if rows is not None else None
        if shard_set:
            entry = self.shard_sets.setdefault(shard_set, {"files": 0, "rows": 0, "bytes": 0, "_digests": []})
            entry["files"] += 1
            entry["rows"] += rows or 0
            entry["bytes"] += len(data)
            entry["_digests"].append(digest)
        else:
            self.files[relative] = {"bytes": len(data), "sha256": digest, **({"rows": rows} if rows is not None else {})}

    def json(self, relative: str, value: Any, rows: int | None = None, compact: bool = False) -> None:
        text = json.dumps(value, ensure_ascii=False, separators=(",", ":")) if compact \
            else json.dumps(value, ensure_ascii=False, indent=2)
        self.write(relative, (text + "\n").encode("utf-8"), rows)

    def manifest_shards(self) -> dict[str, dict[str, Any]]:
        result = {}
        for name, entry in self.shard_sets.items():
            combined = _sha256("".join(entry["_digests"]).encode())
            result[name] = {k: v for k, v in entry.items() if not k.startswith("_")} | {"sha256": combined}
        return result


def _gzip(text: str) -> bytes:
    # mtime=0 keeps output byte-identical when the input has not changed.
    return gzip.compress(text.encode("utf-8"), compresslevel=9, mtime=0)


def _as_string_array(series: pd.Series) -> pa.Array:
    """A column as an Arrow string array, without materialising Python objects."""
    if isinstance(series.dtype, (pd.ArrowDtype, pd.Int64Dtype)):
        data = pa.array(series.array)
    else:
        data = pa.array(series.to_numpy())
    if isinstance(data, pa.ChunkedArray):
        data = data.combine_chunks()
    return data if pa.types.is_string(data.type) else pc.cast(data, pa.string())


def _tsv_lines(frame: pd.DataFrame, columns: list[str], order: np.ndarray) -> pa.Array:
    """Tab-joined rows of the given columns, in the given row order."""
    indices = pa.array(order, type=pa.int64())
    arrays = [pc.take(_as_string_array(frame[column]), indices) for column in columns]
    return pc.binary_join_element_wise(*arrays, "\t", null_handling="replace", null_replacement="")


def _shard_text(header: str, lines: pa.Array, lo: int, hi: int) -> str:
    return header + "\n" + "\n".join(lines.slice(lo, hi - lo).to_pylist()) + "\n"


def compute_counts(frame: pd.DataFrame) -> dict[str, int]:
    sections = frame["section"].value_counts().to_dict()
    return {
        "total": int(len(frame)),
        "numbered": int(frame["is_numbered"].sum()),
        "unnumbered": int(sections.get(1, 0)),
        "one_opposition": int(sections.get(2, 0)),
        "named": int(frame["name"].notna().sum()),
        "neo": int(frame["neo"].sum()),
        "neo_1km": int(frame["neo_1km"].sum()),
        "pha": int(frame["pha"].sum()),
        "critical_list": int(frame["critical_list"].sum()),
        "one_opposition_earlier": int(frame["one_opposition_earlier"].sum()),
    }


def compute_summary(catalogue: Catalogue, counts: dict[str, int], source: dict[str, Any],
                    built_at: str, date: str, previous: dict | None) -> dict[str, Any]:
    frame = catalogue.frame
    type_counts = frame["orbit_type"].value_counts().to_dict()
    orbit_types = [{"code": code, "label": label, "count": int(type_counts.get(code, 0))}
                   for code, label in flags.ORBIT_TYPES.items()]
    undefined = sum(int(v) for k, v in type_counts.items() if k not in flags.ORBIT_TYPES)
    if undefined:
        orbit_types.append({"code": None, "label": "Undefined value", "count": undefined})

    u_counts = Counter(frame["U"].astype(str).tolist())
    uncertainty = [{"value": u or "blank", "count": int(u_counts.get(u, 0))} for u in U_ORDER]

    epochs = frame["epoch_date"].value_counts()
    main_epoch = epochs.index[0] if len(epochs) else None
    last_obs = pd.to_datetime(frame["last_obs"].astype(str), format="%Y%m%d", errors="coerce")
    return {
        "schema": SCHEMA_VERSION,
        "date": date,
        "built_at": built_at,
        "source": source,
        "epoch": {"date": main_epoch, "jd": jd_from_date(main_epoch) if main_epoch else None,
                  "share": float(epochs.iloc[0] / len(frame)) if len(epochs) else None},
        "last_observation_max": last_obs.max().strftime("%Y-%m-%d") if last_obs.notna().any() else None,
        "counts": counts,
        "orbit_types": orbit_types,
        "uncertainty": uncertainty,
        "parse": catalogue.report.to_dict(),
        "previous": {"date": previous.get("date"), "counts": previous.get("counts")} if previous else None,
    }


def history_entry(summary: dict[str, Any]) -> dict[str, Any]:
    return {
        "date": summary["date"],
        "built_at": summary["built_at"],
        "source": {k: summary["source"].get(k) for k in ("etag", "last_modified")},
        "counts": summary["counts"],
        "orbit_types": {str(t["code"]): t["count"] for t in summary["orbit_types"]},
    }


def _row_order(frame: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Positions of numbered objects by number, and of the others by designation key, with those keys."""
    is_numbered = frame["is_numbered"].to_numpy()
    numbers = frame["number"].to_numpy(dtype=np.float64, na_value=np.nan)
    positions = np.flatnonzero(is_numbered)
    numbered = positions[np.argsort(numbers[positions], kind="stable")]
    positions = np.flatnonzero(~is_numbered)
    keys = np.array(frame["key"].to_numpy(dtype=object)[positions], dtype=str)
    sort = np.argsort(keys, kind="stable")
    return numbered, positions[sort], keys[sort]


def _write_objects(writer: Writer, frame: pd.DataFrame, numbered: np.ndarray, unnumbered: np.ndarray,
                   keys: np.ndarray) -> dict[str, Any]:
    numbers = frame["number"].to_numpy(dtype=np.float64, na_value=np.nan)
    order = numbered
    lines = _tsv_lines(frame, OBJECT_COLUMNS, order)
    header = "\t".join(OBJECT_COLUMNS)
    shard_ids = numbers[order].astype(np.int64) // OBJECT_SHARD_SIZE
    starts = np.flatnonzero(np.r_[True, shard_ids[1:] != shard_ids[:-1]]) if len(order) else np.array([], int)
    bounds = list(starts) + [len(order)]
    for i, lo in enumerate(starts):
        hi = bounds[i + 1]
        writer.write(f"objects/n/{int(shard_ids[lo]):04d}.tsv.gz",
                     _gzip(_shard_text(header, lines, lo, hi)), hi - lo, "objects/n")

    order = unnumbered
    lines = _tsv_lines(frame, ["key"] + OBJECT_COLUMNS, order)
    header_u = "\t".join(["key"] + OBJECT_COLUMNS)
    first_keys = []
    for shard, lo in enumerate(range(0, len(order), OBJECT_SHARD_SIZE)):
        hi = min(lo + OBJECT_SHARD_SIZE, len(order))
        first_keys.append(str(keys[lo]))
        writer.write(f"objects/u/{shard:04d}.tsv.gz",
                     _gzip(_shard_text(header_u, lines, lo, hi)), hi - lo, "objects/u")
    writer.json("objects/u/index.json",
                {"shard_size": OBJECT_SHARD_SIZE, "count": len(keys), "first_keys": first_keys},
                rows=len(first_keys), compact=True)
    return {"numbered_shard_size": OBJECT_SHARD_SIZE, "columns": OBJECT_COLUMNS}


def _quantized(values: np.ndarray, top: float, missing: int, dtype: str) -> tuple[np.ndarray, float]:
    """Values in [0, top] as integers 0..missing-1 (missing marks a blank value), and the scale back."""
    scale = top / (missing - 1)
    steps = np.round(np.clip(values, 0, top) / scale)
    return np.where(np.isfinite(values), steps, missing).astype(dtype), scale


def _byte_planes(array: np.ndarray) -> bytes:
    """Little-endian bytes split into planes, all first bytes then all second bytes: gzip packs it smaller."""
    data = np.ascontiguousarray(array, dtype=array.dtype.newbyteorder("<")).view(np.uint8)
    return data.reshape(len(array), array.dtype.itemsize).T.tobytes()


def _write_elements(writer: Writer, frame: pd.DataFrame, numbered: np.ndarray, unnumbered: np.ndarray,
                    keys: np.ndarray) -> None:
    """a, e, i and the filter fields of every object, for the plots page to load whole and query."""
    order = np.concatenate([numbered, unnumbered])
    number = frame["number"].to_numpy(dtype=np.int64, na_value=0)[order].astype(np.uint32)
    a = frame["a_num"].to_numpy(dtype=np.float64)[order].astype(np.float32)
    e, e_scale = _quantized(frame["e_num"].to_numpy(dtype=np.float64)[order], 1.0, 65535, "<u2")
    i, i_scale = _quantized(frame["incl_num"].to_numpy(dtype=np.float64)[order], 180.0, 65535, "<u2")
    h_values = frame["H_num"].to_numpy(dtype=np.float64)[order]
    h = np.where(np.isfinite(h_values), np.round(np.clip(h_values, -327, 327) * 100), -32768).astype("<i2")
    u_codes = pd.Series(frame["U"].astype(str).to_numpy()[order]).map(
        {code: k for k, code in enumerate(ELEMENT_U_CODES)})
    u = u_codes.fillna(255).to_numpy().astype(np.uint8)
    bits = np.zeros(len(order), np.uint8)
    for column, bit in ELEMENT_FLAG_BITS.items():
        values = frame["name"].notna().to_numpy() if column == "named" else frame[column].to_numpy(dtype=bool)
        bits |= np.where(values[order], bit, 0).astype(np.uint8)

    columns = [
        ("number", number, {"note": "0 for unnumbered objects"}),
        ("a", a, {"unit": "au"}),
        ("e", e, {"scale": e_scale, "missing": 65535}),
        ("i", i, {"scale": i_scale, "missing": 65535, "unit": "deg"}),
        ("H", h, {"scale": 0.01, "missing": -32768, "unit": "mag"}),
        ("U", u, {"codes": ELEMENT_U_CODES, "missing": 255}),
        ("orbit_type", frame["orbit_type"].to_numpy()[order].astype(np.uint8), {}),
        ("flags", bits, {"bits": ELEMENT_FLAG_BITS}),
        ("section", frame["section"].to_numpy()[order].astype(np.uint8), {"values": SECTION_LABELS}),
    ]
    payload, layout, offset = [], [], 0
    for name, values, extra in columns:
        planes = _byte_planes(values)
        layout.append({"name": name, "type": values.dtype.name, "offset": offset, **extra})
        payload.append(planes)
        offset += len(planes)
    writer.write("elements/elements.bin.gz", gzip.compress(b"".join(payload), compresslevel=6, mtime=0),
                 rows=len(order))
    writer.write("elements/keys.txt.gz", _gzip("".join(f"{key}\n" for key in keys)), rows=len(keys))
    writer.json("elements/index.json", {
        "schema": 1,
        "rows": int(len(order)),
        "numbered": int(len(numbered)),
        "order": "numbered objects by number, then the others by designation key, as in objects/u",
        "layout": "each column stored as little-endian byte planes: all first bytes, then all second bytes",
        "data": "elements/elements.bin.gz",
        "keys": "elements/keys.txt.gz",
        "columns": layout,
        "orbit_types": {str(code): label for code, label in flags.ORBIT_TYPES.items()},
    })


def _write_search(writer: Writer, frame: pd.DataFrame) -> None:
    named = frame.loc[frame["name"].notna(), ["name", "number"]]
    names = sorted(([str(n), int(num)] for n, num in zip(named["name"], named["number"])),
                   key=lambda item: (item[0].casefold(), item[1]))
    writer.json("search/names.json", names, rows=len(names), compact=True)

    provisional = frame.loc[frame["is_numbered"] & frame["key"].notna(), ["key", "number"]]
    pairs = sorted(zip(provisional["key"].astype(str), provisional["number"].astype(int)))
    first_keys = []
    for shard, lo in enumerate(range(0, len(pairs), PROVISIONAL_SHARD_SIZE)):
        chunk = pairs[lo:lo + PROVISIONAL_SHARD_SIZE]
        first_keys.append(chunk[0][0])
        writer.write(f"search/provisional/{shard:04d}.tsv.gz",
                     _gzip("".join(f"{k}\t{n}\n" for k, n in chunk)), len(chunk), "search/provisional")
    writer.json("search/provisional/index.json",
                {"shard_size": PROVISIONAL_SHARD_SIZE, "count": len(pairs), "first_keys": first_keys},
                rows=len(first_keys), compact=True)


def write_snapshot(catalogue: Catalogue, path: Path) -> None:
    """Compact archive of all records (the Publish workflow attaches it to a GitHub Release)."""
    frame = catalogue.frame
    columns = {c: _as_string_array(frame[c]) for c in OBJECT_COLUMNS if c not in ("number", "section")}
    columns["number"] = pa.array(frame["number"].array)
    columns["section"] = pa.array(frame["section"].to_numpy())
    table = pa.table(columns)
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, path, compression="zstd")


def build_site(catalogue: Catalogue, out_dir: Path, web_dir: Path, summary: dict[str, Any],
               history: list[dict[str, Any]]) -> dict[str, Any]:
    """Build into a temporary directory, then swap it into place."""
    staging = out_dir.with_name(out_dir.name + ".staging")
    if staging.exists():
        shutil.rmtree(staging)
    shutil.copytree(web_dir, staging)
    writer = Writer(staging / "data")

    frame = catalogue.frame
    numbered, unnumbered, keys = _row_order(frame)
    object_info = _write_objects(writer, frame, numbered, unnumbered, keys)
    _write_elements(writer, frame, numbered, unnumbered, keys)
    _write_search(writer, frame)
    writer.json("summary.json", summary)
    writer.json("history.json", history, rows=len(history))
    writer.write("mpcorb-header.txt", ("\n".join(catalogue.header).rstrip() + "\n").encode("ascii", "replace"))

    digests = "".join(sorted(f["sha256"] for f in writer.files.values())) + \
        "".join(s["sha256"] for s in writer.manifest_shards().values())
    manifest = {
        "schema": SCHEMA_VERSION,
        "dataset_version": _sha256(digests.encode())[:16],
        "date": summary["date"],
        "built_at": summary["built_at"],
        "source": summary["source"],
        "objects": object_info,
        "files": writer.files,
        "shard_sets": writer.manifest_shards(),
    }
    (staging / "data" / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    previous = out_dir.with_name(out_dir.name + ".previous")
    if previous.exists():
        shutil.rmtree(previous)
    if out_dir.exists():
        out_dir.rename(previous)
    staging.rename(out_dir)
    if previous.exists():
        shutil.rmtree(previous)
    return manifest
