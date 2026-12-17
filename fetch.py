"""Pull NYC DOF Citywide Annualized Calendar Sales (2016-2025) for whole-building
commercial and multifamily classes from NYC Open Data (dataset w2pb-icbu).

Output: data/raw/sales.csv (one row per recorded lot sale, untouched values).
"""
import csv
import json
import pathlib
import subprocess
import time
import urllib.parse

ROOT = pathlib.Path(__file__).parent
OUT = ROOT / "data" / "raw" / "sales.csv"
URL = "https://data.cityofnewyork.us/resource/w2pb-icbu.json"

# Whole-building classes a CRE broker would comp. Co-op/condo unit classes are left out.
PREFIXES = ["C", "D", "E", "F", "G", "K", "O", "S"]
DROP = ["C6", "C8", "D0", "D4"]  # co-op buildings, sold as shares, not deeds
FIELDS = [
    "borough", "neighborhood", "building_class_category", "block", "lot", "bbl",
    "building_class_at_time_of", "address", "zip_code", "residential_units",
    "commercial_units", "total_units", "land_square_feet", "gross_square_feet",
    "year_built", "sale_price", "sale_date", "latitude", "longitude",
]


def where():
    pre = " OR ".join(f"starts_with(building_class_at_time_of, '{p}')" for p in PREFIXES)
    drop = " AND ".join(f"building_class_at_time_of != '{d}'" for d in DROP)
    return f"({pre}) AND {drop}"


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    rows, offset, page = [], 0, 50000
    while True:
        q = {
            "$select": ",".join(FIELDS),
            "$where": where(),
            "$order": "sale_date,bbl",
            "$limit": page,
            "$offset": offset,
        }
        url = URL + "?" + urllib.parse.urlencode(q)
        for attempt in range(4):
            try:
                out = subprocess.run(
                    ["curl", "-sSf", "--max-time", "300", "-A", "nyc-cre-comp-check/0.1", url],
                    check=True, capture_output=True).stdout
                batch = json.loads(out)
                break
            except Exception:
                if attempt == 3:
                    raise
                time.sleep(5)
        rows.extend(batch)
        print(f"offset {offset}: {len(batch)} rows")
        if len(batch) < page:
            break
        offset += page
    with OUT.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in FIELDS})
    print(f"wrote {len(rows)} rows to {OUT}")


if __name__ == "__main__":
    main()
