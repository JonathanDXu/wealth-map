"""Checks on the processed data. Run src/prepare.py first, then: python -m pytest"""

import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pytest

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT / "src"))

import prepare  # noqa: E402  (needs the line above to be found)


@pytest.fixture(scope="module")
def table():
    return pd.read_csv(prepare.PROCESSED / "wealth_by_zone.csv")


@pytest.fixture(scope="module")
def shapes():
    return gpd.read_file(prepare.PROCESSED / "zones.geojson")


@pytest.fixture(scope="module")
def source():
    zones, _ = prepare.load_wealth()
    return zones


def value(table, czone, year, column):
    row = table[(table["czone"] == czone) & (table["year"] == year)]
    return row[column].item()


def test_row_count(table, source):
    assert len(source) == 5174
    assert len(table) == 5174


def test_zone_counts(table):
    assert table["czone"].nunique() == 741
    zones_per_year = table.groupby("year")["czone"].nunique().to_dict()
    assert zones_per_year == {
        1960: 728, 1970: 741, 1980: 741, 1990: 741, 2000: 741, 2010: 741, 2020: 741,
    }


def test_no_duplicate_zone_years(table):
    assert table.duplicated(["czone", "year"]).sum() == 0


def test_zones_match_map(table, shapes):
    assert len(shapes) == 741
    assert set(table["czone"]) == set(shapes["czone"])


def test_map_shapes_are_usable(shapes):
    assert shapes.geometry.is_valid.all()
    assert not shapes.geometry.is_empty.any()


@pytest.mark.parametrize("year, expected", [(1960, 47573), (2020, 136551)])
def test_houston_median(table, year, expected):
    assert value(table, 32000, year, "median") == pytest.approx(expected, abs=1)


@pytest.mark.parametrize("year, expected", [(1960, 50168), (2020, 174913)])
def test_national_median(table, year, expected):
    national = table.loc[table["year"] == year, "national_median"].unique()
    assert len(national) == 1
    assert national[0] == pytest.approx(expected, abs=1)


@pytest.mark.parametrize("year, expected", [(1960, 94.8), (2020, 78.1)])
def test_houston_relative_wealth(table, year, expected):
    assert value(table, 32000, year, "relative_wealth") == pytest.approx(expected, abs=0.05)


def test_missing_1960_zones_are_in_alaska_and_hawaii(table):
    in_1960 = set(table.loc[table["year"] == 1960, "czone"])
    missing = table[~table["czone"].isin(in_1960)].drop_duplicates("czone")
    states = missing["name"].str.extract(r", ([A-Z]{2})")[0]
    assert states.value_counts().to_dict() == {"AK": 12, "HI": 1}


def test_names_are_complete_and_unique(table):
    assert table["name"].notna().all()
    assert table.groupby("czone")["name"].nunique().eq(1).all()
    assert table.drop_duplicates("czone")["name"].is_unique
    assert value(table, 32000, 2020, "name") == "Houston, TX"


def test_no_missing_or_changed_values(table, source):
    """The processed numbers are the source numbers, with nothing filled in."""
    assert table.notna().all().all()
    columns = prepare.COLUMNS
    left = table[columns].sort_values(["czone", "year"]).reset_index(drop=True)
    right = source[columns].sort_values(["czone", "year"]).reset_index(drop=True)
    pd.testing.assert_frame_equal(left, right, check_dtype=False)
