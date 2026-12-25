# MPCORB Explorer

A website for browsing every orbit in the Minor Planet Center's
[MPCORB](https://www.minorplanetcenter.net/iau/MPCORB.html) catalogue: about 1.6 million minor
planets, from Ceres to objects found last month.

**Open the site: <https://htwho.github.io/mpcorb/>**

![Overview page: catalogue counts, orbit types and orbit quality](docs/images/overview.png)

## What you can see

**Overview.** How many objects the catalogue holds (numbered, unnumbered, named, near-Earth,
potentially hazardous) and how that changed since the previous update, counts by orbit type,
orbit quality (the uncertainty parameter U) and the flags the MPC sets.

**A page for every object.** Search by number, name or designation, such as `433`, `Eros` or
`2013 RY194`. Each page lists the orbital elements and derived values (perihelion and aphelion
distance, period, Tisserand parameter, perihelion dates), draws the orbit among the planets, and
links to the same object at the MPC, JPL and AstDyS-2.

![Object page for (433) Eros: orbital elements and an orbit diagram](docs/images/object.png)

**a–e–i plots.** Where every object sits by semimajor axis, eccentricity and inclination. Filter
by orbit type, catalogue section, near-Earth or hazardous, brightness (H) and orbit quality (U),
and drag to zoom in. Where few objects are in view, each one is a point you can click. Planets,
resonances with Jupiter and Neptune, and perihelion lines are marked. You can mark any object
to see where it lies, and download the objects in view as CSV.

![a–e–i plots of the inner solar system, coloured by the number of objects per cell](docs/images/aei-plots.png)

**About the data.** The source, the header of the MPC's file, the checks each update must pass,
and the size and checksum of every data file.

## How the data is updated

Updates are run by hand, not on a schedule. Each one downloads the MPC's current `MPCORB.DAT`,
parses all records and checks them, for example that no numbered object disappeared and that
Ceres's orbit is where it should be. If any check fails, the site already online stays as it
is. The page header shows the date of the MPC file the site was built from.

Each published update also saves all records as a Parquet file in this repository's
[Releases](https://github.com/htwho/mpcorb/releases).

## Run it on your computer

You need Python 3.12 or newer and about 2 GB of free memory:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pipeline serve --open
```

This opens the site at <http://127.0.0.1:8765/>. On a copy served this way, the Overview page
has a **Download latest data** button. It says whether the MPC has a newer file, then downloads it
(about 96 MB), rebuilds the site and shows each step as it goes; an update takes a minute or two.
The first time, the same button builds the site from scratch.

## For developers

### Commands

| Command | What it does |
| --- | --- |
| `python -m pipeline serve` | Serve the site with the update button (`--port`, `--open`) |
| `python -m pipeline build` | Download the MPC file if it changed, then build `site/` |
| `python -m pipeline build --from-local data/raw/MPCORB.DAT` | Build from a file on disk |
| `python -m pipeline build --force-download` | Download even if the MPC reports no change |
| `python -m pipeline check` | Report whether the MPC file differs from the last recorded update |
| `python -m pytest` and `npm test` | Run the Python and JavaScript tests |

### Publishing

[`.github/workflows/publish.yml`](.github/workflows/publish.yml) runs from **Actions → Publish →
Run workflow**. It stops if the MPC file has not changed (tick **force** to rebuild anyway);
otherwise it builds and checks the site, deploys it to GitHub Pages, commits the update's counts
to `history/` and creates the `data-YYYY-MM-DD` release. To set it up on a new repository, set
**Settings → Pages → Source** to **GitHub Actions** and run the workflow once.

### Layout

```
pipeline/   download, parse, check and build (Python); serve.py is the local server
web/        pages, CSS and JavaScript, copied into the site as they are (Plotly.js from a CDN)
tests/      pytest and Node tests, with a 14-record MPCORB fixture
history/    counts of each published update, committed by the workflow
data/       downloads and local update history (not committed)
site/       build output (not committed): object files, search indexes and
            data/elements/, the compact table of every orbit that the a–e–i plots load
```

The design notes, in Traditional Chinese, are in
[docs/static-site-design.zh-TW.md](docs/static-site-design.zh-TW.md). The first commit holds the
earlier Reflex app that this site replaced.

## Sources and limitations

- Orbit data: Minor Planet Center, MPCORB.DAT. Field meanings follow the MPC's
  [orbit format](https://www.minorplanetcenter.net/iau/info/MPOrbitFormat.html).
- Orbit types come from the MPC's flags. The MPC notes that they are based on cuts in osculating
  elements and are not 100% reliable.
- MPCORB gives a numbered object either its name or its provisional designation, so a named
  object cannot be found by its old provisional designation.
- Planet positions are computed from approximate mean elements (Standish, JPL), for
  illustration. Resonance locations use a = a_planet × (P/P_planet)^(2/3).
