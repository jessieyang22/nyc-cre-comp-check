# nyc-cre-comp-check

How much does comp hygiene matter when you value NYC buildings off the city's public sales file? This repo flags the records a broker should never comp, then back-tests sale-comp valuations on real 2023 to 2025 closings to put a number on it.

## Why this exists

[Henry](https://www.henry.ai) (YC S24, New York) builds AI tools for commercial real estate brokers, lenders, and investors. Its product makes offering memoranda, BOVs, underwriting models, and rent and sale comps from a firm's closed deals plus outside sources, including government data ([henry.ai](https://www.henry.ai), [YC profile](https://www.ycombinator.com/companies/henry-2)). Henry raised a $16.5M Series A led by FirstMark in June 2026 ([citybiz](https://www.citybiz.co/article/880920/henry-ai-raises-16-5-million-series-a-launches-cre-deal-management-platform/), [FirstMark](https://firstmark.com/story/from-busywork-to-business-why-we-led-henrys-series-a/)).

In NYC the main public sale-comp source is the Department of Finance sales file. It records every deed, so it mixes market sales with $0 transfers, nominal deeds, and portfolio deals where each lot carries the whole deal price. Any tool that turns that file into a comp page has to clean it first. This repo measures how much that cleaning is worth.

## Data

- NYC DOF Citywide Annualized Calendar Sales Update, NYC Open Data dataset [w2pb-icbu](https://data.cityofnewyork.us/City-Government/NYC-Citywide-Annualized-Calendar-Sales-Update/w2pb-icbu), 2016-2025, public under the [NYC Open Data terms](https://opendata.cityofnewyork.us/overview/#termsofuse).
- Whole-building classes only (walk-up and elevator apartments, mixed-use, retail, office, industrial, garage), using DOF [building class codes](https://www.nyc.gov/assets/finance/jump/hlpbldgcode.html). Co-op and condo unit classes are left out.
- 120,795 recorded sales after the filter.

## What I built

1. `src/comps.py` flags five kinds of unusable records. They are $0 deeds, nominal deeds under $100,000, exact duplicates, records with no gross square feet, and package lots (two or more lots in one borough sharing a sale date and price).
2. The same file back-tests a sales-comp valuation. For every clean sale from 2023 on, it takes the 5 nearest prior sales of the same asset type within 1 mile and 24 months, uses their median $/gross sq ft, and scores the estimate against the real price. Comps must close before the subject (no look-ahead). Three comp rules run on the same subjects.
   - `raw_nearest` uses every paid record with building area, the way the file arrives.
   - `clean_nearest` drops the flagged records.
   - `clean_size_band` also keeps only buildings 0.5x to 2x the subject's size.
3. `comp_set.py` is the usable piece. Give it a location, asset type, size, and date, and it returns a clean comp set with distance and $/sf.
4. `tests/` covers every flag, the look-ahead guard, the size band, and the bootstrap.

## Results

Hygiene (all 120,795 recorded sales, 2016-2025)
- Only 43.8% are usable as comps.
- 46.0% are $0 deeds, 3.2% are nominal deeds, 1.7% are exact duplicates, and 4.0% have no building area.
- Package lots are 10.5% of paid records (6,422 of 61,031 paid records), from 2,639 portfolio deals of up to 23 lots each.
- Summing every paid record gives $312.0B of sales. Counting each portfolio deal once gives $272.8B, so naive totals overstate volume by 14.4%.
- Package lots show a median $556/sf vs $375/sf for single-lot sales. That's the whole deal price sitting on each lot, and it's what pollutes a $/sf comp.

Back-test (12,896 sales that all three rules could value, 2023-2025)

| comp rule | median error | within 20% | off by over 100% |
|---|---|---|---|
| raw nearest | 30.7% | 35.3% | 13.2% |
| clean nearest | 28.6% | 37.4% | 12.5% |
| clean + size band | 26.2% | 40.1% | 10.7% |

- 47.3% of raw comp sets hold at least one flagged record, and 29.6% hold a package lot. On those subjects the median error is 33.5% with raw comps vs 29.3% after cleaning.
- Cleaning plus the size band cuts median error by 4.0 to 5.2 points (95% paired bootstrap interval).
- The size band costs some coverage. It values 90.2% of the 14,292 clean subject sales, compared with about 97% for the other two rules.
- By asset type, walk-ups do best at 24.5% median error with the clean size band, and elevator buildings do worst at 50.1%. Office drops from 45.5% raw to 43.9%.

Takeaway for a comp tool. The cleaning step is worth a few points of median error on its own, and the biggest single trap is the package sale. Even clean comps leave a 26% median miss on $/sf alone, so building condition, rent roll, and rent regulation status have to carry the rest.

## How to run

```
python3 fetch.py               # pulls data/raw/sales.csv from NYC Open Data (about 1 minute)
python3 src/comps.py           # writes results/summary.json, backtest.csv, hygiene_by_group.csv (about 5 minutes)
python3 -m pytest -q tests
python3 check_readme.py        # every README number must match results/summary.json
python3 comp_set.py --lat 40.6872 --lon -73.9418 --type "walk-up apartments" --gsf 6000 --date 2025-06-01
```

Python 3 with pandas and numpy.

## Limits

- $/gross sq ft ignores condition, rent roll, rent stabilization, air rights, and deal terms, which explains most of the remaining error.
- The package rule can also catch two unrelated same-borough sales that closed on the same day at the same price. Those are rare at whole-building prices, but they exist.
- The file has no flag for related-party or distressed sales that carry a real price, so some "clean" sales are still off-market.
- 2025 is the last full year in the file, so the newest comps can lag the market by up to a year.
