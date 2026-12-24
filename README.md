# MPCORB Explorer

A static website for the Minor Planet Center's [MPCORB](https://www.minorplanetcenter.net/iau/MPCORB.html)
orbit catalogue, rebuilt every week by GitHub Actions and served by GitHub Pages at
<https://htwho.github.io/mpcorb/>.

- **Overview**: counts by section, orbit type and MPC flag, orbit quality (U), and weekly trends.
- **Object pages** (`object.html?id=433`, `?id=2013RY194`, `?id=Eros`): elements, derived
  quantities (q, Q, P, T_J, perihelion dates), orbit quality, decoded flags, an orbit diagram with
  the planets, and links to the MPC, JPL and AstDyS-2.
- **About the data**: source, the MPC header (reproduced as the MPC asks), build checks and file checksums.

Sister site: [Asteroid Family Explorer](https://htwho.github.io/asteroid-family-3d/).
Design plan (Traditional Chinese): [docs/static-site-design.zh-TW.md](docs/static-site-design.zh-TW.md).

## Build locally

Python 3.12 or newer:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt

python -m pipeline build          # download MPCORB.DAT.gz if it changed, then build site/
python3 -m http.server -d site 8000
```

Open <http://localhost:8000/>. `python update_MPCORB.py` does the same as `python -m pipeline build`.

Useful options:

| Command | What it does |
| --- | --- |
| `python -m pipeline build --from-local data/raw/MPCORB.DAT` | Build from a file already on disk, no download |
| `python -m pipeline build --force-download` | Download even if the MPC reports the file unchanged |
| `python -m pipeline build --record-history` | Also write `history/<date>.json` (the weekly workflow does this) |
| `python -m pipeline check` | Report whether the MPC file differs from the last recorded build |

A build parses 1.6 million records in about 8 seconds and writes the site in about 20 more; it needs
about 2 GB of memory. Downloads go to `data/raw/` and are never committed.

## How the weekly update works

[`.github/workflows/weekly.yml`](.github/workflows/weekly.yml) runs every Sunday at 15:23 UTC:

1. `pipeline check` compares the MPC file's ETag and Last-Modified with the last entry in `history/`,
   and stops if nothing changed.
2. `pipeline build` downloads the file into `.part` files, checks the gzip archive, parses all
   records and runs the validation gates (see `pipeline/validate.py`). If any gate fails the job
   stops, and GitHub Pages keeps serving the previous week's site.
3. The site is deployed to GitHub Pages.
4. The week's counts are committed to `history/`. The commit also keeps the repository active, so
   GitHub does not disable the schedule after 60 days without activity.
5. All records are archived as a Parquet file in a `data-YYYY-MM-DD` GitHub Release.

### First-time setup on GitHub

1. Create the repository `htwho/mpcorb` and push `main`.
2. In **Settings → Pages**, set **Source** to **GitHub Actions**.
3. Run **Actions → Weekly build → Run workflow** once, instead of waiting for Sunday.

## Data layout

```
pipeline/    download, parse, validate and build (Python)
web/         static pages, CSS and JavaScript copied into the site (no build step; Plotly.js from a CDN)
tests/       pytest suite and Node tests (tests/js), with a 14-record MPCORB fixture
history/     one JSON file of counts per weekly build (committed by the workflow)
site/        build output, not committed
  data/summary.json, history.json, manifest.json, mpcorb-header.txt
  data/objects/n/NNNN.tsv.gz       numbered objects, 1,000 numbers per file
  data/objects/u/NNNN.tsv.gz       unnumbered objects sorted by designation, with index.json
  data/search/names.json           names → numbers
  data/search/provisional/…        provisional designations of numbered objects → numbers
```

Object files keep the MPC's published text for every field, so no precision is lost. They are
gzip-compressed and decompressed in the browser with `DecompressionStream`.

## Tests

```bash
python -m pytest
npm test
```

## Sources and limitations

- Orbit data: Minor Planet Center, MPCORB.DAT. Field meanings follow the MPC's
  [orbit format](https://www.minorplanetcenter.net/iau/info/MPOrbitFormat.html).
- Orbit types come from the MPC's flags, which the MPC notes are based on cuts in osculating
  elements and are not 100% reliable.
- MPCORB gives a numbered object either its name or its provisional designation, so named objects
  cannot be found by their old provisional designation.
- Planet positions in the orbit diagram use Standish's approximate mean elements, for illustration.

The earlier Reflex app (`mpc_asteroid_explorer/`) was retired in favour of this static site; it is
preserved in the first commit of this repository.
