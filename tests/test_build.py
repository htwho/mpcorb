import gzip
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from pipeline import history
from pipeline.build import (ELEMENT_FLAG_BITS, ELEMENT_U_CODES, build_site, compute_counts, compute_summary,
                            history_entry, jd_from_date, write_snapshot)
from pipeline.validate import run_gates

ROOT = Path(__file__).resolve().parents[1]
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



def read_elements(out):
    """The a–e–i data file decoded the way index.json describes it."""
    index = json.loads((out / "data/elements/index.json").read_text())
    raw = gzip.decompress((out / "data" / index["data"]).read_bytes())
    n, columns = index["rows"], {}
    for column in index["columns"]:
        dtype = np.dtype(column["type"]).newbyteorder("<")
        planes = np.frombuffer(raw, np.uint8, n * dtype.itemsize, column["offset"]).reshape(dtype.itemsize, n)
        columns[column["name"]] = np.ascontiguousarray(planes.T).view(dtype).ravel()
    return index, columns


def test_elements_file_holds_every_object_in_shard_order(site, catalogue):
    out, manifest, _ = site
    index, columns = read_elements(out)
    spec = {c["name"]: c for c in index["columns"]}
    frame = catalogue.frame
    numbered = frame[frame["is_numbered"]].sort_values("number")
    others = frame[~frame["is_numbered"]].sort_values("key")
    order = pd.concat([numbered, others])
    assert index["rows"] == 14 and index["numbered"] == 9
    assert columns["number"].tolist() == numbered["number"].astype(int).tolist() + [0] * 5
    keys = gzip.decompress((out / "data" / index["keys"]).read_bytes()).decode().splitlines()
    assert keys == others["key"].tolist() == ["1942RH", "1960SB1", "2013RY194", "2014WA620", "4847P-L"]

    assert np.allclose(columns["a"], order["a_num"].to_numpy(), rtol=1e-7, atol=0)
    for name, source in (("e", "e_num"), ("i", "incl_num")):
        error = np.abs(columns[name] * spec[name]["scale"] - order[source].to_numpy())
        assert error.max() <= spec[name]["scale"] / 2 + 1e-12, name
    h = order["H_num"].to_numpy()
    blank = columns["H"] == spec["H"]["missing"]
    assert (blank == np.isnan(h)).all()
    assert np.allclose(columns["H"][~blank] * 0.01, h[~blank])
    assert [ELEMENT_U_CODES[c] if c != 255 else "" for c in columns["U"]] == order["U"].astype(str).tolist()
    assert columns["orbit_type"].tolist() == order["orbit_type"].tolist()
    assert np.bincount(columns["section"]).tolist() == [9, 4, 1]

    bits = ELEMENT_FLAG_BITS
    assert columns["flags"][0] == bits["critical_list"] | bits["named"]  # (1) Ceres
    assert columns["flags"][2] == bits["neo"] | bits["neo_1km"] | bits["named"]  # (433) Eros
    counts = compute_counts(frame)
    for name in ("neo", "neo_1km", "pha", "critical_list", "named"):
        assert int((columns["flags"] & bits[name] > 0).sum()) == counts[name], name
    assert manifest["files"]["elements/elements.bin.gz"]["rows"] == 14
    assert manifest["files"]["elements/keys.txt.gz"]["rows"] == 5


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js")
def test_browser_decoder_reads_the_elements_file(site):
    out, _, _ = site
    index, columns = read_elements(out)
    script = "\n".join([
        'import { readFileSync } from "node:fs";',
        'import { gunzipSync } from "node:zlib";',
        f'import * as el from "{(ROOT / "web/js/elements.js").as_uri()}";',
        f"const root = {json.dumps(str(out / 'data'))};",
        'const index = JSON.parse(readFileSync(`${root}/elements/index.json`, "utf8"));',
        "const cat = el.makeCatalogue(index, new Uint8Array(gunzipSync(readFileSync(`${root}/${index.data}`))));",
        'const all = { types: null, sections: null, only: "", h: [null, null], u: null };',
        "const rows = Array.from({ length: cat.n }, (_, r) => r);",
        "console.log(JSON.stringify({ number: Array.from(cat.columns.number), a: Array.from(cat.columns.a),",
        "  e: rows.map((r) => el.eOf(cat, r)), i: rows.map((r) => el.iOf(cat, r)), H: rows.map((r) => el.hOf(cat, r)),",
        "  U: rows.map((r) => el.uOf(cat, r)), section: Array.from(cat.columns.section),",
        '  pha: Array.from(el.selectRows(cat, { ...all, only: "pha" })),',
        "  numberedNeo: Array.from(el.selectRows(cat, { ...all, only: \"neo\", sections: [0] })) }));",
    ])
    result = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True,
                            check=True, timeout=60)
    data = json.loads(result.stdout)
    spec = {c["name"]: c for c in index["columns"]}

    def decoded(name):
        raw = columns[name]
        return [None if v == spec[name]["missing"] else float(v) * spec[name]["scale"] for v in raw]

    assert data["number"] == columns["number"].tolist()
    assert data["a"] == [float(v) for v in columns["a"]]
    for name in ("e", "i", "H"):
        assert data[name] == pytest.approx(decoded(name)), name
    assert data["U"] == [ELEMENT_U_CODES[c] if c != 255 else "" for c in columns["U"]]
    assert data["section"] == columns["section"].tolist()
    flags = columns["flags"]
    assert data["pha"] == np.flatnonzero(flags & ELEMENT_FLAG_BITS["pha"]).tolist()
    assert data["numberedNeo"] == np.flatnonzero((flags & ELEMENT_FLAG_BITS["neo"] > 0) & (columns["section"] == 0)).tolist()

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
