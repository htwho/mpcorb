from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
METADATA_DIR = DATA_DIR / "metadata"
WEB_DIR = ROOT / "web"
# Counts recorded by each update: this computer's in data/metadata (not in git), the public site's
# in history/ (committed by the Publish workflow).
LOCAL_HISTORY_DIR = METADATA_DIR / "history"
HISTORY_DIR = ROOT / "history"
DEFAULT_SITE_DIR = ROOT / "site"
DEFAULT_PORT = 8765

MPCORB_URL = "https://www.minorplanetcenter.net/iau/MPCORB/MPCORB.DAT.gz"
GZIP_PATH = RAW_DIR / "MPCORB.DAT.gz"
RAW_PATH = RAW_DIR / "MPCORB.DAT"
SOURCE_STATE_PATH = METADATA_DIR / "source_state.json"

# A generic client name: no personal or project details go to outside servers.
USER_AGENT = "mpcorb-explorer/1.0"
CHUNK_SIZE = 1024 * 1024

OBJECT_SHARD_SIZE = 1000
PROVISIONAL_SHARD_SIZE = 5000
