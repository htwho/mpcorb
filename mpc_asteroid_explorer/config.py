from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
METADATA_DIR = DATA_DIR / "metadata"
GZIP_PATH = RAW_DIR / "MPCORB.DAT.gz"
RAW_PATH = RAW_DIR / "MPCORB.DAT"
PARQUET_PATH = PROCESSED_DIR / "mpcorb.parquet"
METADATA_PATH = METADATA_DIR / "dataset_info.json"
LOG_PATH = METADATA_DIR / "mpc_explorer.log"
EXPORT_DIR = ROOT / "assets" / "exports"
MPCORB_URL = "https://www.minorplanetcenter.net/iau/MPCORB/MPCORB.DAT.gz"
CHUNK_SIZE = 1024 * 1024
DEFAULT_PLOT_LIMIT = 20_000
FLAG_CLASSES = {"0008": "Hilda", "0009": "Jupiter Trojan"}

for directory in (RAW_DIR, PROCESSED_DIR, METADATA_DIR, EXPORT_DIR):
    directory.mkdir(parents=True, exist_ok=True)
