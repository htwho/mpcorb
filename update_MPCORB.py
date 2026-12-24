#!/usr/bin/env python3
"""Download the latest MPCORB.DAT (if it changed) and rebuild the static site in site/.

Kept as a familiar entry point; it is the same as `python -m pipeline build`.
Extra options are passed through, for example:

    python update_MPCORB.py --force-download
    python update_MPCORB.py --from-local data/raw/MPCORB.DAT
"""
import sys

from pipeline.cli import main

if __name__ == "__main__":
    sys.exit(main(["build", *sys.argv[1:]]))
