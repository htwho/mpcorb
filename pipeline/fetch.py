"""Conditional, atomic download of MPCORB.DAT.gz."""
from __future__ import annotations

import gzip
import json
import os
import shutil
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import httpx

from pipeline.config import CHUNK_SIZE, USER_AGENT


@dataclass
class FetchResult:
    url: str
    downloaded: bool          # False when the server answered 304 Not Modified
    etag: str | None
    last_modified: str | None
    bytes_gz: int
    fetched_at: str

    def to_dict(self) -> dict:
        return asdict(self)


def _client(timeout: float = 120) -> httpx.Client:
    return httpx.Client(follow_redirects=True, timeout=timeout, headers={"User-Agent": USER_AGENT})


def read_state(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def write_json_atomic(data: dict | list, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    part.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    part.replace(path)


def same_version(a: dict | None, b: dict | None) -> bool:
    """Do two {etag, last_modified} records describe the same file? ETags win when both have one."""
    if not a or not b:
        return False
    if a.get("etag") and b.get("etag"):
        return a["etag"] == b["etag"]
    return bool(a.get("last_modified")) and a.get("last_modified") == b.get("last_modified")


def data_date(last_modified: str | None) -> str | None:
    """YYYY-MM-DD (UTC) of an HTTP date such as "Thu, 24 Dec 2026 12:48:20 GMT"."""
    try:
        return parsedate_to_datetime(last_modified).astimezone(timezone.utc).strftime("%Y-%m-%d")
    except (TypeError, ValueError, IndexError):
        return None


def remote_version(url: str, client: httpx.Client | None = None) -> dict[str, str | int | None]:
    """ETag, Last-Modified and size of the remote file, from a HEAD request."""
    owned = client is None
    client = client or _client(30)
    try:
        response = client.head(url)
        response.raise_for_status()
        length = response.headers.get("content-length", "")
        return {"etag": response.headers.get("etag"), "last_modified": response.headers.get("last-modified"),
                "bytes": int(length) if length.isdigit() else None}
    finally:
        if owned:
            client.close()


def decompress_gzip(source: Path, destination: Path) -> int:
    """Decompress to a .part file first, so a corrupt archive never replaces a good file."""
    part = destination.with_name(destination.name + ".part")
    try:
        with gzip.open(source, "rb") as incoming, part.open("wb") as outgoing:
            shutil.copyfileobj(incoming, outgoing, CHUNK_SIZE)
            outgoing.flush()
            os.fsync(outgoing.fileno())
        size = part.stat().st_size
        part.replace(destination)
        return size
    except BaseException:
        part.unlink(missing_ok=True)
        raise


def fetch(url: str, gz_path: Path, raw_path: Path, state_path: Path, force: bool = False,
          client: httpx.Client | None = None,
          progress: Callable[[int, int | None], None] | None = None) -> FetchResult:
    """Download url to gz_path unless the server reports it unchanged, then decompress to raw_path.

    progress, if given, is called with (bytes received, Content-Length or None) as the download runs.
    """
    state = read_state(state_path)
    headers: dict[str, str] = {}
    if not force and gz_path.exists() and state.get("url") == url:
        if state.get("etag"):
            headers["If-None-Match"] = state["etag"]
        if state.get("last_modified"):
            headers["If-Modified-Since"] = state["last_modified"]

    owned = client is None
    client = client or _client()
    gz_path.parent.mkdir(parents=True, exist_ok=True)
    part = gz_path.with_name(gz_path.name + ".part")
    try:
        with client.stream("GET", url, headers=headers) as response:
            if response.status_code == 304:
                result = FetchResult(url, False, state.get("etag"), state.get("last_modified"),
                                     gz_path.stat().st_size, datetime.now(timezone.utc).isoformat())
                if not raw_path.exists():
                    decompress_gzip(gz_path, raw_path)
                return result
            response.raise_for_status()
            length = response.headers.get("content-length", "")
            total = int(length) if length.isdigit() else None
            received = 0
            with part.open("wb") as handle:
                for chunk in response.iter_bytes(CHUNK_SIZE):
                    handle.write(chunk)
                    received += len(chunk)
                    if progress:  # bytes on the wire, comparable with Content-Length
                        progress(response.num_bytes_downloaded or received, total)
                handle.flush()
                os.fsync(handle.fileno())
            etag, last_modified = response.headers.get("etag"), response.headers.get("last-modified")
        # Validate by decompressing before the new archive replaces the old one.
        decompress_gzip(part, raw_path)
        part.replace(gz_path)
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    finally:
        if owned:
            client.close()

    result = FetchResult(url, True, etag, last_modified, gz_path.stat().st_size,
                         datetime.now(timezone.utc).isoformat())
    write_json_atomic({"url": url, "etag": etag, "last_modified": last_modified,
                       "fetched_at": result.fetched_at}, state_path)
    return result
