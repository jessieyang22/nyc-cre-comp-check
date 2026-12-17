"""Comp hygiene check for NYC whole-building sales.

1. Flag records a broker should never use as a comp (no-consideration deeds,
   nominal prices, portfolio "package" sales where every lot carries the full
   deal price, missing building area).
2. Back-test sales-comp valuations on 2023-2025 arm's-length sales: estimate each
   sale's price from the median $/gross sq ft of its nearest prior sales of the
   same asset type, under three comp rules, and score against the real price.
"""
import json
import pathlib

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "sales.csv"
RES = ROOT / "results"

GROUPS = {
    "C": "walk-up apartments", "D": "elevator apartments", "S": "mixed-use",
    "K": "retail", "O": "office", "E": "industrial", "F": "industrial", "G": "garage",
}
NOMINAL_MAX = 100_000      # deeds under $100k on a whole building are not market sales
K = 5                      # comps per estimate
LOOKBACK_DAYS = 730        # comps must close within 24 months before the subject
MAX_MILES = 1.0
MIN_COMPS = 3
SIZE_BAND = (0.5, 2.0)     # comp gross sq ft relative to subject
EVAL_START = "2023-01-01"


def num(s):
    return pd.to_numeric(s.astype(str).str.replace(",", "", regex=False), errors="coerce")


def load(path=RAW):
    df = pd.read_csv(path, dtype=str)
    out = pd.DataFrame({
        "bbl": df["bbl"],
        "borough": df["borough"],
        "bclass": df["building_class_at_time_of"].str.strip(),
        "price": num(df["sale_price"]).fillna(0),
        "gsf": num(df["gross_square_feet"]).fillna(0),
        "date": pd.to_datetime(df["sale_date"].str[:10]),
        "lat": num(df["latitude"]),
        "lon": num(df["longitude"]),
    })
    out["group"] = out["bclass"].str[0].map(GROUPS)
    return out


def flag(df):
    """Add hygiene flags. A record is clean only if none fire."""
    df = df.copy()
    df["f_duplicate"] = df.duplicated(["bbl", "date", "price"], keep="first")
    df["f_no_consideration"] = df["price"] <= 0
    df["f_nominal"] = (df["price"] > 0) & (df["price"] < NOMINAL_MAX)
    paid = df["price"] >= NOMINAL_MAX
    lots = (df[paid & ~df["f_duplicate"]].groupby(["borough", "date", "price"])["bbl"]
            .transform("nunique"))
    df["f_package"] = False
    df.loc[lots.index, "f_package"] = lots >= 2
    df["f_no_area"] = df["gsf"] <= 0
    df["f_no_geo"] = df["lat"].isna() | df["lon"].isna()
    flags = ["f_duplicate", "f_no_consideration", "f_nominal", "f_package", "f_no_area"]
    df["clean"] = ~df[flags].any(axis=1)
    df["ppsf"] = np.where(df["gsf"] > 0, df["price"] / df["gsf"].where(df["gsf"] > 0, 1), np.nan)
    return df


def miles(lat0, lon0, lat, lon):
    dy = (lat - lat0) * 69.05
    dx = (lon - lon0) * 69.05 * np.cos(np.radians(lat0))
    return np.sqrt(dx * dx + dy * dy)


def estimate(subject, pool, size_band=False):
    """Median $/sf of the K nearest prior comps; None if fewer than MIN_COMPS qualify."""
    m = (pool["date"] < subject["date"]) & \
        (pool["date"] >= pd.Timestamp(subject["date"]) - pd.Timedelta(days=LOOKBACK_DAYS)) & \
        (pool["bbl"] != subject["bbl"])
    if size_band:
        r = pool["gsf"] / subject["gsf"]
        m &= (r >= SIZE_BAND[0]) & (r <= SIZE_BAND[1])
    c = pool[m]
    if len(c) == 0:
        return None
    d = miles(subject["lat"], subject["lon"], c["lat"].to_numpy(), c["lon"].to_numpy())
    keep = d <= MAX_MILES
    if keep.sum() < MIN_COMPS:
        return None
    idx = np.argsort(d[keep])[:K]
    cc = c[keep].iloc[idx]
    return {
        "est_ppsf": float(np.median(cc["ppsf"])),
        "n_comps": int(len(cc)),
        "dirty_in_set": int((~cc["clean"]).sum()),
        "package_in_set": int(cc["f_package"].sum()),
    }


RULES = {
    # name: (pool filter, size band)
    "raw_nearest": ("raw", False),       # every paid record with area, as the DOF file comes
    "clean_nearest": ("clean", False),   # hygiene flags removed
    "clean_size_band": ("clean", True),  # plus 0.5x-2x building size
}


def ape(est, actual):
    return abs(est - actual) / actual


def backtest(df):
    base = df[(df["price"] > 0) & (df["gsf"] > 0) & ~df["f_no_geo"] & ~df["f_duplicate"]
              & df["group"].notna()]
    subjects = base[base["clean"] & (base["date"] >= EVAL_START)]
    rows = []
    for g, subs in subjects.groupby("group"):
        pools = {"raw": base[base["group"] == g], "clean": base[(base["group"] == g) & base["clean"]]}
        for s in subs.to_dict("records"):
            rec = {"bbl": s["bbl"], "group": g, "date": s["date"].date().isoformat(),
                   "price": s["price"], "gsf": s["gsf"]}
            for name, (pool, band) in RULES.items():
                e = estimate(s, pools[pool], size_band=band)
                if e is None:
                    rec[f"{name}_ape"] = np.nan
                    continue
                rec[f"{name}_ape"] = ape(e["est_ppsf"] * s["gsf"], s["price"])
                rec[f"{name}_dirty"] = e["dirty_in_set"]
                rec[f"{name}_package"] = e["package_in_set"]
            rows.append(rec)
    return pd.DataFrame(rows)


def score(bt, cols=RULES):
    """Score every rule on the same subjects: those all rules could value."""
    apes = bt[[f"{c}_ape" for c in cols]]
    both = bt[apes.notna().all(axis=1)]
    out = {"n_scored": int(len(both))}
    for c in cols:
        a = both[f"{c}_ape"]
        out[c] = {
            "median_ape_pct": round(100 * float(a.median()), 1),
            "within_20_pct": round(100 * float((a <= 0.2).mean()), 1),
            "over_100_pct": round(100 * float((a > 1.0).mean()), 1),
        }
    return out, both


def paired_ci(a, b, n_boot=2000, seed=0):
    """95% bootstrap CI (percentage points) for median APE of a minus median APE of b."""
    rng = np.random.default_rng(seed)
    a, b = np.asarray(a), np.asarray(b)
    idx = rng.integers(0, len(a), size=(n_boot, len(a)))
    gaps = 100 * (np.median(a[idx], axis=1) - np.median(b[idx], axis=1))
    return [round(float(np.percentile(gaps, 2.5)), 1), round(float(np.percentile(gaps, 97.5)), 1)]


def pick_comps(df, lat, lon, group, gsf, date, k=K, size_band=True):
    """Comp set for a new subject from flagged data: clean, same asset type, prior 24 months,
    within MAX_MILES, optional size band. Returns the comps nearest first."""
    date = pd.Timestamp(date)
    c = df[df["clean"] & (df["group"] == group) & ~df["f_no_geo"]
           & (df["date"] < date) & (df["date"] >= date - pd.Timedelta(days=LOOKBACK_DAYS))].copy()
    if size_band:
        r = c["gsf"] / gsf
        c = c[(r >= SIZE_BAND[0]) & (r <= SIZE_BAND[1])]
    c["miles"] = miles(lat, lon, c["lat"].to_numpy(), c["lon"].to_numpy())
    return c[c["miles"] <= MAX_MILES].nsmallest(k, "miles")


def main():
    RES.mkdir(exist_ok=True)
    df = flag(load())
    n = len(df)
    hyg = {
        "records": n,
        "years": f"{df['date'].min().year}-{df['date'].max().year}",
        "clean": int(df["clean"].sum()),
        "clean_pct": round(100 * df["clean"].mean(), 1),
    }
    for f in ["f_duplicate", "f_no_consideration", "f_nominal", "f_package", "f_no_area"]:
        hyg[f] = int(df[f].sum())
        hyg[f + "_pct"] = round(100 * df[f].mean(), 1)
    paid = df[(df["price"] >= NOMINAL_MAX) & ~df["f_duplicate"]]
    hyg["paid_records"] = int(len(paid))
    hyg["package_share_of_paid_pct"] = round(100 * paid["f_package"].mean(), 1)
    # dollar view: package lots each repeat the whole deal price
    pk = paid[paid["f_package"]]
    deals = pk.groupby(["borough", "date", "price"]).agg(lots=("bbl", "nunique")).reset_index()
    hyg["package_deals"] = int(len(deals))
    hyg["package_median_lots"] = int(deals["lots"].median())
    hyg["package_max_lots"] = int(deals["lots"].max())
    paid_dollars = float(paid["price"].sum())
    true_dollars = float(paid.loc[~paid["f_package"], "price"].sum() + deals["price"].sum())
    hyg["paid_dollars_bn"] = round(paid_dollars / 1e9, 1)
    hyg["deduped_dollars_bn"] = round(true_dollars / 1e9, 1)
    hyg["dollar_overstatement_pct"] = round(100 * (paid_dollars / true_dollars - 1), 1)
    pp = paid[paid["gsf"] > 0]
    hyg["median_ppsf_package"] = int(round(pp.loc[pp["f_package"], "ppsf"].median()))
    hyg["median_ppsf_single"] = int(round(pp.loc[~pp["f_package"], "ppsf"].median()))

    by_group = (df.groupby("group")
                .agg(records=("clean", "size"), clean_pct=("clean", "mean"),
                     package_pct=("f_package", "mean"))
                .assign(clean_pct=lambda x: (100 * x.clean_pct).round(1),
                        package_pct=lambda x: (100 * x.package_pct).round(1)))
    by_group.to_csv(RES / "hygiene_by_group.csv")

    bt = backtest(df)
    bt.to_csv(RES / "backtest.csv", index=False)
    overall, both = score(bt)
    groups = {}
    for g, sub in bt.groupby("group"):
        s, _ = score(sub)
        groups[g] = s
    raw_dirty = both["raw_nearest_dirty"] > 0
    contam = {
        "raw_sets_with_flagged_comp_pct": round(100 * float(raw_dirty.mean()), 1),
        "raw_sets_with_package_comp_pct": round(100 * float((both["raw_nearest_package"] > 0).mean()), 1),
        "median_ape_raw_when_contaminated_pct": round(100 * float(both.loc[raw_dirty, "raw_nearest_ape"].median()), 1),
        "median_ape_clean_same_subjects_pct": round(100 * float(both.loc[raw_dirty, "clean_nearest_ape"].median()), 1),
        "n_contaminated": int(raw_dirty.sum()),
    }
    contam["paired_gap_ci95_pts"] = paired_ci(both["raw_nearest_ape"], both["clean_size_band_ape"])
    subjects_total = int(len(bt))
    coverage = {
        "subjects": subjects_total,
        **{f"{c}_valued_pct": round(100 * float(bt[f"{c}_ape"].notna().mean()), 1) for c in RULES},
    }
    summary = {"hygiene": hyg, "backtest": overall, "contamination": contam,
               "coverage": coverage, "by_group": groups,
               "params": {"k": K, "lookback_days": LOOKBACK_DAYS, "max_miles": MAX_MILES,
                          "min_comps": MIN_COMPS, "size_band": list(SIZE_BAND),
                          "nominal_max": NOMINAL_MAX, "eval_start": EVAL_START}}
    (RES / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
