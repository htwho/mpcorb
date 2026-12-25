import http.client
import json
import sys
import textwrap
import threading
import time

import pytest

from pipeline.serve import App, make_server

# Stands in for `pipeline build --progress`: prints the same kind of progress lines.
FAKE_BUILD = textwrap.dedent("""
    import json, sys, time
    def emit(step, **data):
        print("@progress " + json.dumps({"step": step, **data}), flush=True)
    mode = sys.argv[1]
    emit("download")
    emit("download", done=50, total=100)
    print("a plain log line", flush=True)
    if mode == "slow":
        time.sleep(30)
    if mode == "fail":
        emit("failed", message="1 of 6 checks did not pass",
             gates=[{"name": "Ceres", "passed": False, "detail": "a = 9 au"}])
        sys.exit(2)
    if mode == "crash":
        raise SystemExit("boom: the MPC could not be reached")
    if mode == "unchanged":
        emit("unchanged", last_modified="Thu, 24 Dec 2026 12:48:20 GMT")
        sys.exit(0)
    emit("parse")
    emit("validate")
    emit("write")
    if mode == "slow-write":
        time.sleep(30)
    emit("done", date="2026-12-25", last_modified="Fri, 25 Dec 2026 12:48:20 GMT", total=3)
""")

SITE_SOURCE = {"etag": '"v1"', "last_modified": "Thu, 24 Dec 2026 12:48:20 GMT"}


@pytest.fixture
def server(tmp_path):
    web, site = tmp_path / "web", tmp_path / "site"
    web.mkdir()
    (web / "index.html").write_text("bare pages")
    script = tmp_path / "fake_build.py"
    script.write_text(FAKE_BUILD)
    options = {"mode": "ok", "remote": dict(SITE_SOURCE, bytes=96_000_000), "forced": []}

    def build_command(force):
        options["forced"].append(force)
        return [sys.executable, str(script), options["mode"]]

    def remote_check():
        if isinstance(options["remote"], Exception):
            raise options["remote"]
        return options["remote"]

    app = App(site, web, build_command, remote_check, cwd=tmp_path)
    httpd = make_server(app, 0)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    port = httpd.server_address[1]

    def call(method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        sent = {"Host": f"127.0.0.1:{port}"}
        if body is not None:
            sent["Content-Type"] = "application/json"
            sent["Origin"] = f"http://127.0.0.1:{port}"
        sent.update(headers or {})
        connection.request(method, path, body=json.dumps(body) if body is not None else None, headers=sent)
        response = connection.getresponse()
        data = response.read()
        connection.close()
        try:
            return response.status, json.loads(data)
        except ValueError:
            return response.status, data.decode()

    def wait_for_job():
        app.job.wait(20)
        return call("GET", "/api/status")[1]["job"]

    def build_site():
        (site / "data").mkdir(parents=True)
        (site / "index.html").write_text("built site")
        (site / "data" / "summary.json").write_text(json.dumps(
            {"date": "2026-12-24", "built_at": "2026-12-24T19:13:45Z", "source": SITE_SOURCE, "counts": {"total": 3}}))

    yield {"app": app, "call": call, "options": options, "wait": wait_for_job, "build_site": build_site, "port": port}
    app.stop()
    httpd.shutdown()
    httpd.server_close()


def test_serves_bare_pages_until_the_first_build(server):
    call = server["call"]
    assert call("GET", "/") == (200, "bare pages")
    code, status = call("GET", "/api/status")
    assert code == 200 and status["server"] == "mpcorb-local"
    assert status["site"] is None and status["job"] is None
    server["build_site"]()
    assert call("GET", "/") == (200, "built site")
    assert call("GET", "/api/status")[1]["site"]["source"]["etag"] == '"v1"'


@pytest.mark.parametrize("headers", [
    {"Origin": "http://evil.test"},
    {"Sec-Fetch-Site": "cross-site"},
    {"Content-Type": "text/plain"},
    {"Host": "evil.test:8765", "Origin": "http://evil.test:8765"},
])
def test_refuses_updates_from_other_sites(server, headers):
    code, payload = server["call"]("POST", "/api/update", body={}, headers=headers)
    assert code == 403 and "error" in payload
    assert server["app"].job is None


def test_status_is_not_readable_through_another_host_name(server):
    code, _ = server["call"]("GET", "/api/status", headers={"Host": "rebound.example:8765"})
    assert code == 403


def test_update_reports_progress_and_succeeds(server):
    call = server["call"]
    code, status = call("POST", "/api/update", body={"force": True})
    assert code == 202 and status["job"]["state"] == "running"
    assert server["options"]["forced"] == [True]
    job = server["wait"]()
    assert job["state"] == "succeeded" and job["step"] == "write"
    assert job["outcome"]["date"] == "2026-12-25"
    assert job["download"] == {"done": 50, "total": 100}
    assert "a plain log line" in job["log"]
    assert not any(line.startswith("@progress") for line in job["log"])


def test_only_one_update_at_a_time_and_cancel(server):
    call, options = server["call"], server["options"]
    options["mode"] = "slow"
    assert call("POST", "/api/update", body={})[0] == 202
    code, payload = call("POST", "/api/update", body={})
    assert code == 409 and payload["job"]["state"] == "running"
    deadline = time.time() + 10
    while server["app"].job.to_dict()["download"] is None and time.time() < deadline:
        time.sleep(0.05)
    assert call("POST", "/api/cancel", body={})[0] == 202
    assert server["wait"]()["state"] == "cancelled"


def test_cannot_cancel_while_site_files_are_replaced(server):
    call, options = server["call"], server["options"]
    options["mode"] = "slow-write"
    call("POST", "/api/update", body={})
    deadline = time.time() + 10
    while server["app"].job.to_dict()["step"] != "write" and time.time() < deadline:
        time.sleep(0.05)
    code, payload = call("POST", "/api/cancel", body={})
    assert code == 409 and "Too late" in payload["message"]
    assert payload["job"]["can_cancel"] is False
    server["app"].job.process.terminate()


@pytest.mark.parametrize("mode, state, message", [
    ("fail", "failed", "1 of 6 checks did not pass"),
    ("crash", "failed", "boom: the MPC could not be reached"),
    ("unchanged", "unchanged", None),
])
def test_update_outcomes(server, mode, state, message):
    server["options"]["mode"] = mode
    server["call"]("POST", "/api/update", body={})
    job = server["wait"]()
    assert job["state"] == state and job["message"] == message
    if mode == "fail":
        assert job["gates"][0]["name"] == "Ceres" and job["exit_code"] == 2


def test_check_compares_the_mpc_file_with_this_copy(server):
    call, options = server["call"], server["options"]
    server["build_site"]()
    remote = call("POST", "/api/check", body={})[1]["remote"]
    assert remote["newer"] is False and remote["bytes"] == 96_000_000 and remote["fresh"]
    options["remote"] = {"etag": '"v2"', "last_modified": "Fri, 25 Dec 2026 12:48:20 GMT", "bytes": 1}
    assert call("POST", "/api/check", body={})[1]["remote"]["newer"] is True
    options["remote"] = OSError("network is unreachable")
    remote = call("POST", "/api/check", body={})[1]["remote"]
    assert "network is unreachable" in remote["error"] and "newer" not in remote
