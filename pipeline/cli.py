"""Command line: `python -m pipeline serve`, `build` and `check`."""
from __future__ import annotations

import argparse
import json
import os
import signal
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

from pipeline import history
from pipeline.config import (DEFAULT_PORT, DEFAULT_SITE_DIR, GZIP_PATH, LOCAL_HISTORY_DIR, MPCORB_URL,
                             RAW_PATH, SOURCE_STATE_PATH, WEB_DIR)
from pipeline.fetch import data_date, fetch, remote_version, same_version
from pipeline.progress import Progress


def _log(message: str, start: float | None = None) -> None:
    suffix = f" ({time.time() - start:.1f} s)" if start is not None else ""
    print(f"[pipeline] {message}{suffix}", flush=True)


def _github_output(**values: str) -> None:
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as handle:
            for key, value in values.items():
                handle.write(f"{key}={value}\n")


def site_source(site_dir: Path) -> dict:
    """The MPC file version a built site was made from, or {} if there is no site yet."""
    try:
        return json.loads((site_dir / "data" / "summary.json").read_text(encoding="utf-8")).get("source") or {}
    except (OSError, ValueError):
        return {}


def cmd_check(args: argparse.Namespace) -> int:
    """Has MPC published a file other than the one the last recorded build used?"""
    entries = history.load(args.history_dir)
    last = entries[-1]["source"] if entries else {}
    try:
        remote = remote_version(args.url)
    except Exception as exc:  # network trouble: let the build try and report properly
        _log(f"could not read remote version ({exc}); assuming changed")
        _github_output(changed="true")
        return 0
    same = same_version(remote, last)
    _log(f"remote ETag {remote['etag']}, Last-Modified {remote['last_modified']}")
    _log("unchanged since the last recorded build" if same else "new MPC file available")
    _github_output(changed="false" if same else "true")
    return 0


def _exit_on_sigterm(signum, frame):
    raise SystemExit(128 + signum)


def cmd_build(args: argparse.Namespace) -> int:
    report = Progress(args.progress)
    # Cancelling from the page sends SIGTERM; exit normally so partial downloads are removed.
    previous = signal.signal(signal.SIGTERM, _exit_on_sigterm)
    try:
        return _build(args, report)
    except Exception as exc:
        if not args.progress:
            raise
        traceback.print_exc(file=sys.stdout)
        report("failed", message=f"{type(exc).__name__}: {exc}")
        return 1
    finally:
        signal.signal(signal.SIGTERM, previous)


def _build(args: argparse.Namespace, report: Progress) -> int:
    # Imported here so `serve` and `check` start without loading pandas.
    from pipeline.build import build_site, compute_counts, compute_summary, history_entry, write_snapshot
    from pipeline.parse import parse_mpcorb
    from pipeline.validate import run_gates

    started = time.time()
    now = datetime.now(timezone.utc)
    built_at = now.isoformat(timespec="seconds").replace("+00:00", "Z")

    if args.from_local:
        raw_path = args.from_local
        stat = raw_path.stat()
        source = {"url": MPCORB_URL, "local_file": raw_path.name, "etag": None,
                  "last_modified": datetime.fromtimestamp(stat.st_mtime, timezone.utc)
                  .strftime("%a, %d %b %Y %H:%M:%S GMT"),
                  "bytes": stat.st_size, "fetched_at": None}
        _log(f"using local file {raw_path}")
    else:
        report("download")
        t = time.time()
        result = fetch(args.url, args.gz_path, args.raw_path, args.state_path, force=args.force_download,
                       progress=report.download)
        raw_path = args.raw_path
        source = {"url": args.url, "etag": result.etag, "last_modified": result.last_modified,
                  "bytes_gz": result.bytes_gz, "fetched_at": result.fetched_at}
        _log(("downloaded" if result.downloaded else "not modified; reusing") +
             f" {args.gz_path.name}, Last-Modified {result.last_modified}", t)
        if args.if_changed and not result.downloaded and same_version(site_source(args.out), source):
            _log(f"{args.out} already holds this MPC file; nothing to rebuild")
            report("unchanged", last_modified=result.last_modified)
            return 0

    # Builds are named after the MPC file's date, so rebuilding the same file replaces its entry.
    date = args.date or data_date(source["last_modified"]) or now.strftime("%Y-%m-%d")

    report("parse")
    t = time.time()
    catalogue = parse_mpcorb(raw_path)
    _log(f"parsed {catalogue.report.parsed_rows:,} records, {catalogue.report.failed_rows:,} failed", t)

    report("validate")
    entries = history.load(args.history_dir)
    previous = history.latest_before(entries, date)
    counts = compute_counts(catalogue.frame)
    gates = run_gates(catalogue.frame, catalogue.report, counts, previous)
    for gate in gates:
        print(f"  [{'pass' if gate.passed else 'FAIL'}] {gate.name}: {gate.detail}", flush=True)
    failed = [gate for gate in gates if not gate.passed]
    if failed and not args.skip_validation:
        _log(f"{len(failed)} validation gate(s) failed; the existing site was left unchanged")
        report("failed", message=f"{len(failed)} of {len(gates)} checks did not pass",
               gates=[gate.to_dict() for gate in failed])
        return 2

    summary = compute_summary(catalogue, counts, source, built_at, date, previous)
    summary["validation"] = [gate.to_dict() for gate in gates]
    entry = history_entry(summary)

    report("write")
    t = time.time()
    manifest = build_site(catalogue, args.out, args.web_dir, summary, history.merged(entries, entry))
    shards = manifest["shard_sets"]
    _log(f"wrote {args.out} (dataset {manifest['dataset_version']}, "
         f"{sum(s['files'] for s in shards.values()):,} shards, "
         f"{sum(s['bytes'] for s in shards.values()) / 1e6:.0f} MB)", t)

    if args.record_history:
        path = history.record(args.history_dir, entry)
        _log(f"recorded {path}")
    if args.snapshot_dir:
        t = time.time()
        snapshot = args.snapshot_dir / f"mpcorb-{date}.parquet"
        write_snapshot(catalogue, snapshot)
        _log(f"wrote snapshot {snapshot} ({snapshot.stat().st_size / 1e6:.0f} MB)", t)
    _github_output(date=date)
    _log("done", started)
    report("done", date=date, last_modified=source["last_modified"], total=counts["total"])
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    from pipeline.serve import serve

    def build_command(force: bool) -> list[str]:
        command = [sys.executable, "-m", "pipeline", "--url", args.url, "build",
                   "--progress", "--if-changed", "--record-history",
                   "--out", str(args.out), "--history-dir", str(args.history_dir), "--web-dir", str(args.web_dir),
                   "--gz-path", str(args.gz_path), "--raw-path", str(args.raw_path),
                   "--state-path", str(args.state_path)]
        return command + (["--force-download"] if force else [])

    return serve(args.out, args.web_dir, args.port, build_command, args.url, open_browser=args.open)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m pipeline", description=__doc__)
    parser.add_argument("--url", default=MPCORB_URL, help=argparse.SUPPRESS)
    sub = parser.add_subparsers(dest="command", required=True)

    def paths(command: argparse.ArgumentParser) -> None:
        command.add_argument("--history-dir", type=Path, default=LOCAL_HISTORY_DIR,
                             help="where each update's counts are kept (default: data/metadata/history)")
        command.add_argument("--web-dir", type=Path, default=WEB_DIR, help=argparse.SUPPRESS)
        command.add_argument("--gz-path", type=Path, default=GZIP_PATH, help=argparse.SUPPRESS)
        command.add_argument("--raw-path", type=Path, default=RAW_PATH, help=argparse.SUPPRESS)
        command.add_argument("--state-path", type=Path, default=SOURCE_STATE_PATH, help=argparse.SUPPRESS)

    serve = sub.add_parser("serve", help="serve the site on this computer, with a button that downloads new data")
    serve.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"port on 127.0.0.1 (default {DEFAULT_PORT})")
    serve.add_argument("--out", type=Path, default=DEFAULT_SITE_DIR, help="site directory to serve and rebuild")
    serve.add_argument("--open", action="store_true", help="open the site in the default browser")
    paths(serve)
    serve.set_defaults(func=cmd_serve)

    build = sub.add_parser("build", help="download (if changed), parse, validate and write the site")
    build.add_argument("--from-local", type=Path, metavar="MPCORB.DAT", help="parse this file; no download")
    build.add_argument("--out", type=Path, default=DEFAULT_SITE_DIR, help="site output directory")
    build.add_argument("--force-download", action="store_true", help="download even if unchanged")
    build.add_argument("--if-changed", action="store_true",
                       help="stop without rebuilding if the MPC file is the one the site already holds")
    build.add_argument("--record-history", action="store_true", help="record this update's counts in --history-dir")
    build.add_argument("--snapshot-dir", type=Path, help="also write a Parquet snapshot here")
    build.add_argument("--skip-validation", action="store_true", help="build even if a gate fails")
    build.add_argument("--date", help="data date YYYY-MM-DD; default the MPC file's Last-Modified date")
    build.add_argument("--progress", action="store_true", help=argparse.SUPPRESS)
    paths(build)
    build.set_defaults(func=cmd_build)

    check = sub.add_parser("check", help="report whether MPC has a newer file than the last recorded build")
    check.add_argument("--history-dir", type=Path, default=LOCAL_HISTORY_DIR)
    check.set_defaults(func=cmd_check)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
