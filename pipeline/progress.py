"""Machine-readable progress lines from `pipeline build --progress`, read by `pipeline serve`.

Each event is one stdout line: PREFIX followed by a JSON object with a "step" key. Steps, in order:
download, parse, validate, write, then exactly one of done, unchanged or failed.
"""
from __future__ import annotations

import json
import time

PREFIX = "@progress "


class Progress:
    def __init__(self, enabled: bool, interval: float = 0.25):
        self.enabled = enabled
        self.interval = interval
        self._last_download = 0.0

    def __call__(self, step: str, **data) -> None:
        if self.enabled:
            print(PREFIX + json.dumps({"step": step, **data}, ensure_ascii=False), flush=True)

    def download(self, done: int, total: int | None) -> None:
        """Byte counts while downloading, at most one line per interval (and always the last one)."""
        now = time.monotonic()
        if now - self._last_download >= self.interval or (total is not None and done >= total):
            self._last_download = now
            self("download", done=done, total=total)
