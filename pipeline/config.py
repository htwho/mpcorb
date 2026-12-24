from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
METADATA_DIR = DATA_DIR / "metadata"
WEB_DIR = ROOT / "web"
HISTORY_DIR = ROOT / "history"
DEFAULT_SITE_DIR = ROOT / "site"

MPCORB_URL = "https://www.minorplanetcenter.net/iau/MPCORB/MPCORB.DAT.gz"
GZIP_PATH = RAW_DIR / "MPCORB.DAT.gz"
RAW_PATH = RAW_DIR / "MPCORB.DAT"
SOURCE_STATE_PATH = METADATA_DIR / "source_state.json"

# A generic client name: no personal or project details go to outside servers.
USER_AGENT = "mpcorb-weekly-build/1.0"
CHUNK_SIZE = 1024 * 1024

OBJECT_SHARD_SIZE = 1000
PROVISIONAL_SHARD_SIZE = 5000
