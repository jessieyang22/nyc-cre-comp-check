"""Fail if any headline number in README.md does not match results/summary.json."""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).parent
s = json.loads((ROOT / "results" / "summary.json").read_text())
readme = (ROOT / "README.md").read_text()
h, b, c, cov = s["hygiene"], s["backtest"], s["contamination"], s["coverage"]
g = s["by_group"]

expected = {
    "records": f"{h['records']:,} recorded sales",
    "years": h["years"],
    "clean pct": f"{h['clean_pct']}% are usable",
    "no consideration pct": f"{h['f_no_consideration_pct']}% are $0 deeds",
    "nominal pct": f"{h['f_nominal_pct']}%",
    "duplicate pct": f"{h['f_duplicate_pct']}%",
    "no area pct": f"{h['f_no_area_pct']}%",
    "paid records": f"{h['paid_records']:,} paid records",
    "package share": f"{h['package_share_of_paid_pct']}% of paid records",
    "package deals": f"{h['package_deals']:,} portfolio deals",
    "package max lots": f"{h['package_max_lots']} lots",
    "paid dollars": f"${h['paid_dollars_bn']}B",
    "deduped dollars": f"${h['deduped_dollars_bn']}B",
    "overstatement": f"{h['dollar_overstatement_pct']}%",
    "ppsf package": f"${h['median_ppsf_package']}/sf",
    "ppsf single": f"${h['median_ppsf_single']}/sf",
    "n scored": f"{b['n_scored']:,} sales",
    "raw mape": f"{b['raw_nearest']['median_ape_pct']}%",
    "clean mape": f"{b['clean_nearest']['median_ape_pct']}%",
    "band mape": f"{b['clean_size_band']['median_ape_pct']}%",
    "raw within20": f"{b['raw_nearest']['within_20_pct']}%",
    "band within20": f"{b['clean_size_band']['within_20_pct']}%",
    "raw over100": f"{b['raw_nearest']['over_100_pct']}%",
    "band over100": f"{b['clean_size_band']['over_100_pct']}%",
    "contaminated sets": f"{c['raw_sets_with_flagged_comp_pct']}%",
    "package sets": f"{c['raw_sets_with_package_comp_pct']}%",
    "contaminated raw": f"{c['median_ape_raw_when_contaminated_pct']}%",
    "contaminated clean": f"{c['median_ape_clean_same_subjects_pct']}%",
    "ci": f"{c['paired_gap_ci95_pts'][0]} to {c['paired_gap_ci95_pts'][1]} points",
    "subjects": f"{cov['subjects']:,}",
    "band coverage": f"{cov['clean_size_band_valued_pct']}%",
    "walkup band": f"{g['walk-up apartments']['clean_size_band']['median_ape_pct']}%",
    "elevator band": f"{g['elevator apartments']['clean_size_band']['median_ape_pct']}%",
    "office raw": f"{g['office']['raw_nearest']['median_ape_pct']}%",
    "office band": f"{g['office']['clean_size_band']['median_ape_pct']}%",
}
missing = {k: v for k, v in expected.items() if v not in readme}
for k, v in expected.items():
    print(f"{'OK  ' if k not in missing else 'MISS'} {k}: {v}")
if missing:
    print(f"FAIL: {len(missing)} README numbers do not match results/summary.json")
    sys.exit(1)
print(f"PASS: all {len(expected)} README headline numbers match results/summary.json")
