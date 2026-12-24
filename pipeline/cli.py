"""Command line: `python -m pipeline check` and `python -m pipeline build`."""
from __future__ import annotations

import argparse
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from pipeline import history
from pipeline.build import build_site, compute_counts, compute_summary, history_entry, write_snapshot
from pipeline.config import (DEFAULT_SITE_DIR, GZIP_PATH, HISTORY_DIR, MPCORB_URL, RAW_PATH,
                             SOURCE_STATE_PATH, WEB_DIR)
from pipeline.fetch import fetch, remote_version
from pipeline.parse import parse_mpcorb
from pipeline.validate import run_gates


def _log(message: str, start: float | None = None) -> None:
    suffix = f" ({time.time() - start:.1f} s)" if start is not None else ""
    print(f"[pipeline] {message}{suffix}", flush=True)


def _github_output(**values: str) -> None:
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as handle:
            for key, value in values.items():
                handle.write(f"{key}={value}\n")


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
    same = bool(last) and (
        (remote["etag"] and remote["etag"] == last.get("etag")) or
        (not remote["etag"] and remote["last_modified"] and remote["last_modified"] == last.get("last_modified")))
    _log(f"remote ETag {remote['etag']}, Last-Modified {remote['last_modified']}")
    _log("unchanged since the last recorded build" if same else "new MPC file available")
    _github_output(changed="false" if same else "true")
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    started = time.time()
    now = datetime.now(timezone.utc)
    date = args.date or now.strftime("%Y-%m-%d")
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
        t = time.time()
        result = fetch(args.url, args.gz_path, args.raw_path, args.state_path, force=args.force_download)
        raw_path = args.raw_path
        source = {"url": args.url, "etag": result.etag, "last_modified": result.last_modified,
                  "bytes_gz": result.bytes_gz, "fetched_at": result.fetched_at}
        _log(("downloaded" if result.downloaded else "not modified; reusing") +
             f" {args.gz_path.name}, Last-Modified {result.last_modified}", t)

    t = time.time()
    catalogue = parse_mpcorb(raw_path)
    _log(f"parsed {catalogue.report.parsed_rows:,} records, {catalogue.report.failed_rows:,} failed", t)

    entries = history.load(args.history_dir)
    previous = history.latest_before(entries, date)
    counts = compute_counts(catalogue.frame)
    gates = run_gates(catalogue.frame, catalogue.report, counts, previous)
    for gate in gates:
        print(f"  [{'pass' if gate.passed else 'FAIL'}] {gate.name}: {gate.detail}")
    failed = [gate for gate in gates if not gate.passed]
    if failed and not args.skip_validation:
        _log(f"{len(failed)} validation gate(s) failed; the existing site was left unchanged")
        return 2

    summary = compute_summary(catalogue, counts, source, built_at, date, previous)
    summary["validation"] = [gate.to_dict() for gate in gates]
    entry = history_entry(summary)

    t = time.time()
    manifest = build_site(catalogue, args.out, args.web_dir, summary, history.merged(entries, entry))
    shards = manifest["shard_sets"]
    _log(f"wrote {args.out} (dataset {manifest['dataset_version']}, "
         f"{sum(s['files'] for s in shards.values()):,} shards, "
         f"{sum(s['bytes'] for s in shards.values()) / 1e6:.0f} MB)", t)

    if args.record_history:
        path = history.record(args.history_dir, entry)
        _log(f"recorded {path.relative_to(args.history_dir.parent)}")
    if args.snapshot_dir:
        t = time.time()
        snapshot = args.snapshot_dir / f"mpcorb-{date}.parquet"
        write_snapshot(catalogue, snapshot)
        _log(f"wrote snapshot {snapshot} ({snapshot.stat().st_size / 1e6:.0f} MB)", t)
    _github_output(date=date)
    _log("done", started)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m pipeline", description=__doc__)
    parser.add_argument("--url", default=MPCORB_URL, help=argparse.SUPPRESS)
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("check", help="report whether MPC has a newer file than the last recorded build")
    check.add_argument("--history-dir", type=Path, default=HISTORY_DIR)
    check.set_defaults(func=cmd_check)

    build = sub.add_parser("build", help="download (if changed), parse, validate and write the site")
    build.add_argument("--from-local", type=Path, metavar="MPCORB.DAT", help="parse this file; no download")
    build.add_argument("--out", type=Path, default=DEFAULT_SITE_DIR, help="site output directory")
    build.add_argument("--force-download", action="store_true", help="download even if unchanged")
    build.add_argument("--record-history", action="store_true", help="write history/<date>.json")
    build.add_argument("--snapshot-dir", type=Path, help="also write a Parquet snapshot here")
    build.add_argument("--skip-validation", action="store_true", help="build even if a gate fails")
    build.add_argument("--date", help="build date YYYY-MM-DD (UTC); default today")
    build.add_argument("--history-dir", type=Path, default=HISTORY_DIR)
    build.add_argument("--web-dir", type=Path, default=WEB_DIR, help=argparse.SUPPRESS)
    build.add_argument("--gz-path", type=Path, default=GZIP_PATH, help=argparse.SUPPRESS)
    build.add_argument("--raw-path", type=Path, default=RAW_PATH, help=argparse.SUPPRESS)
    build.add_argument("--state-path", type=Path, default=SOURCE_STATE_PATH, help=argparse.SUPPRESS)
    build.set_defaults(func=cmd_build)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
