import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

FIXTURE = ROOT / "tests" / "fixtures" / "mini_mpcorb.dat"


@pytest.fixture
def fixture_path() -> Path:
    """Nine numbered, four unnumbered and one one-opposition record copied from MPCORB.DAT."""
    return FIXTURE


@pytest.fixture
def catalogue(fixture_path):
    from pipeline.parse import parse_mpcorb
    return parse_mpcorb(fixture_path)
