"""`python -m pipeline serve`: the site on this computer, with an update button.

Serves the built site (or web/ until the first build) on 127.0.0.1, plus a small JSON API under
/api/ that the overview page's "Download latest data" button uses:

  GET  /api/status   this copy's data version, the last MPC check, and the update job
  POST /api/check    ask the MPC for its current file version (a HEAD request)
  POST /api/update   start `pipeline build` in a child process; body {"force": false}
  POST /api/cancel   stop the running update (refused while site files are being replaced)

Each update runs as its own process, so the ~2 GB a build needs is returned when it ends. The API
only answers requests addressed to a loopback name, and POSTs only from the site's own pages, so
other websites open in the browser cannot start an update.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
import webbrowser
from collections import deque
from collections.abc import Callable
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from pipeline.config import ROOT
from pipeline.progress import PREFIX

SERVER_NAME = "mpcorb-local"
LOOPBACK = {"localhost", "127.0.0.1", "::1"}
LOG_LINES = 60          # log lines sent to the page
CHECK_TTL = 600         # seconds a check of the MPC's file version stays fresh
BUILD_STEPS = ("download", "parse", "validate", "write")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


class UpdateJob:
    """One run of `pipeline build --progress`, followed through its progress lines."""

    def __init__(self, command: list[str], cwd: Path):
        self.id = f"{time.time():.0f}"
        self.state = "running"          # then succeeded, unchanged, failed or cancelled
        self.step = "start"
        self.download: dict[str, int | None] | None = None
        self.outcome: dict[str, Any] | None = None
        self.message: str | None = None
        self.gates: list[dict] | None = None
        self.exit_code: int | None = None
        self.started_at, self.finished_at = _now(), None
        self._started, self._elapsed = time.monotonic(), None
        self._cancelled = False
        self.log: deque[str] = deque(maxlen=200)
        self._lock = threading.Lock()
        env = dict(os.environ, PYTHONUNBUFFERED="1")
        self.process = subprocess.Popen(command, cwd=cwd, env=env, stdout=subprocess.PIPE,
                                        stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                        errors="replace", bufsize=1)
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()

    def _read(self) -> None:
        assert self.process.stdout is not None
        for raw in self.process.stdout:
            line = raw.rstrip("\n")
            event = None
            if line.startswith(PREFIX):
                try:
                    event = json.loads(line[len(PREFIX):])
                except ValueError:
                    pass
            with self._lock:
                if isinstance(event, dict):
                    self._apply(event)
                elif line:
                    self.log.append(line)
        code = self.process.wait()
        with self._lock:
            self.exit_code = code
            self.finished_at = _now()
            self._elapsed = time.monotonic() - self._started
            outcome = (self.outcome or {}).get("step")
            if self._cancelled:
                self.state = "cancelled"
            elif outcome in ("done", "unchanged") and code == 0:
                self.state = "succeeded" if outcome == "done" else "unchanged"
            else:
                self.state = "failed"
                if not self.message:
                    last = next((l for l in reversed(self.log) if l.strip()), None)
                    self.message = last or f"the build stopped with exit code {code}"

    def _apply(self, event: dict) -> None:
        step = event.get("step")
        if step in BUILD_STEPS:
            self.step = step
            if step == "download" and "done" in event:
                self.download = {"done": event.get("done"), "total": event.get("total")}
        elif step in ("done", "unchanged"):
            self.outcome = event
        elif step == "failed":
            self.outcome = event
            self.message = event.get("message")
            self.gates = event.get("gates")

    @property
    def running(self) -> bool:
        return self.state == "running"

    def wait(self, timeout: float | None = None) -> None:
        self._reader.join(timeout)

    def cancel(self) -> tuple[bool, str]:
        with self._lock:
            if self.state != "running":
                return False, "No update is running."
            if self.step == "write":
                return False, "Too late to cancel: the site files are being replaced. This takes under a minute."
            self._cancelled = True
            self.process.terminate()
            return True, "Cancelling."

    def to_dict(self) -> dict[str, Any]:
        with self._lock:
            elapsed = self._elapsed if self._elapsed is not None else time.monotonic() - self._started
            return {"id": self.id, "state": self.state, "step": self.step, "download": self.download,
                    "outcome": self.outcome, "message": self.message, "gates": self.gates,
                    "exit_code": self.exit_code, "started_at": self.started_at,
                    "finished_at": self.finished_at, "elapsed": round(elapsed, 1),
                    "can_cancel": self.state == "running" and self.step != "write",
                    "log": list(self.log)[-LOG_LINES:]}


class App:
    """State shared by all requests: where the site is, the last MPC check and the current job."""

    def __init__(self, site_dir: Path, web_dir: Path, build_command: Callable[[bool], list[str]],
                 remote_check: Callable[[], dict], cwd: Path = ROOT):
        self.site_dir, self.web_dir = Path(site_dir), Path(web_dir)
        self.build_command, self.remote_check, self.cwd = build_command, remote_check, cwd
        self.job: UpdateJob | None = None
        self.remote: dict[str, Any] | None = None
        self._remote_at = 0.0
        self._lock = threading.Lock()

    def root(self) -> Path:
        """The built site, or the bare pages until the first build has finished."""
        return self.site_dir if (self.site_dir / "index.html").is_file() else self.web_dir

    def site(self) -> dict[str, Any] | None:
        try:
            summary = json.loads((self.site_dir / "data" / "summary.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        source = summary.get("source") or {}
        return {"date": summary.get("date"), "built_at": summary.get("built_at"),
                "source": {k: source.get(k) for k in ("etag", "last_modified", "local_file")},
                "total": (summary.get("counts") or {}).get("total")}

    def _remote_view(self) -> dict[str, Any] | None:
        """The last check, with "newer" worked out against the site as it is now."""
        if self.remote is None:
            return None
        from pipeline.fetch import same_version
        view = dict(self.remote, fresh=time.monotonic() - self._remote_at < CHECK_TTL)
        if not view.get("error"):
            site = self.site()
            view["newer"] = not (site and same_version(site["source"], view))
        return view

    def status(self) -> dict[str, Any]:
        return {"server": SERVER_NAME, "site": self.site(), "remote": self._remote_view(),
                "job": self.job.to_dict() if self.job else None}

    def check(self) -> dict[str, Any]:
        try:
            remote = dict(self.remote_check(), error=None)
        except Exception as exc:  # offline, DNS, MPC down: report it, do not fail the request
            remote = {"etag": None, "last_modified": None, "bytes": None, "error": f"{type(exc).__name__}: {exc}"}
        remote["checked_at"] = _now()
        with self._lock:
            self.remote, self._remote_at = remote, time.monotonic()
        return self.status()

    def start(self, force: bool) -> tuple[HTTPStatus, dict[str, Any]]:
        with self._lock:
            if self.job and self.job.running:
                return HTTPStatus.CONFLICT, {"error": "An update is already running.", **self.status()}
            self.job = UpdateJob(self.build_command(force), self.cwd)
            self.remote = None  # the MPC version is checked again once the update ends
        return HTTPStatus.ACCEPTED, self.status()

    def cancel(self) -> tuple[HTTPStatus, dict[str, Any]]:
        if not self.job:
            return HTTPStatus.CONFLICT, {"error": "No update is running.", **self.status()}
        ok, message = self.job.cancel()
        return (HTTPStatus.ACCEPTED if ok else HTTPStatus.CONFLICT), {"message": message, **self.status()}

    def stop(self) -> None:
        if self.job and self.job.running:
            self.job.process.terminate()


class Handler(SimpleHTTPRequestHandler):
    server_version = "mpcorb-serve"

    def __init__(self, request, client_address, server):
        super().__init__(request, client_address, server, directory=str(server.app.root()))

    @property
    def app(self) -> App:
        return self.server.app  # type: ignore[attr-defined]

    # Static files: always revalidate, so pages never mix files from two builds.
    def end_headers(self) -> None:
        if not self.path.startswith("/api/"):
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_request(self, code: int | str = "-", size: int | str = "-") -> None:
        """Log errors only; the page asks for /api/status every second during an update."""
        value = getattr(code, "value", code)
        if isinstance(value, int) and value >= 400:
            super().log_request(code, size)

    def _send_json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _addressed_to_loopback(self) -> bool:
        """Refuse other host names, so a site that resolves its name to 127.0.0.1 cannot read the API."""
        host = urlsplit("//" + self.headers.get("Host", "")).hostname
        return host in LOOPBACK

    def _from_own_page(self) -> bool:
        """A POST must come from this site's pages (or a tool that sends no browser headers)."""
        origin = self.headers.get("Origin")
        if origin and urlsplit(origin).netloc != self.headers.get("Host"):
            return False
        if self.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none"):
            return False
        # application/json cannot be sent cross-site without a CORS preflight, which this server never grants.
        return self.headers.get("Content-Type", "").split(";")[0].strip() == "application/json"

    def _api_path(self) -> str | None:
        path = urlsplit(self.path).path
        return path if path.startswith("/api/") else None

    def do_GET(self) -> None:
        path = self._api_path()
        if path is None:
            return super().do_GET()
        if not self._addressed_to_loopback():
            return self._send_json(HTTPStatus.FORBIDDEN, {"error": "Use http://127.0.0.1 to reach this API."})
        if path == "/api/status":
            return self._send_json(HTTPStatus.OK, self.app.status())
        self._send_json(HTTPStatus.NOT_FOUND, {"error": f"No such API: {path}"})

    def do_POST(self) -> None:
        path = self._api_path()
        if path is None:
            return self._send_json(HTTPStatus.METHOD_NOT_ALLOWED, {"error": "Only /api/ accepts POST."})
        if not (self._addressed_to_loopback() and self._from_own_page()):
            return self._send_json(HTTPStatus.FORBIDDEN, {"error": "Updates can only be started from this site's own pages."})
        length = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(min(length, 10_000)) or b"{}") if length else {}
        except ValueError:
            return self._send_json(HTTPStatus.BAD_REQUEST, {"error": "The request body is not JSON."})
        if path == "/api/check":
            return self._send_json(HTTPStatus.OK, self.app.check())
        if path == "/api/update":
            return self._send_json(*self.app.start(force=bool(body.get("force"))))
        if path == "/api/cancel":
            return self._send_json(*self.app.cancel())
        self._send_json(HTTPStatus.NOT_FOUND, {"error": f"No such API: {path}"})


def make_server(app: App, port: int) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.app = app  # type: ignore[attr-defined]
    return server


def serve(site_dir: Path, web_dir: Path, port: int, build_command: Callable[[bool], list[str]], url: str,
          open_browser: bool = False) -> int:
    def remote_check() -> dict:
        from pipeline.fetch import remote_version
        return remote_version(url)

    app = App(site_dir, web_dir, build_command, remote_check)
    try:
        server = make_server(app, port)
    except OSError as exc:
        print(f"[serve] cannot listen on 127.0.0.1:{port} ({exc.strerror}). "
              f"Another program may be using it; try: python -m pipeline serve --port {port + 1}", file=sys.stderr)
        return 1
    address = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"[serve] {address}  serving {app.root()}", flush=True)
    print("[serve] use Download latest data on the overview page to update; Ctrl+C to stop", flush=True)
    if open_browser:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[serve] stopped", flush=True)
    finally:
        app.stop()
        server.server_close()
    return 0
