import gzip
import json

import httpx
import pytest

from pipeline import cli
from pipeline.fetch import FetchResult, data_date, fetch, same_version
from pipeline.progress import PREFIX

URL = "https://example.test/MPCORB.DAT.gz"
PAYLOAD = b"MPCORB test content\n"


def client_for(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def paths(tmp_path):
    return tmp_path / "MPCORB.DAT.gz", tmp_path / "MPCORB.DAT", tmp_path / "state.json"


def test_download_then_not_modified(tmp_path):
    gz, raw, state = paths(tmp_path)
    seen = []

    def handler(request):
        seen.append(dict(request.headers))
        if request.headers.get("if-none-match") == '"v1"':
            return httpx.Response(304)
        return httpx.Response(200, content=gzip.compress(PAYLOAD),
                              headers={"etag": '"v1"', "last-modified": "Thu, 24 Dec 2026 12:48:20 GMT"})

    first = fetch(URL, gz, raw, state, client=client_for(handler))
    assert first.downloaded and raw.read_bytes() == PAYLOAD
    assert json.loads(state.read_text())["etag"] == '"v1"'

    raw.unlink()  # a missing raw file is restored from the cached archive
    second = fetch(URL, gz, raw, state, client=client_for(handler))
    assert not second.downloaded and second.etag == '"v1"'
    assert raw.read_bytes() == PAYLOAD
    assert seen[1]["if-none-match"] == '"v1"'

    third = fetch(URL, gz, raw, state, force=True, client=client_for(handler))
    assert third.downloaded and "if-none-match" not in seen[2]


def test_corrupt_archive_keeps_previous_files(tmp_path):
    gz, raw, state = paths(tmp_path)
    gz.write_bytes(gzip.compress(b"old"))
    raw.write_bytes(b"old")

    def handler(request):
        return httpx.Response(200, content=b"this is not gzip")

    with pytest.raises(gzip.BadGzipFile):
        fetch(URL, gz, raw, state, force=True, client=client_for(handler))
    assert raw.read_bytes() == b"old"
    assert gzip.decompress(gz.read_bytes()) == b"old"
    assert not any(p.name.endswith(".part") for p in tmp_path.iterdir())


def test_http_error_keeps_previous_files(tmp_path):
    gz, raw, state = paths(tmp_path)
    raw.write_bytes(b"old")
    with pytest.raises(httpx.HTTPStatusError):
        fetch(URL, gz, raw, state, client=client_for(lambda request: httpx.Response(503)))
    assert raw.read_bytes() == b"old"


@pytest.mark.parametrize("remote, expected", [
    ({"etag": '"same"', "last_modified": "x"}, "false"),
    ({"etag": '"new"', "last_modified": "x"}, "true"),
])
def test_check_writes_github_output(tmp_path, monkeypatch, remote, expected):
    history_dir = tmp_path / "history"
    history_dir.mkdir()
    (history_dir / "2026-12-20.json").write_text(json.dumps(
        {"date": "2026-12-20", "source": {"etag": '"same"', "last_modified": "x"}, "counts": {}}))
    output = tmp_path / "github_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setattr(cli, "remote_version", lambda url: remote)
    assert cli.main(["check", "--history-dir", str(history_dir)]) == 0
    assert output.read_text().strip() == f"changed={expected}"


def test_build_from_local_end_to_end(tmp_path, fixture_path):
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("ok")
    out, history_dir = tmp_path / "site", tmp_path / "history"
    code = cli.main(["build", "--from-local", str(fixture_path), "--out", str(out), "--web-dir", str(web),
                     "--history-dir", str(history_dir), "--record-history", "--date", "2026-12-27"])
    assert code == 0
    assert json.loads((out / "data/summary.json").read_text())["counts"]["numbered"] == 9
    assert (history_dir / "2026-12-27.json").exists()
    # a later build whose previous update had more objects fails its gates and leaves the site alone
    (history_dir / "2027-01-02.json").write_text(json.dumps(
        {"date": "2027-01-02", "source": {}, "counts": {"total": 99, "numbered": 99}}))
    before = (out / "data/summary.json").read_text()
    code = cli.main(["build", "--from-local", str(fixture_path), "--out", str(out), "--web-dir", str(web),
                     "--history-dir", str(history_dir), "--date", "2027-01-09"])
    assert code == 2
    assert (out / "data/summary.json").read_text() == before


def test_download_reports_progress(tmp_path):
    gz, raw, state = paths(tmp_path)
    body = gzip.compress(PAYLOAD * 1000)
    seen = []
    fetch(URL, gz, raw, state, client=client_for(lambda request: httpx.Response(200, content=body)),
          progress=lambda done, total: seen.append((done, total)))
    assert seen and seen[-1] == (len(body), len(body))


@pytest.mark.parametrize("a, b, same", [
    ({"etag": '"x"', "last_modified": "A"}, {"etag": '"x"', "last_modified": "B"}, True),
    ({"etag": '"x"', "last_modified": "A"}, {"etag": '"y"', "last_modified": "A"}, False),
    ({"etag": None, "last_modified": "A"}, {"etag": '"y"', "last_modified": "A"}, True),
    ({"etag": None, "last_modified": None}, {"etag": None, "last_modified": None}, False),
    ({}, {"etag": '"x"'}, False),
])
def test_same_version(a, b, same):
    assert same_version(a, b) is same


def test_data_date():
    assert data_date("Thu, 24 Dec 2026 12:48:20 GMT") == "2026-12-24"
    assert data_date(None) is None and data_date("not a date") is None


def progress_events(output):
    return [json.loads(line[len(PREFIX):]) for line in output.splitlines() if line.startswith(PREFIX)]


def test_build_progress_and_if_changed(tmp_path, fixture_path, monkeypatch, capsys):
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("ok")
    out, history_dir = tmp_path / "site", tmp_path / "history"
    common = ["--out", str(out), "--web-dir", str(web), "--history-dir", str(history_dir), "--progress"]
    assert cli.main(["build", "--from-local", str(fixture_path), "--record-history", *common]) == 0
    events = progress_events(capsys.readouterr().out)
    assert [e["step"] for e in events] == ["parse", "validate", "write", "done"]
    summary = json.loads((out / "data/summary.json").read_text())
    # a build is named after the MPC file's date, not the day it ran
    assert summary["date"] == data_date(summary["source"]["last_modified"]) == events[-1]["date"]
    assert (history_dir / f"{summary['date']}.json").exists()

    # the MPC answers 304 for the file this site already holds: nothing is rebuilt
    def not_modified(url, gz_path, raw_path, state_path, force=False, progress=None):
        return FetchResult(url, False, None, summary["source"]["last_modified"], 1, "now")
    monkeypatch.setattr(cli, "fetch", not_modified)
    before = (out / "data/manifest.json").stat().st_mtime_ns
    assert cli.main(["build", "--if-changed", "--raw-path", str(fixture_path), *common]) == 0
    assert [e["step"] for e in progress_events(capsys.readouterr().out)] == ["download", "unchanged"]
    assert (out / "data/manifest.json").stat().st_mtime_ns == before


def test_build_progress_reports_errors(tmp_path, monkeypatch, capsys):
    def offline(*args, **kwargs):
        raise httpx.ConnectError("network is unreachable")
    monkeypatch.setattr(cli, "fetch", offline)
    assert cli.main(["build", "--progress", "--out", str(tmp_path / "site"), "--history-dir", str(tmp_path)]) == 1
    output = capsys.readouterr().out
    assert progress_events(output)[-1] == {"step": "failed", "message": "ConnectError: network is unreachable"}
    assert "Traceback" in output
