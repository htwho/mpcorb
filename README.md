# MPCORB Explorer

A static website for the Minor Planet Center's [MPCORB](https://www.minorplanetcenter.net/iau/MPCORB.html)
orbit catalogue. The data is updated by hand: with a **Download latest data** button on a copy
running on your own computer, or, for the public copy at <https://htwho.github.io/mpcorb/>, by
running a GitHub Actions workflow.

- **Overview**: counts by section, orbit type and MPC flag, orbit quality (U), and counts at each update.
- **Object pages** (`object.html?id=433`, `?id=2013RY194`, `?id=Eros`): elements, derived
  quantities (q, Q, P, T_J, perihelion dates), orbit quality, decoded flags, an orbit diagram with
  the planets, and links to the MPC, JPL and AstDyS-2.
- **a–e–i plots** (`structure.html`): semimajor axis against eccentricity and inclination for
  every object, filtered by orbit type, catalogue section, MPC flag, absolute magnitude H and orbit
  quality U. Dense regions are drawn as counts per cell, recounted at each zoom; with 4,000 or fewer
  objects in view each one is a point you can hover and click. Planets, Jupiter and Neptune
  resonances and perihelion lines are marked; any object can be marked (`structure.html?mark=433`);
  the objects in view download as CSV.
- **About the data**: source, the MPC header (reproduced as the MPC asks), build checks and file checksums.

Sister site: [Asteroid Family Explorer](https://htwho.github.io/asteroid-family-3d/).
Design plan (Traditional Chinese): [docs/static-site-design.zh-TW.md](docs/static-site-design.zh-TW.md).

## Run it on your computer

Python 3.12 or newer:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt

python -m pipeline serve --open
```

This serves the site at <http://127.0.0.1:8765/>. On the overview page, the **Data update** panel
says whether the MPC has a newer file than the one this copy was built from. **Download latest
data** then:

1. downloads `MPCORB.DAT.gz` (about 96 MB) into `data/raw/`, only if the MPC's file has changed;
2. parses all records and runs the build checks (`pipeline/validate.py`);
3. writes the new site, replacing the old one only if every check passed;
4. records the update's counts in `data/metadata/history/`, so the next update can show what changed.

The panel shows each step and the download's progress. A download can be cancelled; the previous
data stays in place. An update takes a minute or two and about 2 GB of memory, in a separate
process that ends with the update. On a fresh copy with no data yet, the same button builds the
site for the first time.

The panel appears only on pages served by `pipeline serve`. The server listens on 127.0.0.1 only,
and starts updates only for requests from its own pages, so other websites cannot trigger one.

### Commands

| Command | What it does |
| --- | --- |
| `python -m pipeline serve` | Serve the site with the update button (`--port` to change 8765, `--open` to open a browser) |
| `python -m pipeline build` | Update from the command line: download if changed, then build `site/` |
| `python -m pipeline build --from-local data/raw/MPCORB.DAT` | Build from a file already on disk, no download |
| `python -m pipeline build --force-download` | Download even if the MPC reports the file unchanged |
| `python -m pipeline build --record-history` | Also record the counts in `data/metadata/history/` (the button always does) |
| `python -m pipeline check` | Report whether the MPC file differs from the last recorded update |

`python update_MPCORB.py` does the same as `python -m pipeline build`. Each update is named after
the date of the MPC file it used, so rebuilding the same file replaces its entry. Downloads go to
`data/raw/` and are never committed.

## Publishing the public site

[`.github/workflows/publish.yml`](.github/workflows/publish.yml) runs only when started by hand,
from **Actions → Publish → Run workflow**:

1. `pipeline check` compares the MPC file's ETag and Last-Modified with the last entry in `history/`,
   and stops if nothing changed (tick **force** to rebuild anyway).
2. `pipeline build` downloads, parses and checks the file. If any check fails the job stops, and
   GitHub Pages keeps serving the site already online.
3. The site is deployed to GitHub Pages.
4. The counts are committed to `history/`, which the next run compares against.
5. All records are archived as a Parquet file in a `data-YYYY-MM-DD` GitHub Release.

The public site and a copy on your computer are updated separately, each with its own history.

### First-time setup on GitHub

1. Create the repository `htwho/mpcorb` and push `main`.
2. In **Settings → Pages**, set **Source** to **GitHub Actions**.
3. Run **Actions → Publish → Run workflow**.

## Data layout

```
pipeline/    download, parse, validate and build; serve.py is the local server (Python)
web/         static pages, CSS and JavaScript copied into the site (no build step; Plotly.js from a CDN)
tests/       pytest suite and Node tests (tests/js), with a 14-record MPCORB fixture
history/     counts of each public update, one JSON file per MPC file date (committed by the workflow)
data/        downloads (raw/) and this computer's update history (metadata/history/), not committed
site/        build output, not committed
  data/summary.json, history.json, manifest.json, mpcorb-header.txt
  data/objects/n/NNNN.tsv.gz       numbered objects, 1,000 numbers per file
  data/objects/u/NNNN.tsv.gz       unnumbered objects sorted by designation, with index.json
  data/search/names.json           names → numbers
  data/search/provisional/…        provisional designations of numbered objects → numbers
  data/elements/elements.bin.gz    a, e, i, H, U, orbit type, flags and section of every object
  data/elements/keys.txt.gz        designations of the unnumbered objects, in the same order
  data/elements/index.json         how elements.bin.gz is laid out
```

Object files keep the MPC's published text for every field, so no precision is lost. They are
gzip-compressed and decompressed in the browser with `DecompressionStream`.

The a–e–i plots load `elements.bin.gz` (about 12 MB) whole and filter it in the browser. It stores
each column as little-endian byte planes, which gzip packs smaller: a as float32, e and i as
16-bit steps (0.00002 and 0.003°), H in hundredths of a magnitude. Rows run in the order of the
object files: numbered objects by number, then the others by designation.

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
- Planet positions in the orbit diagram, and the planets in the a–e–i plots, use Standish's
  approximate mean elements, for illustration. Resonance locations are a = a_planet × (P/P_planet)^(2/3).

The earlier Reflex app (`mpc_asteroid_explorer/`) was retired in favour of this static site; it is
preserved in the first commit of this repository.
