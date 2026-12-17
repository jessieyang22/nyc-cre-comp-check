import pathlib
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "src"))
import comps  # noqa: E402


def frame(rows):
    df = pd.DataFrame(rows, columns=["bbl", "borough", "bclass", "price", "gsf", "date", "lat", "lon"])
    df["date"] = pd.to_datetime(df["date"])
    df["group"] = df["bclass"].str[0].map(comps.GROUPS)
    return comps.flag(df)


BASE = [
    # bbl, boro, class, price, gsf, date, lat, lon
    ("1", "3", "C1", 2_000_000, 5000, "2024-01-10", 40.680, -73.950),
    ("2", "3", "C1", 0, 5000, "2024-02-10", 40.681, -73.950),            # $0 deed
    ("3", "3", "C1", 10, 5000, "2024-02-11", 40.681, -73.951),           # nominal
    ("4", "3", "C2", 9_000_000, 4000, "2024-03-01", 40.682, -73.950),    # package lot
    ("5", "3", "C2", 9_000_000, 4500, "2024-03-01", 40.683, -73.950),    # package lot
    ("6", "3", "C1", 1_500_000, 0, "2024-03-05", 40.680, -73.952),       # no area
    ("1", "3", "C1", 2_000_000, 5000, "2024-01-10", 40.680, -73.950),    # exact duplicate
    ("7", "1", "C2", 9_000_000, 4000, "2024-03-01", 40.780, -73.950),    # same price/day, other boro
]


def test_flags():
    df = frame(BASE)
    assert df.loc[1, "f_no_consideration"]
    assert df.loc[2, "f_nominal"] and not df.loc[2, "f_no_consideration"]
    assert df.loc[3, "f_package"] and df.loc[4, "f_package"]
    assert not df.loc[7, "f_package"], "package match must stay inside one borough"
    assert df.loc[5, "f_no_area"]
    assert df.loc[6, "f_duplicate"] and not df.loc[0, "f_duplicate"]
    assert df["clean"].tolist() == [True, False, False, False, False, False, False, True]


def test_miles_scale():
    # one degree of latitude is about 69 miles
    assert abs(comps.miles(40.0, -74.0, np.array([41.0]), np.array([-74.0]))[0] - 69.05) < 0.01


def test_no_lookahead_and_window():
    rows = [("s", "3", "C1", 1_000_000, 5000, "2025-01-01", 40.68, -73.95)]
    for i, d in enumerate(["2024-12-01", "2024-11-01", "2024-10-01", "2025-02-01", "2022-06-01"]):
        rows.append((f"c{i}", "3", "C1", 400 * 5000 if i < 3 else 10_000 * 5000, 5000, d, 40.681, -73.95))
    df = frame(rows)
    s = df.iloc[0].to_dict()
    e = comps.estimate(s, df[df["bbl"] != "s"])
    # the post-sale comp (2025-02) and the stale one (2022) must be ignored
    assert e["n_comps"] == 3 and e["est_ppsf"] == 400


def test_size_band_and_min_comps():
    rows = [("s", "3", "C1", 1_000_000, 5000, "2025-01-01", 40.68, -73.95)]
    for i, g in enumerate([5000, 6000, 30_000, 1000]):
        rows.append((f"c{i}", "3", "C1", 300 * g, g, "2024-06-01", 40.681, -73.95))
    df = frame(rows)
    s = df.iloc[0].to_dict()
    assert comps.estimate(s, df, size_band=False)["n_comps"] == 4
    assert comps.estimate(s, df, size_band=True) is None  # only 2 within 0.5x-2x


def test_pick_comps_filters_dirty():
    df = frame(BASE)
    c = comps.pick_comps(df, 40.68, -73.95, "walk-up apartments", 5000, "2024-06-01", size_band=False)
    assert c["bbl"].tolist() == ["1"]


def test_paired_ci_brackets_gap():
    a = np.full(500, 0.3) + np.random.default_rng(1).normal(0, 0.01, 500)
    b = np.full(500, 0.2) + np.random.default_rng(2).normal(0, 0.01, 500)
    lo, hi = comps.paired_ci(a, b, n_boot=300)
    assert lo < 10 < hi
