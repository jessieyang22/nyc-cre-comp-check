#!/bin/sh
set -e
[ -f data/raw/sales.csv ] || python3 fetch.py
python3 src/comps.py
python3 -m pytest -q tests
python3 check_readme.py
