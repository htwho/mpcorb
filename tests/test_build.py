import gzip
import json

import pytest

from pipeline import history
from pipeline.build import build_site, compute_counts, compute_summary, history_entry, jd_from_date, write_snapshot
from pipeline.validate import run_gates

SOURCE = {"url": "https://example.test/MPCORB.DAT.gz", "etag": '"abc"', "last_modified": "Thu, 24 Dec 2026 12:48:20 GMT"}


@pytest.fixture
def site(tmp_path, catalogue):
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<!doctype html>", encoding="utf-8")
    counts = compute_counts(catalogue.frame)
    summary = compute_summary(catalogue, counts, SOURCE, "2026-12-27T15:30:00Z", "2026-12-27", None)
    out = tmp_path / "site"
    manifest = build_site(catalogue, out, web, summary, [history_entry(summary)])
    return out, manifest, summary


def read_tsv(path):
    return [line.split("\t") for line in gzip.decompress(path.read_bytes()).decode().splitlines()]


def test_counts_match_the_fixture(catalogue):
    counts = compute_counts(catalogue.frame)
    assert counts["total"] == 14
    assert counts["numbered"] == 9
    assert counts["unnumbered"] == 4
    assert counts["one_opposition"] == 1
    assert counts["named"] == 7
    assert counts["neo"] == 3 and counts["pha"] == 2 and counts["neo_1km"] == 1


def test_numbered_shards_by_thousand(site):
    out, manifest, _ = site
    rows = read_tsv(out / "data/objects/n/0000.tsv.gz")
    header = rows[0]
    numbers = [row[header.index("number")] for row in rows[1:]]
    assert numbers == ["1", "2", "433"]
    ceres = dict(zip(header, rows[1]))
    assert ceres["readable"] == "(1) Ceres" and ceres["a"] == "2.7655526" and ceres["flags"] == "4000"
    assert (out / "data/objects/n/0895.tsv.gz").exists()   # 895910
    assert manifest["shard_sets"]["objects/n"]["rows"] == 9


def test_unnumbered_shards_sorted_by_key_with_index(site):
    out, manifest, _ = site
    index = json.loads((out / "data/objects/u/index.json").read_text())
    assert index["count"] == 5
    assert index["first_keys"] == ["1942RH"]
    rows = read_tsv(out / "data/objects/u/0000.tsv.gz")
    keys = [row[0] for row in rows[1:]]
    assert keys == sorted(keys) == ["1942RH", "1960SB1", "2013RY194", "2014WA620", "4847P-L"]
    assert rows[1][rows[0].index("number")] == ""


def test_search_files(site):
    out, _, _ = site
    names = json.loads((out / "data/search/names.json").read_text())
    assert ["Eros", 433] in names and ["Astronautica", 100000] in names
    assert [n for n, _ in names] == sorted((n for n, _ in names), key=str.casefold)
    pairs = [line.split("\t") for line in
             gzip.decompress((out / "data/search/provisional/0000.tsv.gz").read_bytes()).decode().splitlines()]
    assert pairs == [["2026DM18", "895910"], ["A900MA", "20958"]]


def test_summary_manifest_and_header(site):
    out, manifest, summary = site
    assert summary["epoch"] == {"date": "2026-06-09", "jd": 2461200.5, "share": pytest.approx(13 / 14)}
    types = {t["code"]: t["count"] for t in summary["orbit_types"]}
    assert types[2] == 1 and types[10] == 1 and types[0] == 7
    assert manifest["files"]["summary.json"]["sha256"]
    assert (out / "index.html").exists()
    assert (out / "data/mpcorb-header.txt").read_text().startswith("MINOR PLANET CENTER ORBIT DATABASE")
    assert not (out.parent / "site.staging").exists()


def test_rebuild_replaces_site(tmp_path, catalogue, site):
    out, first, summary = site
    (out / "stale.txt").write_text("old")
    build_site(catalogue, out, tmp_path / "web", summary, [])
    assert not (out / "stale.txt").exists()


def test_jd_from_date():
    assert jd_from_date("2000-01-01") == 2451544.5
    assert jd_from_date("2026-06-09") == 2461200.5


def test_gates_pass_on_good_data_and_catch_regressions(catalogue):
    counts = compute_counts(catalogue.frame)
    assert all(g.passed for g in run_gates(catalogue.frame, catalogue.report, counts, None))
    previous = {"date": "2026-12-20", "counts": {"total": 20, "numbered": 10}}
    failed = {g.name for g in run_gates(catalogue.frame, catalogue.report, counts, previous) if not g.passed}
    assert failed == {"total not shrinking", "numbered not decreasing"}


def test_gates_catch_missing_ceres(catalogue):
    frame = catalogue.frame[catalogue.frame["packed"] != "00001"]
    gates = run_gates(frame, catalogue.report, compute_counts(frame), None)
    assert [g.name for g in gates if not g.passed] == ["Ceres sanity check"]


def test_history_record_and_latest_before(tmp_path, catalogue):
    counts = compute_counts(catalogue.frame)
    for date in ("2026-12-13", "2026-12-20"):
        entry = history_entry(compute_summary(catalogue, counts, SOURCE, f"{date}T15:30:00Z", date, None))
        history.record(tmp_path, entry)
    entries = history.load(tmp_path)
    assert [e["date"] for e in entries] == ["2026-12-13", "2026-12-20"]
    assert history.latest_before(entries, "2026-12-20")["date"] == "2026-12-13"
    assert history.latest_before(entries, "2026-12-27")["date"] == "2026-12-20"
    assert history.latest_before(entries, "2026-12-01") is None


def test_snapshot(tmp_path, catalogue):
    import pyarrow.parquet as pq
    path = tmp_path / "snap.parquet"
    write_snapshot(catalogue, path)
    table = pq.read_table(path)
    assert table.num_rows == 14
    assert table.column("a").to_pylist()[0] == "2.7655526"
