"""Phase 1: turn the raw downloads into one tidy table and one light map file.

Run from the project folder:  python src/prepare.py
"""

import warnings
from pathlib import Path

import geopandas as gpd
import pandas as pd
import rdata

PROJECT = Path(__file__).resolve().parent.parent
RAW = PROJECT / "data" / "raw"
PROCESSED = PROJECT / "data" / "processed"

COLUMNS = ["year", "czone", "obs", "hhlds", "median", "mean", "gini", "gini_sd", "top10"]
PLACE_COLUMN = "Name of largest place in commuting zone"


def load_wealth():
    """Read the zone table and the national table from the authors' R file."""
    with warnings.catch_warnings():
        # rdata warns that it reads R's labelled columns as plain numbers,
        # which is what we want.
        warnings.filterwarnings("ignore", message="Missing constructor for R class")
        tables = rdata.read_rda(RAW / "wealth_inequality.Rdata")

    zones = tables["ineq_cz"][COLUMNS].copy()
    zones["year"] = zones["year"].astype(int)
    zones["czone"] = zones["czone"].astype(int)

    national = tables["ineq_country"][["year", "median", "gini", "top10"]].copy()
    national["year"] = national["year"].astype(int)
    national = national.rename(columns={column: f"national_{column}" for column in ["median", "gini", "top10"]})
    return zones, national


def load_names():
    """Name each 1990 zone after its largest place, such as 'Houston, TX'."""
    counties = pd.read_excel(RAW / "cz_1980_1990.xls")

    # The file has one row per county, but every county in a zone lists the
    # same largest place, so the first row of each zone is enough.
    places = counties.groupby("CZ90")[PLACE_COLUMN].first()

    # Split "Houston city, TX" into "Houston city" and "TX".
    parts = places.str.rsplit(", ", n=1, expand=True)
    place, state = parts[0], parts[1]

    # Drop census wording: "(remainder)", which is sometimes cut off in the
    # file, and then the type of place.
    place = place.str.replace(r" \(remain.*$", "", regex=True)
    place = place.str.replace(r" (city|town|borough|CDP)$", "", regex=True)
    names = place + ", " + state

    # A few zones share a largest place. Add the zone ID to tell them apart.
    shared = names.duplicated(keep=False)
    zone_ids = names.index.astype(str)
    names[shared] = names[shared] + " (zone " + zone_ids[shared] + ")"

    return names.rename("name").rename_axis("czone").reset_index()


def build_table(zones, national, names):
    """Join everything and calculate relative wealth (national median = 100)."""
    # validate="many_to_one" stops the script if a join would duplicate rows.
    table = zones.merge(national[["year", "national_median"]], on="year", how="left", validate="many_to_one")
    table = table.merge(names, on="czone", how="left", validate="many_to_one")
    table["relative_wealth"] = table["median"] / table["national_median"] * 100

    first = ["czone", "name", "year", "relative_wealth", "median", "national_median"]
    others = [column for column in table.columns if column not in first]
    return table[first + others].sort_values(["czone", "year"]).reset_index(drop=True)


def build_boundaries():
    """Simplify the zone shapes so the web map loads quickly."""
    shapes = gpd.read_file(RAW / "cz1990.shp").rename(columns={"cz": "czone"})
    shapes["czone"] = shapes["czone"].astype(int)

    # EPSG:5070 measures in meters, so 2500 means 2,500 meters.
    # EPSG:4326 is ordinary longitude and latitude, which web maps expect.
    shapes = shapes.to_crs(epsg=5070)
    shapes["geometry"] = shapes.geometry.simplify(2500)
    return shapes.to_crs(epsg=4326)[["czone", "geometry"]]


def main():
    PROCESSED.mkdir(parents=True, exist_ok=True)

    zones, national = load_wealth()
    table = build_table(zones, national, load_names())
    table.to_csv(PROCESSED / "wealth_by_zone.csv", index=False)
    national.to_csv(PROCESSED / "national.csv", index=False)

    # Four decimal places is about 11 meters, plenty for a national map.
    build_boundaries().to_file(
        PROCESSED / "zones.geojson", driver="GeoJSON", COORDINATE_PRECISION=4
    )
    print(f"Saved {len(table):,} zone-years for {table['czone'].nunique()} zones.")


if __name__ == "__main__":
    main()
