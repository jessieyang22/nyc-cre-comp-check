"""Pull a clean sale-comp set for one NYC building from the DOF sales file.

Example:
  python3 comp_set.py --lat 40.6872 --lon -73.9418 --type "walk-up apartments" \
      --gsf 6000 --date 2025-06-01
"""
import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent / "src"))
import comps  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lat", type=float, required=True)
    ap.add_argument("--lon", type=float, required=True)
    ap.add_argument("--type", required=True, choices=sorted(set(comps.GROUPS.values())))
    ap.add_argument("--gsf", type=float, required=True, help="subject gross sq ft")
    ap.add_argument("--date", required=True, help="valuation date, YYYY-MM-DD")
    ap.add_argument("--k", type=int, default=comps.K)
    a = ap.parse_args()
    df = comps.flag(comps.load())
    c = comps.pick_comps(df, a.lat, a.lon, a.type, a.gsf, a.date, k=a.k)
    if len(c) < comps.MIN_COMPS:
        print(f"only {len(c)} clean comps within {comps.MAX_MILES} mi, widen the search")
    cols = ["bbl", "bclass", "date", "price", "gsf", "ppsf", "miles"]
    print(c[cols].assign(date=c["date"].dt.date, ppsf=c["ppsf"].round(0),
                         miles=c["miles"].round(2)).to_string(index=False))
    if len(c):
        med = c["ppsf"].median()
        print(f"\nmedian ${med:,.0f}/sf -> indicated value ${med * a.gsf:,.0f}")


if __name__ == "__main__":
    main()
