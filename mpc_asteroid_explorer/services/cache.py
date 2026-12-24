import json
import os
from pathlib import Path
from typing import Any

import pandas as pd


def write_parquet_atomic(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(path.suffix + ".part")
    try:
        df.to_parquet(part, index=False)
        with part.open("rb") as handle:
            os.fsync(handle.fileno())
        part.replace(path)
    except Exception:
        part.unlink(missing_ok=True)
        raise


def read_parquet(path: Path, columns: list[str] | None = None) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"Parquet cache not found: {path}")
    return pd.read_parquet(path, columns=columns)


def write_metadata(data: dict[str, Any], path: Path) -> None:
    part = path.with_suffix(".json.part")
    part.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
    part.replace(path)


def read_metadata(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}
