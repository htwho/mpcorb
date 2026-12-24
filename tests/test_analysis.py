import pandas as pd
import pytest

from mpc_asteroid_explorer.services.analysis import Query, filter_asteroids, page
from mpc_asteroid_explorer.services.parser import add_derived_columns


@pytest.fixture
def frame():
    return add_derived_columns(pd.DataFrame([
        {"designation": "00001", "name": "(1) Ceres", "a": 2.0, "e": .1, "i": 10,
         "flag": "0008", "H": 3.0, "G": .15, "nobs": 4, "nopp": 2, "M": 1, "peri": 2,
         "node": 3, "n": .2, "rms": .3, "last_observation": "20260101", "is_numbered": True},
        {"designation": "K24A00A", "name": None, "a": 5.0, "e": .2, "i": 20,
         "flag": "0009", "H": 10., "G": .15, "nobs": 8, "nopp": 3, "M": 1, "peri": 2,
         "node": 3, "n": .1, "rms": .4, "last_observation": "20250101", "is_numbered": False},
    ]))


def test_derived_columns(frame):
    assert frame.iloc[0]["q"] == pytest.approx(1.8)
    assert frame.iloc[0]["Q"] == pytest.approx(2.2)
    assert frame.iloc[0]["orbital_period_year"] == pytest.approx(2 ** 1.5)


def test_search_numeric_and_class_filters(frame):
    assert len(filter_asteroids(frame, Query(search="ceres"))) == 1
    assert len(filter_asteroids(frame, Query(search="K24A"))) == 1
    assert len(filter_asteroids(frame, Query(a_min=4))) == 1
    assert len(filter_asteroids(frame, Query(orbit_class="Hilda"))) == 1
    assert len(filter_asteroids(frame, Query(object_scope="Unnumbered"))) == 1
    assert filter_asteroids(frame, Query(a_min=99)).empty


def test_pagination_sorting(frame):
    result, total = page(frame, 1, 1, "a", ascending=False)
    assert total == 2
    assert result.iloc[0]["a"] == 5
