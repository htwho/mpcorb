# MPC Asteroid Explorer

MPC Asteroid Explorer is a Python/Reflex research application for downloading, parsing,
searching, filtering, and visualizing the Minor Planet Center's MPCORB orbit catalogue.
It preserves the packed designation and original four-character flag, recognizes
`0008` as Hilda and `0009` as Jupiter Trojan, and marks questionable orbital solutions
without silently discarding them.

## Features

- Streaming HTTP download into `.part` files, gzip validation, and atomic replacement.
- Tolerant fixed-width parser for numbered and unnumbered records.
- Parquet cache with metadata and backend-only DataFrame storage.
- Dashboard metrics, server-side filtering/pagination, object details, CSV export.
- Plotly scatter/density views with deterministic sampling capped at 20,000 points.
- Background download, parsing, and cache-building events with an update lock.

## Installation

Python 3.11–3.13 is recommended. Create an environment on macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Windows PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Initialize frontend dependencies if this is the first run, then start the app:

```bash
reflex init
reflex run
```

Open `http://localhost:3000`. On the Data Management page, use **Reparse Local
File** when `data/raw/MPCORB.DAT` exists, or **Download Latest Data** to retrieve
the current catalogue.

## Data layout and update safety

Raw data is stored under `data/raw`, the active cache under `data/processed`, and
metadata/logs under `data/metadata`. The source is:
`https://www.minorplanetcenter.net/iau/MPCORB/MPCORB.DAT.gz`.

Downloads and decompression first write sibling `.part` files. A new Parquet file
also replaces the previous cache only after successful parsing and writing, so an
interrupted update leaves the earlier dataset available. Only one update job runs
at a time. The legacy `update_MPCORB.py` is retained for reference and is not used.

## Tests

```bash
pytest
```

Tests use synthetic MPCORB records and mocked HTTP responses; they never download
the full catalogue.

## Troubleshooting and performance

- If `pyarrow` cannot install on a brand-new Python release, use Python 3.11–3.13.
- A corrupt cache can be replaced with **Reparse Local File**; full tracebacks are
  written to `data/metadata/mpc_explorer.log`.
- MPCORB is hundreds of MB and its Parquet build can take several minutes. The UI
  uses backend pagination and sends only the current page or a bounded plot sample.
- Ensure sufficient disk space for the compressed file, expanded DAT, temporary
  Parquet, and active Parquet simultaneously.
- Remote update headers are advisory and may be absent; a forced download remains
  available.

## Scientific scope

`q`, `Q`, and approximate period are derived from published osculating elements
using `q=a(1-e)`, `Q=a(1+e)`, and `P≈a^(3/2)` in AU/years. Class labels only decode
the two specified MPC flags; they do not claim taxonomy, diameter, dynamical family,
or other physical properties. Consult MPC documentation and current orbital
solutions before using results for observation planning or safety-critical work.
