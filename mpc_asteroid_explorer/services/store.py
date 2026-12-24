from __future__ import annotations

import threading

import pandas as pd

from mpc_asteroid_explorer.config import PARQUET_PATH
from mpc_asteroid_explorer.services.cache import read_parquet

_lock = threading.RLock()
_update_lock = threading.Lock()
_frame: pd.DataFrame | None = None


def get_frame() -> pd.DataFrame:
    global _frame
    with _lock:
        if _frame is None:
            _frame = read_parquet(PARQUET_PATH)
        return _frame


def replace_frame(frame: pd.DataFrame) -> None:
    global _frame
    with _lock:
        _frame = frame


def update_lock() -> threading.Lock:
    return _update_lock
