from pathlib import Path

import numpy as np

from mpc_asteroid_explorer.services.parser import classify_orbit_flag, parse_line, parse_mpcorb


def make_line(**values) -> str:
    line = list(" " * 202)
    fields = {
        "designation": (0, 7, "00001"), "H": (8, 13, " 3.34"), "G": (14, 19, " 0.15"),
        "epoch": (20, 25, "K2669"), "M": (26, 35, "274.41935"), "peri": (37, 46, " 73.29420"),
        "node": (48, 57, " 80.24863"), "i": (59, 68, " 10.58803"), "e": (70, 79, "0.0796923"),
        "n": (80, 91, " 0.21430445"), "a": (92, 103, "  2.7655526"),
        "uncertainty": (105, 106, "0"), "reference": (107, 116, "MPO980521"),
        "nobs": (117, 122, " 7297"), "nopp": (123, 126, "126"), "rms": (137, 141, "0.83"),
        "coarse": (142, 145, "M-v"), "precise": (146, 149, "30k"),
        "computer": (150, 160, "Veres     "), "flag": (161, 165, "0008"),
        "name": (166, 194, "(1) Ceres                   "), "last": (194, 202, "20260103"),
    }
    fields.update(values)
    for _, (start, end, value) in fields.items():
        line[start:end] = str(value).ljust(end - start)[:end - start]
    return "".join(line)


def test_parse_normal_numbered_and_flag():
    record = parse_line(make_line())
    assert record["designation"] == "00001"
    assert record["is_numbered"]
    assert record["flag"] == "0008"
    assert classify_orbit_flag(record["flag"]) == "Hilda"
    assert record["H"] == 3.34


def test_blanks_and_unnumbered():
    record = parse_line(make_line(designation=(0, 7, "K24A00A"), H=(8, 13, ""), G=(14, 19, ""),
                                  name=(166, 194, "")))
    assert not record["is_numbered"]
    assert np.isnan(record["H"]) and np.isnan(record["G"])
    assert record["name"] is None


def test_invalid_eccentricity_is_marked(tmp_path: Path):
    path = tmp_path / "sample.dat"
    path.write_text("header\n-----\n" + make_line(e=(70, 79, "1.2000000")) + "\n", encoding="ascii")
    frame, report = parse_mpcorb(path)
    assert not bool(frame.iloc[0]["is_valid_orbit"])
    assert report.invalid_orbits == 1


def test_short_line_is_reported(tmp_path: Path):
    path = tmp_path / "sample.dat"
    path.write_text("header\n-----\ntoo short\n", encoding="ascii")
    frame, report = parse_mpcorb(path)
    assert frame.empty
    assert report.failed_rows == 1


def test_orbit_classes():
    assert classify_orbit_flag("0008") == "Hilda"
    assert classify_orbit_flag("0009") == "Jupiter Trojan"
    assert classify_orbit_flag("4000") == "Other"
    assert classify_orbit_flag("") == "Unknown"
