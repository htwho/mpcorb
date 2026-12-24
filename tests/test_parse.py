import pandas as pd
import pytest

from pipeline.parse import parse_mpcorb


def by_packed(catalogue, packed):
    frame = catalogue.frame
    return frame.loc[frame["packed"] == packed].iloc[0]


def test_sections_and_numbering(catalogue):
    frame = catalogue.frame
    assert catalogue.report.parsed_rows == 14
    assert catalogue.report.failed_rows == 0
    assert frame["section"].value_counts().sort_index().to_dict() == {0: 9, 1: 4, 2: 1}
    assert int(frame["is_numbered"].sum()) == 9
    assert by_packed(catalogue, "~19mA")["number"] == 895910
    assert by_packed(catalogue, "A0000")["number"] == 100000
    assert len(catalogue.header) == 42


def test_names_and_provisional_designations(catalogue):
    ceres = by_packed(catalogue, "00001")
    assert ceres["name"] == "Ceres"
    assert pd.isna(ceres["provisional"])
    numbered_unnamed = by_packed(catalogue, "~19mA")
    assert pd.isna(numbered_unnamed["name"])
    assert numbered_unnamed["provisional"] == "2026 DM18"
    assert numbered_unnamed["key"] == "2026DM18"
    old_style = by_packed(catalogue, "20958")   # '(20958) A900 MA' is a designation, not a name
    assert pd.isna(old_style["name"]) and old_style["provisional"] == "A900 MA"
    named = set(catalogue.frame["name"].dropna())
    assert named == {"Ceres", "Pallas", "Eros", "Apophis", "Astronautica", "Bennu", "Arrokoth"}
    assert by_packed(catalogue, "PLS4847")["key"] == "4847P-L"
    assert by_packed(catalogue, "_EW0000")["key"] == "2014WA620"


def test_flags_decode_bits_not_strings(catalogue):
    apophis = by_packed(catalogue, "99942")      # flags 8802: PHA + NEO + Aten
    assert apophis["orbit_type"] == 2
    assert apophis["neo"] and apophis["pha"] and not apophis["neo_1km"]
    eros = by_packed(catalogue, "00433")         # flags 1804: 1-km NEO + NEO + Amor
    assert eros["orbit_type"] == 4 and eros["neo_1km"]
    assert by_packed(catalogue, "00001")["critical_list"]   # flags 4000
    assert by_packed(catalogue, "m6958")["orbit_type"] == 10


def test_arc_epoch_and_derived(catalogue):
    ceres = by_packed(catalogue, "00001")
    assert ceres["first_obs_year"] == 1801 and ceres["last_obs_year"] == 2026
    assert ceres["epoch_date"] == "2026-06-09"
    assert ceres["q"] == pytest.approx(2.7655526 * (1 - 0.0796923))
    assert ceres["tisserand_j"] == pytest.approx(3.31, abs=0.01)
    one_opposition = by_packed(catalogue, "J42R00H")
    assert one_opposition["arc_days"] == 10
    assert one_opposition["section"] == 2
    # text fields keep the published precision
    assert ceres["a"] == "2.7655526" and ceres["n"] == "0.21430445"


def test_short_record_is_reported_not_fatal(tmp_path, fixture_path):
    lines = fixture_path.read_text(encoding="ascii").splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("-----")) + 1
    lines.insert(start + 1, "too short")
    path = tmp_path / "broken.dat"
    path.write_text("\n".join(lines) + "\n", encoding="ascii")
    catalogue = parse_mpcorb(path)
    assert catalogue.report.failed_rows == 1
    assert catalogue.report.parsed_rows == 14


def test_missing_header_end_is_an_error(tmp_path):
    path = tmp_path / "no_header.dat"
    path.write_text("not an MPCORB file\n", encoding="ascii")
    with pytest.raises(ValueError):
        parse_mpcorb(path)
