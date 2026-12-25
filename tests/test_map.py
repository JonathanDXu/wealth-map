"""Checks on the interactive page. Run src/build_map.py first."""

import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pytest

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT / "src"))

import build_map  # noqa: E402


@pytest.fixture(scope="module")
def table():
    return pd.read_csv(build_map.PROCESSED / "wealth_by_zone.csv")


@pytest.fixture(scope="module")
def values(table):
    return build_map.build_values(table)


@pytest.fixture(scope="module")
def features(table):
    shapes = gpd.read_file(build_map.PROCESSED / "zones.geojson")
    return build_map.build_shapes(table, shapes)


def signed_area(ring):
    """Negative when the ring runs clockwise."""
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:])) / 2


def test_pages_are_small_enough():
    assert build_map.OUTPUT.stat().st_size < 3_000_000
    assert build_map.SLIDE.stat().st_size < 1_000_000


def test_every_outer_ring_is_clockwise(features):
    assert len(features) == 741
    for feature in features:
        shape = feature["geometry"]
        parts = shape["coordinates"] if shape["type"] == "MultiPolygon" else [shape["coordinates"]]
        assert all(signed_area(part[0]) < 0 for part in parts)


def test_page_values_match_the_table(values, table):
    pairs = [("rel", "relative_wealth", 0.001), ("med", "median", 0.5), ("gini", "gini", 0.0001), ("top10", "top10", 0.0001)]
    assert len(values) == len(table)
    for shown, source, tolerance in pairs:
        assert (values[shown] - table[source]).abs().max() <= tolerance


def test_change_is_measured_from_1960(values):
    wide = values.pivot(index="czone", columns="year", values="rel")
    change = values.pivot(index="czone", columns="year", values="change")
    assert (change[2020] - (wide[2020] - wide[1960])).abs().max() < 0.002
    # The 13 areas without 1960 data have no change either; none is filled in.
    assert change[2020].isna().sum() == 13
    assert (change[2020].isna() == wide[1960].isna()).all()


def test_rank_1_is_the_wealthiest(values):
    for _, year in values.groupby("year"):
        assert year.loc[year["rank"] == 1, "rel"].max() == year["rel"].max()


def test_national_lines_match_the_source(values):
    national = pd.read_csv(build_map.PROCESSED / "national.csv").set_index("year")
    typical = build_map.build_typical(values, national.reset_index()).set_index(["view", "year"])
    assert set(typical.index.get_level_values("view")) == set(build_map.METRICS)
    for year in build_map.YEARS:
        assert typical.loc[("rel", year), "nation"] == 100
        assert typical.loc[("gini", year), "nation"] == pytest.approx(national.loc[year, "national_gini"])
        assert typical.loc[("top10", year), "nation"] == pytest.approx(national.loc[year, "national_top10"])


def test_charts_name_their_columns():
    """The map once kept its 2020 colors in every year, because of datum[metric]."""
    for chart in [build_map.build_map(), build_map.build_trend(), build_map.build_scatter()]:
        assert "datum[" not in chart.to_json()
