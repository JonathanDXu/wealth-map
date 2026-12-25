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
def features(table):
    shapes = gpd.read_file(build_map.PROCESSED / "zones.geojson")
    return build_map.build_map_data(table, shapes).to_dict()["values"]


def signed_area(ring):
    """Negative when the ring runs clockwise."""
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:])) / 2


def test_page_is_small_enough():
    assert build_map.OUTPUT.stat().st_size < 3_000_000
    assert build_map.SLIDE.stat().st_size < 1_000_000


def test_the_selected_zone_cannot_be_cleared():
    """Clearing it would draw all 741 names on top of each other."""
    page = build_map.build_slide_chart(build_map.alt.InlineData(values=[]))
    zone = next(param for param in page.to_dict()["params"] if param["name"] == "zone")
    assert zone["select"]["clear"] is False
    assert '"empty": false' in page.to_json()


def test_every_outer_ring_is_clockwise(features):
    for feature in features:
        shape = feature["geometry"]
        parts = shape["coordinates"] if shape["type"] == "MultiPolygon" else [shape["coordinates"]]
        assert all(signed_area(part[0]) < 0 for part in parts)


def test_map_values_match_the_table(features, table):
    values = {(row.czone, row.year): row.relative_wealth for row in table.itertuples()}
    missing = 0
    for feature in features:
        zone = feature["properties"]
        for year in build_map.YEARS:
            shown = zone[f"rel_{year}"]
            if shown is None:
                missing += 1
                assert (zone["czone"], year) not in values
            else:
                assert shown == pytest.approx(values[zone["czone"], year], abs=0.001)
    assert len(features) == 741
    assert missing == 13
