from __future__ import annotations

import gzip
import os
import shutil
from pathlib import Path
from typing import Callable

import httpx

from mpc_asteroid_explorer.config import CHUNK_SIZE
from mpc_asteroid_explorer.models import DownloadReport


def remote_info(url: str, timeout: float = 20) -> dict[str, str | int | None]:
    response = httpx.head(url, follow_redirects=True, timeout=timeout)
    response.raise_for_status()
    return {"etag": response.headers.get("etag"), "last_modified": response.headers.get("last-modified"),
            "content_length": int(response.headers["content-length"]) if response.headers.get("content-length") else None}


def download_file(url: str, destination: Path, progress: Callable[[int, int | None], None] | None = None,
                  timeout: float = 60) -> DownloadReport:
    destination.parent.mkdir(parents=True, exist_ok=True)
    part = destination.with_suffix(destination.suffix + ".part")
    report = DownloadReport.start()
    try:
        with httpx.stream("GET", url, follow_redirects=True, timeout=timeout) as response:
            report.http_status = response.status_code
            response.raise_for_status()
            report.etag, report.last_modified = response.headers.get("etag"), response.headers.get("last-modified")
            total = int(response.headers["content-length"]) if response.headers.get("content-length") else None
            with part.open("wb") as handle:
                for chunk in response.iter_bytes(CHUNK_SIZE):
                    handle.write(chunk)
                    report.bytes_downloaded += len(chunk)
                    if progress:
                        progress(report.bytes_downloaded, total)
                handle.flush()
                os.fsync(handle.fileno())
        part.replace(destination)
        report.finish()
        return report
    except Exception:
        part.unlink(missing_ok=True)
        raise


def decompress_gzip(source: Path, destination: Path) -> int:
    part = destination.with_suffix(destination.suffix + ".part")
    try:
        with gzip.open(source, "rb") as incoming, part.open("wb") as outgoing:
            shutil.copyfileobj(incoming, outgoing, CHUNK_SIZE)
            outgoing.flush()
            os.fsync(outgoing.fileno())
        size = part.stat().st_size
        part.replace(destination)
        return size
    except Exception:
        part.unlink(missing_ok=True)
        raise
