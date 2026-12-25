"""Counts recorded by each update, one JSON file per MPC file date.

A copy on this computer keeps them in data/metadata/history/; the public site's are in history/,
committed by the Publish workflow.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from pipeline.fetch import write_json_atomic

_NAME = re.compile(r"^\d{4}-\d{2}-\d{2}\.json$")


def load(history_dir: Path) -> list[dict[str, Any]]:
    if not history_dir.exists():
        return []
    entries = []
    for path in sorted(history_dir.iterdir()):
        if _NAME.match(path.name):
            entries.append(json.loads(path.read_text(encoding="utf-8")))
    return sorted(entries, key=lambda entry: entry["date"])


def latest_before(entries: list[dict[str, Any]], date: str) -> dict[str, Any] | None:
    """The most recent entry for an earlier MPC file, so rebuilding the same file compares against the one before."""
    earlier = [entry for entry in entries if entry["date"] < date]
    return earlier[-1] if earlier else None


def merged(entries: list[dict[str, Any]], new: dict[str, Any]) -> list[dict[str, Any]]:
    return sorted([e for e in entries if e["date"] != new["date"]] + [new], key=lambda e: e["date"])


def record(history_dir: Path, entry: dict[str, Any]) -> Path:
    path = history_dir / f"{entry['date']}.json"
    write_json_atomic(entry, path)
    return path
