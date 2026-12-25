"""Phase 3: draw the four static figures.

Run from the project folder, after analyze.py:  python src/figures.py
"""

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")  # draw to files, without opening windows
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm
from matplotlib.patches import Patch
from matplotlib.patheffects import withStroke
from matplotlib.ticker import FixedLocator, NullLocator, ScalarFormatter

from analyze import add_estimate_id, compare_years
from prepare import PROCESSED, PROJECT

FIGURES = PROJECT / "figures"
FEW_RECORDS = 1000  # chosen before looking at the biggest movers

TEXT, MUTED, GRID = "#191919", "#666666", "#e3e3e3"
DARK_GREEN, GREEN, LIME, GOLD = "#14532D", "#15803D", "#84CC16", "#EAB308"
DOTS, NO_DATA = "#7d8a99", "#b5b5b5"

# "Dark Forest to Sunny Gold": dark green is poorest and bright yellow is richest.
# The national median sits halfway, where dark green turns to lime.
COLOR_STEPS = ["#0D2C1A", DARK_GREEN, GREEN, LIME, GOLD, "#FDE047"]
COLORS = LinearSegmentedColormap.from_list("wealth", COLOR_STEPS)
SCALE = TwoSlopeNorm(vmin=40, vcenter=100, vmax=200)

SOURCE = "Source: GEOWEALTH-US (Suss, Kemeny and Connor, 2024). Wealth is estimated by a model, not observed."
LABELED_ZONES = [
    "Houston, TX", "San Francisco, CA", "Columbus, GA", "Greenville, MS",
    "Detroit, MI", "New York, NY", "Hutchinson, MN", "Clarksdale, MS",
]

plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Segoe UI", "Arial", "DejaVu Sans"],
    "text.color": TEXT, "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED,
    "axes.edgecolor": GRID, "axes.spines.top": False, "axes.spines.right": False,
    "svg.hashsalt": "wealth-map",  # keeps the SVG files identical between runs
})


def add_text(figure, title, subtitle, note):
    figure.text(0.04, 0.965, title, fontsize=16, fontweight="bold", va="top")
    figure.text(0.04, 0.915, subtitle, fontsize=10.5, color=MUTED, va="top")
    figure.text(0.04, 0.02, note + "\n" + SOURCE, fontsize=8, color=MUTED, va="bottom")


def save(figure, name):
    FIGURES.mkdir(exist_ok=True)
    figure.savefig(FIGURES / f"{name}.png", dpi=300, facecolor="white")
    figure.savefig(FIGURES / f"{name}.svg", facecolor="white", metadata={"Date": None})
    plt.close(figure)


def use_wealth_axis(axis):
    """Log scale: doubling and halving cover the same distance."""
    axis.set_major_locator(FixedLocator([25, 50, 100, 200, 400]))
    axis.set_minor_locator(NullLocator())
    axis.set_major_formatter(ScalarFormatter())


def get_estimate(results, analysis, start, end):
    row = results[
        (results["analysis"] == analysis) & (results["version"] == "main")
        & (results["start_year"] == start) & (results["end_year"] == end)
    ]
    return row["estimate"].item()


# --- Figure 1: maps ----------------------------------------------------------

def draw_zones(axes, zones, crs):
    zones.to_crs(epsg=crs).plot(
        column="relative_wealth", ax=axes, cmap=COLORS, norm=SCALE,
        edgecolor="white", linewidth=0.15,
        missing_kwds={"color": NO_DATA, "edgecolor": "white", "linewidth": 0.15},
    )
    axes.set_axis_off()


def draw_maps(table, shapes):
    figure = plt.figure(figsize=(12, 9.2))
    grid = figure.add_gridspec(2, 2, left=0.03, right=0.97, top=0.86, bottom=0.15,
                               wspace=0.02, hspace=0.06)
    state = shapes["name"].str.extract(r", ([A-Z]{2})")[0]

    for cell, year in zip(grid, [1960, 1980, 2000, 2020]):
        values = table.loc[table["year"] == year, ["czone", "relative_wealth"]]
        zones = shapes.merge(values, on="czone", how="left")

        # Alaska and Hawaii get their own small axes and map projections.
        axes = figure.add_subplot(cell)
        draw_zones(axes, zones[~state.isin(["AK", "HI"])], 5070)
        alaska = axes.inset_axes([0.0, -0.03, 0.24, 0.27])
        draw_zones(alaska, zones[state == "AK"], 3338)
        hawaii = axes.inset_axes([0.25, -0.02, 0.13, 0.14])
        # Zoom in on the main islands; tiny ones stretch far to the northwest.
        main_islands = zones[state == "HI"].clip((-161, 18, -154, 23))
        draw_zones(hawaii, main_islands, 26963)
        axes.set_title(year, fontsize=13, fontweight="bold", color=TEXT)

    bar_axes = figure.add_axes([0.28, 0.105, 0.44, 0.016])
    bar = figure.colorbar(plt.cm.ScalarMappable(norm=SCALE, cmap=COLORS), cax=bar_axes,
                          orientation="horizontal", ticks=[40, 70, 100, 150, 200])
    bar.ax.set_xticklabels(["40 or less", "70", "100", "150", "200 or more"])
    bar.outline.set_visible(False)
    figure.legend(handles=[Patch(color=NO_DATA, label="No data")], frameon=False,
                  loc="center left", bbox_to_anchor=(0.76, 0.112))

    add_text(figure, "Much of the Midwest lost its lead as the Pacific coast and Colorado pulled ahead",
             "Median household wealth in each commuting zone as a share of the national median "
             "in the same year (national = 100)",
             "Alaska and Hawaii are not drawn to scale. 13 of their zones have no 1960 data.")
    save(figure, "1_maps")


# --- Figure 2: distributions -------------------------------------------------

def draw_distributions(table, results):
    figure, axes = plt.subplots(figsize=(10, 7))
    figure.subplots_adjust(left=0.08, right=0.88, top=0.84, bottom=0.17)
    sns.boxplot(table, x="year", y="relative_wealth", ax=axes, color=LIME, width=0.5,
                linecolor=TEXT, linewidth=1.1, whis=(5, 95),
                flierprops={"marker": "o", "markersize": 2.5, "markerfacecolor": DOTS,
                            "markeredgecolor": "none", "alpha": 0.6})
    axes.set_yscale("log")
    use_wealth_axis(axes.yaxis)
    axes.axhline(100, color=MUTED, linewidth=1.5, linestyle=(0, (5, 3)), zorder=1)
    axes.text(1.01, 100, "National\nmedian = 100", transform=axes.get_yaxis_transform(),
              fontsize=9, color=MUTED, va="center")
    axes.grid(axis="y", color=GRID, linewidth=0.8)
    axes.set_axisbelow(True)
    axes.set(xlabel="", ylabel="Relative wealth (log scale)")

    spread = {year: get_estimate(results, "spread", year, year) for year in (1960, 1980, 2020)}
    add_text(figure, "Places have spread further apart since 1980",
             f"Relative wealth of commuting zones. Spread (standard deviation of the log): "
             f"{spread[1960]:.2f} in 1960, {spread[1980]:.2f} in 1980, {spread[2020]:.2f} in 2020",
             "Boxes hold the middle half of zones and whiskers the middle 90%. Dots are the zones beyond. "
             "Estimation error adds to the spread.")
    save(figure, "2_distributions")


# --- Figure 3: persistence ---------------------------------------------------

def draw_persistence(pairs, results):
    figure, axes = plt.subplots(figsize=(9, 9.4))
    figure.subplots_adjust(left=0.09, right=0.95, top=0.86, bottom=0.13)
    sns.scatterplot(pairs, x="relative_wealth_start", y="relative_wealth_end", ax=axes,
                    color=GREEN, s=26, alpha=0.45, edgecolor="white", linewidth=0.4)
    limits = (17, 420)
    axes.plot(limits, limits, color=MUTED, linewidth=1.5, linestyle=(0, (5, 3)), zorder=0)
    axes.text(262, 285, "Same in both years", rotation=45, fontsize=9, color=MUTED,
              ha="center", va="center", rotation_mode="anchor")
    axes.set(xscale="log", yscale="log", xlim=limits, ylim=limits, aspect="equal",
             xlabel="Relative wealth in 1960 (national median = 100, log scale)",
             ylabel="Relative wealth in 2020 (national median = 100, log scale)")
    use_wealth_axis(axes.xaxis)
    use_wealth_axis(axes.yaxis)
    axes.grid(color=GRID, linewidth=0.8)
    axes.set_axisbelow(True)

    labeled = pairs[pairs["name"].isin(LABELED_ZONES)]
    axes.scatter(labeled["relative_wealth_start"], labeled["relative_wealth_end"], s=48,
                 color=GOLD, edgecolor=TEXT, linewidth=1.2, zorder=3)
    for zone in labeled.itertuples():
        text = axes.annotate(zone.name, (zone.relative_wealth_start, zone.relative_wealth_end),
                             xytext=(7, 5), textcoords="offset points", fontsize=10, zorder=4)
        text.set_path_effects([withStroke(linewidth=3, foreground="white")])

    correlation = get_estimate(results, "persistence", 1960, 2020)
    add_text(figure, "Where a place ranked in 1960 only partly predicts its rank in 2020",
             f"Each dot is one of {len(pairs)} commuting zones. Rank correlation: {correlation:.2f}. "
             "Dots above the dashed line gained ground.",
             "Error in the 1960 estimates tends to make the link look weaker than it was.")
    save(figure, "3_persistence")


# --- Figure 4: biggest movers ------------------------------------------------

def find_movers(pairs):
    """The 10 largest gains and declines, in points of relative wealth."""
    pairs = pairs.copy()
    pairs["change"] = pairs["relative_wealth_end"] - pairs["relative_wealth_start"]
    pairs["few_records"] = pairs[["obs_start", "obs_end"]].min(axis=1) < FEW_RECORDS

    # Zones that share an estimate in both years would repeat the same bar, so
    # show them on one line.
    shared = pairs.groupby(["estimate_id_start", "estimate_id_end"])
    pairs["others"] = shared["czone"].transform("size") - 1
    pairs = pairs.drop_duplicates(["estimate_id_start", "estimate_id_end"])

    pairs = pairs.sort_values("change")
    return pd.concat([pairs.head(10), pairs.tail(10)])


def draw_movers(pairs):
    movers = find_movers(pairs).reset_index(drop=True)
    labels = movers["name"].copy()
    labels += np.where(movers["others"] > 0, " (+" + movers["others"].astype(str) + " more)", "")
    labels += np.where(movers["few_records"], " *", "")

    # Leave a gap between the declines (bottom) and the gains (top).
    height = movers.index + np.where(movers["change"] > 0, 1, 0)
    colors = np.where(movers["change"] > 0, GOLD, DARK_GREEN)

    figure, axes = plt.subplots(figsize=(10, 9))
    figure.subplots_adjust(left=0.27, right=0.94, top=0.85, bottom=0.14)
    axes.hlines(height, movers["relative_wealth_start"], movers["relative_wealth_end"],
                color=colors, linewidth=2.5, zorder=2)
    axes.scatter(movers["relative_wealth_start"], height, s=55, color="white",
                 edgecolor=colors, linewidth=1.8, zorder=3)
    axes.scatter(movers["relative_wealth_end"], height, s=70, color=colors,
                 edgecolor=TEXT, linewidth=0.8, zorder=3)
    for y, end, change in zip(height, movers["relative_wealth_end"], movers["change"]):
        side = 1 if change > 0 else -1
        axes.annotate(f"{change:+.0f}".replace("-", "\N{MINUS SIGN}"), (end, y), xytext=(9 * side, 0), fontsize=9.5,
                      textcoords="offset points", va="center", ha="left" if side > 0 else "right")
    axes.axvline(100, color=MUTED, linewidth=1.5, linestyle=(0, (5, 3)), zorder=1)
    axes.text(104, height.max() + 0.75, "National median = 100", fontsize=9, color=MUTED)
    axes.set_yticks(height, labels, fontsize=10.5, color=TEXT)
    axes.tick_params(axis="y", length=0)
    axes.set(xlim=(0, None), ylim=(-0.8, height.max() + 1.3), xlabel="Relative wealth")
    axes.grid(axis="x", color=GRID, linewidth=0.8)
    axes.set_axisbelow(True)
    axes.spines["left"].set_visible(False)

    add_text(figure, "The biggest declines were all in the Midwest, the biggest gains mostly in the West",
             "Largest gains and declines in relative wealth, 1960 (open circle) to 2020 (filled circle), in points",
             f"* Fewer than {FEW_RECORDS:,} survey records in 1960 or 2020, so the estimate is noisier. "
             "“+1 more”: another zone shares the same estimate, so both are shown on one line.")
    save(figure, "4_movers")
    return movers


def main():
    table = add_estimate_id(pd.read_csv(PROCESSED / "wealth_by_zone.csv"))
    results = pd.read_csv(PROCESSED / "results.csv")
    names = table[["czone", "name"]].drop_duplicates()
    shapes = gpd.read_file(PROCESSED / "zones.geojson").merge(names, on="czone")
    pairs = compare_years(table, 1960, 2020)

    draw_maps(table, shapes)
    draw_distributions(table, results)
    draw_persistence(pairs, results)
    movers = draw_movers(pairs)
    print(movers[["name", "others", "relative_wealth_start", "relative_wealth_end",
                  "change", "obs_start", "obs_end", "few_records"]].round(1).to_string(index=False))


if __name__ == "__main__":
    main()
