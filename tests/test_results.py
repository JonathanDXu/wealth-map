"""Checks on the Phase 2 results. Run src/analyze.py first."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT / "src"))

import analyze  # noqa: E402


@pytest.fixture(scope="module")
def results():
    return pd.read_csv(analyze.PROCESSED / "results.csv")


@pytest.mark.parametrize("analysis, start, end, expected, zones", [
    ("persistence", 1960, 2020, 0.47, 728),
    ("catch_up", 1960, 2020, -0.47, 728),
    ("catch_up", 1970, 2020, -0.29, 741),
    ("spread", 1960, 1960, 0.31, 728),
    ("spread", 2020, 2020, 0.37, 741),
])
def test_expected_results(results, analysis, start, end, expected, zones):
    row = results[
        (results["analysis"] == analysis) & (results["version"] == "main")
        & (results["start_year"] == start) & (results["end_year"] == end)
    ]
    assert row["estimate"].item() == pytest.approx(expected, abs=0.005)
    assert row["zones"].item() == zones


def test_estimates_sit_inside_their_intervals(results):
    rows = results.dropna(subset=["ci_low"])
    assert (rows["ci_low"] < rows["estimate"]).all()
    assert (rows["estimate"] < rows["ci_high"]).all()


def test_equal_weights_match_the_unweighted_versions():
    """The hand-written weighted formulas must agree with SciPy."""
    rng = np.random.default_rng(1)
    start, end = rng.uniform(40, 200, size=(2, 100))
    equal = np.ones(100)
    assert analyze.weighted_rank_correlation(start, end, equal) == pytest.approx(
        analyze.rank_correlation(start, end))
    assert analyze.weighted_slope(start, end, equal) == pytest.approx(
        analyze.catch_up_slope(start, end))
    assert analyze.weighted_spread(start, equal) == pytest.approx(analyze.spread(start))


def test_zones_built_from_the_same_records_share_an_id():
    table = analyze.add_estimate_id(pd.read_csv(analyze.PROCESSED / "wealth_by_zone.csv"))
    ids = table[table["year"] == 2020].set_index("name")["estimate_id"]
    assert ids["Kremmling, CO"] == ids["Gunnison, CO"]
    assert ids["Nantucket, MA"] == ids["Vineyard Haven, MA"]
    assert ids["Houston, TX"] != ids["Dallas, TX"]


def test_shared_estimates_are_counted_once():
    table = analyze.add_estimate_id(pd.read_csv(analyze.PROCESSED / "wealth_by_zone.csv"))
    kept = analyze.one_zone_per_estimate(analyze.compare_years(table, 1960, 2020))
    assert kept["estimate_id_start"].is_unique
    assert kept["estimate_id_end"].is_unique
