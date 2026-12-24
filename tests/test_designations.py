import pytest

from pipeline import designations as d


@pytest.mark.parametrize("packed, number", [
    ("00001", 1), ("00433", 433), ("99999", 99999), ("A0000", 100000), ("A1955", 101955),
    ("m6958", 486958), ("z9999", 619999), ("~0000", 620000), ("~19mA", 895910),
])
def test_number_round_trip(packed, number):
    assert d.unpack_number(packed) == number
    assert d.pack_number(number) == packed


@pytest.mark.parametrize("packed", ["", "0001", "K13RJ4Y", "A00x0", "~00-0"])
def test_not_a_packed_number(packed):
    assert d.unpack_number(packed) is None


@pytest.mark.parametrize("packed, readable", [
    ("J79X00B", "1979 XB"), ("J60S01B", "1960 SB1"), ("K08RI4F", "2008 RF184"),
    ("K13RJ4Y", "2013 RY194"), ("K26D18M", "2026 DM18"),
    ("_EW0000", "2014 WA620"), ("_EW0001", "2014 WB620"),
    ("PLS4847", "4847 P-L"), ("T2S3138", "3138 T-2"),
])
def test_provisional_round_trip(packed, readable):
    assert d.unpack_provisional(packed) == readable
    assert d.pack_provisional(readable) == packed


def test_is_provisional_covers_old_style_and_surveys():
    for text in ("2013 RY194", "1979 XB", "4847 P-L", "A900 MA"):
        assert d.is_provisional(text)
    for text in ("Ceres", "A'Hearn", "`Akepa", "Wilson-Harrington"):
        assert not d.is_provisional(text)


def test_key_and_dates():
    assert d.designation_key(" 2013  ry194 ") == "2013RY194"
    assert d.unpack_date("K2669") == "2026-06-09"
    assert d.unpack_date("J4299") == "1942-09-09"
    assert d.unpack_date("K26D9") is None
