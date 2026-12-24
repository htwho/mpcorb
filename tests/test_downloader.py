import gzip
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest

from mpc_asteroid_explorer.services.downloader import decompress_gzip, download_file


def test_download_success(tmp_path: Path):
    request = httpx.Request("GET", "https://example.test/data.gz")
    response = httpx.Response(200, content=b"abc", request=request,
                              headers={"content-length": "3", "etag": "v1"})
    with patch("httpx.stream") as stream:
        stream.return_value.__enter__.return_value = response
        report = download_file(str(request.url), tmp_path / "data.gz")
    assert (tmp_path / "data.gz").read_bytes() == b"abc"
    assert report.bytes_downloaded == 3


def test_http_error_cleans_part_and_preserves_destination(tmp_path: Path):
    destination = tmp_path / "data.gz"
    destination.write_bytes(b"old")
    response = httpx.Response(500, request=httpx.Request("GET", "https://example.test/data.gz"))
    with patch("httpx.stream") as stream:
        stream.return_value.__enter__.return_value = response
        with pytest.raises(httpx.HTTPStatusError):
            download_file("https://example.test/data.gz", destination)
    assert destination.read_bytes() == b"old"
    assert not (tmp_path / "data.gz.part").exists()


def test_decompress_and_corrupt_cleanup(tmp_path: Path):
    source, output = tmp_path / "valid.gz", tmp_path / "data"
    with gzip.open(source, "wb") as handle:
        handle.write(b"orbit data")
    assert decompress_gzip(source, output) == 10
    assert output.read_bytes() == b"orbit data"
    source.write_bytes(b"broken")
    with pytest.raises(gzip.BadGzipFile):
        decompress_gzip(source, output)
    assert output.read_bytes() == b"orbit data"
    assert not (tmp_path / "data.part").exists()
