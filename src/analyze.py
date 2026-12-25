"""Phase 2: measure persistence, catch-up and spread in relative wealth.

Run from the project folder, after prepare.py:  python src/analyze.py
"""

import numpy as np
import pandas as pd
from scipy import stats

from prepare import PROCESSED

SEED = 2020          # makes the bootstrap give the same answer every run
RESAMPLES = 5000

LIMITS = {
    "persistence": (
        "Intervals resample zones; they leave out error in the wealth model and "
        "similarity between neighboring zones."
    ),
    "catch_up": (
        "Random error in the starting-year estimates can push beta below zero by itself; "
        "compare the 1960 and 1970 starts. Intervals leave out wealth-model error and "
        "similarity between neighboring zones."
    ),
    "spread": (
        "Estimation error adds to the spread. Intervals leave out wealth-model error and "
        "similarity between neighboring zones."
    ),
}


# --- Preparing the data ------------------------------------------------------

def add_estimate_id(table):
    """Label zone-years that carry the same underlying estimate.

    Some census areas cover several zones, so those zones are built from the
    same records. They have the same record count and the same mean, apart from
    tiny computer rounding differences. After sorting, a new estimate starts
    whenever the year or count changes or the mean moves by more than 0.001%.
    """
    table = table.sort_values(["year", "obs", "mean"]).copy()
    is_new = (
        table["year"].diff().ne(0)
        | table["obs"].diff().ne(0)
        | (table["mean"].pct_change().abs() > 0.00001)
    )
    table["estimate_id"] = is_new.cumsum()
    return table.sort_values(["czone", "year"])


def compare_years(table, start, end):
    """Return one row per zone that has data in both years."""
    columns = ["czone", "name", "relative_wealth", "hhlds", "obs", "estimate_id"]
    first = table.loc[table["year"] == start, columns]
    last = table.loc[table["year"] == end, columns]
    return first.merge(last, on=["czone", "name"], suffixes=("_start", "_end"))


def one_zone_per_estimate(pairs):
    """Keep one zone for each shared estimate, in either year."""
    return pairs.drop_duplicates("estimate_id_start").drop_duplicates("estimate_id_end")


# --- The three statistics ----------------------------------------------------

def rank_correlation(start, end):
    return stats.spearmanr(start, end).statistic


def catch_up_slope(start, end):
    """Beta: how growth in relative wealth depends on where a zone started."""
    return stats.linregress(np.log(start), np.log(end / start)).slope


def spread(relative_wealth):
    return np.std(np.log(relative_wealth), ddof=1)


def change_in_spread(start, end):
    return spread(end) - spread(start)


def interval(statistic, *samples):
    """95% bootstrap interval. paired=True keeps each zone's values together."""
    result = stats.bootstrap(
        samples, statistic, paired=True, vectorized=False,
        n_resamples=RESAMPLES, rng=np.random.default_rng(SEED),
    )
    return result.confidence_interval.low, result.confidence_interval.high


# --- Versions weighted by households -----------------------------------------

def weighted_rank_correlation(start, end, weights):
    """Rank the zones as usual, then weight each one in the correlation."""
    covariance = np.cov(stats.rankdata(start), stats.rankdata(end), aweights=weights)
    return covariance[0, 1] / np.sqrt(covariance[0, 0] * covariance[1, 1])


def weighted_slope(start, end, weights):
    """The slope of a weighted regression is covariance divided by variance."""
    covariance = np.cov(np.log(start), np.log(end / start), aweights=weights)
    return covariance[0, 1] / covariance[0, 0]


def weighted_spread(relative_wealth, weights):
    return np.sqrt(np.cov(np.log(relative_wealth), aweights=weights))


# --- Running everything ------------------------------------------------------

def make_row(analysis, version, start, end, zones, estimate, bounds=(np.nan, np.nan)):
    return {
        "analysis": analysis, "version": version, "start_year": start, "end_year": end,
        "zones": zones, "estimate": estimate, "ci_low": bounds[0], "ci_high": bounds[1],
        "limits": LIMITS[analysis.removesuffix("_change")],
    }


def analyze_pairs(table, start, end):
    """Persistence, catch-up and change in spread between two years."""
    rows = []
    pairs = compare_years(table, start, end)
    tests = {
        "persistence": rank_correlation,
        "catch_up": catch_up_slope,
        "spread_change": change_in_spread,
    }
    versions = {"main": pairs, "one_per_estimate": one_zone_per_estimate(pairs)}
    for version, data in versions.items():
        x = data["relative_wealth_start"].to_numpy()
        y = data["relative_wealth_end"].to_numpy()
        for analysis, statistic in tests.items():
            rows.append(make_row(analysis, version, start, end, len(data),
                                 statistic(x, y), interval(statistic, x, y)))

    x, y = pairs["relative_wealth_start"], pairs["relative_wealth_end"]
    first_weights, last_weights = pairs["hhlds_start"], pairs["hhlds_end"]
    weighted = {
        "persistence": weighted_rank_correlation(x, y, first_weights),
        "catch_up": weighted_slope(x, y, first_weights),
        "spread_change": weighted_spread(y, last_weights) - weighted_spread(x, first_weights),
    }
    for analysis, estimate in weighted.items():
        rows.append(make_row(analysis, "household_weighted", start, end, len(pairs), estimate))
    return rows


def analyze_spread(table, year):
    """Spread in one year, over every zone with data that year."""
    data = table[table["year"] == year]
    distinct = data.drop_duplicates("estimate_id")
    rows = []
    for version, zones in {"main": data, "one_per_estimate": distinct}.items():
        values = zones["relative_wealth"].to_numpy()
        rows.append(make_row("spread", version, year, year, len(values),
                             spread(values), interval(spread, values)))
    rows.append(make_row("spread", "household_weighted", year, year, len(data),
                         weighted_spread(data["relative_wealth"], data["hhlds"])))
    return rows


def main():
    table = add_estimate_id(pd.read_csv(PROCESSED / "wealth_by_zone.csv"))

    rows = analyze_pairs(table, 1960, 2020) + analyze_pairs(table, 1970, 2020)
    for year in sorted(table["year"].unique()):
        rows += analyze_spread(table, year)

    results = pd.DataFrame(rows)
    results.to_csv(PROCESSED / "results.csv", index=False)
    print(results.drop(columns="limits").round(3).to_string(index=False))


if __name__ == "__main__":
    main()
