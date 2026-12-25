"""Phase 4: build the interactive map as one HTML page, plus a small map-only version.

Run from the project folder, after analyze.py:  python src/build_map.py
"""

import altair as alt
import geopandas as gpd
import pandas as pd
from shapely.geometry import MultiPolygon
from shapely.geometry.polygon import orient

from figures import COLOR_STEPS, GREEN, GRID, MUTED, NO_DATA, TEXT, get_estimate
from prepare import PROCESSED, PROJECT

OUTPUT = PROJECT / "output" / "wealth_map.html"
SLIDE = PROJECT / "output" / "wealth_map_slide.html"  # small enough to show inside another page
YEARS = list(range(1960, 2021, 10))
HOUSTON = 32000

# The same scale as the static maps: 40 to 200, with 100 halfway through the colors.
COLOR_SCALE = alt.Scale(
    domain=[40, 64, 88, 120, 160, 200], range=COLOR_STEPS, interpolate="rgb", clamp=True
)


# --- Data for the page -------------------------------------------------------

def make_clockwise(shape):
    """Altair needs clockwise outer rings, or a zone can fill the whole map."""
    if shape.geom_type == "MultiPolygon":
        return MultiPolygon([orient(part, -1.0) for part in shape.geoms])
    return orient(shape, -1.0)


def build_map_data(table, shapes):
    """One map shape per zone, with a column per year: rel_1960, med_1960, ..."""
    relative = table.pivot(index="czone", columns="year", values="relative_wealth").round(3)
    median = table.pivot(index="czone", columns="year", values="median").round(0)
    wide = relative.add_prefix("rel_").join(median.add_prefix("med_")).reset_index()

    names = table[["czone", "name"]].drop_duplicates()
    zones = shapes.merge(names, on="czone").merge(wide, on="czone")
    zones["geometry"] = zones.geometry.apply(make_clockwise)

    # to_geo_dict turns missing 1960 values into null, which the map shows as gray.
    # InlineData lets Altair store the shapes once, however often they are used.
    return alt.InlineData(values=zones.to_geo_dict()["features"])


def build_trend_data(table):
    """One row per zone and year, for the line chart."""
    trend = table[["czone", "name", "year", "relative_wealth", "median"]]
    return trend.round({"relative_wealth": 3, "median": 0})


# --- The chart ---------------------------------------------------------------

def select_zone(**options):
    """Clicking a zone selects it. Houston is selected first.

    By default a double-click clears the selection, and an empty selection means
    "every zone", which would draw 741 names on top of each other. clear=False and
    empty=False turn both off.
    """
    return alt.selection_point(
        name="zone", fields=["czone"], value=[{"czone": HOUSTON}], on="click", toggle=False,
        clear=False, empty=False, **options
    )


def build_map(map_data, zone, small, legend_width):
    """The colored map with its year slider, and the selected zone's data."""
    year = alt.param(
        name="yr", value=2020,
        bind=alt.binding_range(min=1960, max=2020, step=10, name="Year "),
    )

    # Map shapes keep their values under "properties". Copy out the ones needed
    # for the year on the slider.
    base = (
        alt.Chart(map_data)
        .transform_calculate(
            czone="datum.properties.czone",
            name="datum.properties.name",
            relative="datum.properties['rel_' + yr]",
            median="datum.properties['med_' + yr]",
        )
        .transform_calculate(
            year_text="'' + yr",
            relative_text="isValid(datum.relative) ? format(datum.relative, '.0f') : 'No data'",
            median_text="isValid(datum.median) ? format(datum.median, '$,.0f') : 'No data'",
        )
    )
    colors = (
        # invalid="show" keeps zones without data on the map. Their gray is set in
        # configure_scale below.
        base.mark_geoshape(stroke="white", strokeWidth=0.1 if small else 0.15, invalid="show")
        .encode(
            color=alt.Color(
                "relative:Q", scale=COLOR_SCALE,
                legend=alt.Legend(
                    title="Relative wealth (national median = 100)", orient="bottom",
                    direction="horizontal", gradientLength=legend_width, titleLimit=legend_width + 80,
                    values=[40, 70, 100, 150, 200],
                    labelExpr="datum.value == 40 ? '40 or less' : "
                              "datum.value == 200 ? '200 or more' : datum.label",
                ),
            ),
            tooltip=[
                alt.Tooltip("name:N", title="Zone"),
                alt.Tooltip("year_text:N", title="Year"),
                alt.Tooltip("relative_text:N", title="Relative wealth"),
                alt.Tooltip("median_text:N", title="Median wealth (2019 dollars)"),
            ],
        )
        .add_params(year, zone)
    )
    # A white line under the black one keeps the outline visible on dark green.
    selected_shape = base.transform_filter(zone)
    halo = selected_shape.mark_geoshape(filled=False, stroke="white", strokeWidth=2.4 if small else 2.5)
    outline = selected_shape.mark_geoshape(
        filled=False, stroke=TEXT, strokeWidth=1
    )
    # The selected zone's values in words, because touchscreens have no tooltips.
    selected_values = selected_shape.transform_calculate(
        summary="datum.year_text + ': ' + (isValid(datum.relative) ? "
                "datum.relative_text + ' (median wealth ' + datum.median_text + ')' : 'No data')"
    )
    return alt.layer(colors, halo, outline).project("albersUsa"), selected_values


def set_style(chart):
    return (
        chart
        .configure(font="system-ui, Segoe UI, Arial, sans-serif", background="white")
        .configure_view(stroke=None)
        .configure_scale(invalid={"color": {"value": NO_DATA}})
        .configure_axis(labelFontSize=12, titleFontSize=12, titleFontWeight="normal",
                        labelColor=MUTED, titleColor=MUTED, gridColor=GRID, domainColor=GRID,
                        tickColor=GRID)
        .configure_legend(labelFontSize=12, titleFontSize=12, titleFontWeight="normal",
                          labelColor=MUTED, titleColor=MUTED, gradientThickness=12)
    )


def build_chart(map_data, trend, width):
    """A map above a line chart, linked by the selected zone."""
    small = width < 500

    # The dropdown and clicks on the map both set the same selected zone.
    zones = trend[["czone", "name"]].drop_duplicates().sort_values("name")
    zone = select_zone(bind=alt.binding_select(
        options=zones["czone"].tolist(), labels=zones["name"].tolist(), name="Zone "
    ))
    zone_map, selected_values = build_map(map_data, zone, small, legend_width=width - 80)
    zone_map = zone_map.properties(width=width, height=round(width * 0.62))
    values = selected_values.mark_text(align="left", fontSize=14, color=TEXT).encode(
        x=alt.value(0), y=alt.value(-32), text="summary:N"
    )

    # Line chart for the selected zone.
    selected = alt.Chart(trend).transform_filter(zone)
    x = alt.X("year:Q", title=None, scale=alt.Scale(domain=[1960, 2020]),
              axis=alt.Axis(values=YEARS, format="d", grid=False))
    y = alt.Y("relative_wealth:Q", title="Relative wealth", scale=alt.Scale(zero=True))
    tooltip = [
        alt.Tooltip("name:N", title="Zone"),
        alt.Tooltip("year:Q", title="Year", format="d"),
        alt.Tooltip("relative_wealth:Q", title="Relative wealth", format=".0f"),
        alt.Tooltip("median:Q", title="Median wealth (2019 dollars)", format="$,.0f"),
    ]
    national = alt.Chart(pd.DataFrame({"level": [100]})).mark_rule(
        color=MUTED, strokeDash=[6, 4], strokeWidth=1.5
    ).encode(y="level:Q")
    national_label = alt.Chart(
        pd.DataFrame({"text": ["Dashed line: national median = 100"]})
    ).mark_text(align="left", fontSize=12, color=MUTED).encode(
        x=alt.value(0), y=alt.value(-14), text="text:N"
    )
    line = selected.mark_line(color=GREEN, strokeWidth=2.5).encode(x=x, y=y)
    points = selected.mark_circle(color=GREEN, size=70, opacity=1).encode(x=x, y=y, tooltip=tooltip)
    current = selected.transform_filter("datum.year == yr").mark_circle(
        color=GREEN, size=190, opacity=1, stroke="white", strokeWidth=2
    ).encode(x=x, y=y, tooltip=tooltip)
    name = selected.transform_filter("datum.year == 2020").mark_text(
        align="left", fontSize=16, fontWeight="bold", color=TEXT
    ).encode(x=alt.value(0), y=alt.value(-52), text="name:N")
    trend_chart = alt.layer(national, line, points, current, national_label, values, name).properties(
        width=width - 60, height=200 if small else 240
    )

    return set_style(
        alt.vconcat(zone_map, trend_chart, spacing=30, center=True)
        .resolve_scale(color="independent")  # keeps the color key next to the map
    )


def build_slide_chart(map_data):
    """Only the map, which stretches to fill the space it is given."""
    zone_map, selected_values = build_map(map_data, select_zone(), small=True, legend_width=230)
    name = selected_values.mark_text(
        align="left", fontSize=16, fontWeight="bold", color=TEXT
    ).encode(x=alt.value(0), y=alt.value(-34), text="name:N")
    values = selected_values.mark_text(align="left", fontSize=14, color=TEXT).encode(
        x=alt.value(0), y=alt.value(-14), text="summary:N"
    )
    return set_style(alt.layer(zone_map, name, values).properties(
        width="container", height="container", padding={"left": 2, "right": 2, "top": 2, "bottom": 2}
    ))


def chart_html(chart, div_id):
    # SVG makes each zone a real page element, so phones can tap it.
    return chart.to_html(
        fullhtml=False, output_div=div_id, embed_options={"actions": False, "renderer": "svg"}
    )


# --- The words around the chart ----------------------------------------------

def signed(number, digits=2):
    """Write a number with a proper minus sign."""
    return f"{number:.{digits}f}".replace("-", "\N{MINUS SIGN}")


def build_findings(results):
    """Three findings, with every number read from results.csv."""
    persistence = get_estimate(results, "persistence", 1960, 2020)
    slope_1960 = get_estimate(results, "catch_up", 1960, 2020)
    slope_1970 = get_estimate(results, "catch_up", 1970, 2020)
    spread = {year: get_estimate(results, "spread", year, year) for year in (1980, 2020)}
    return f"""
<h2>What the data shows</h2>
<h3>A place's 1960 rank only partly predicts its 2020 rank</h3>
<p>The rank correlation is {signed(persistence)}, where 1 would mean the same order in both years.
<span class="limit">Limit: error in the estimates tends to make this link look weaker than it was.</span></p>
<h3>Poorer places gained ground on average</h3>
<p>Zones that started 10% higher in 1960 grew about {abs(slope_1960) * 10:.0f}% less by 2020, relative to the
nation (β = {signed(slope_1960)}).
<span class="limit">Limit: random error in the 1960 estimates can create this pattern by itself.
Starting from 1970, the link is weaker (β = {signed(slope_1970)}).</span></p>
<h3>Even so, places have spread further apart since 1980</h3>
<p>The spread (the standard deviation of the log of relative wealth) rose from {signed(spread[1980])} in 1980 to
{signed(spread[2020])} in 2020. Both can be true: old gaps shrank, but places also rose or fell for reasons
their starting point doesn't predict, and that opened new gaps.
<span class="limit">Limit: estimation error adds to the spread.</span></p>
"""


PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sixty Years of American Wealth</title>
<style>
  body {{ margin: 0; background: white; color: #191919; line-height: 1.55;
         font: 16px/1.55 system-ui, "Segoe UI", Arial, sans-serif; }}
  main {{ max-width: 860px; margin: 0 auto; padding: 24px 16px 48px; }}
  h1 {{ font-size: 1.9rem; line-height: 1.2; margin: 0 0 8px; }}
  h2 {{ font-size: 1.3rem; margin: 40px 0 8px; }}
  h3 {{ font-size: 1.05rem; margin: 20px 0 4px; }}
  p {{ margin: 0 0 12px; max-width: 70ch; }}
  .limit, .note {{ color: #595959; }}
  .limit {{ display: block; margin-top: 4px; }}
  .no-data {{ display: inline-block; width: 14px; height: 14px; background: {no_data}; vertical-align: -2px; }}

  /* Show the slider and dropdown above the map, large enough to tap. */
  .vega-embed {{ flex-direction: column-reverse; }}
  .vega-bindings {{ display: flex; flex-wrap: wrap; gap: 8px 28px; margin: 12px 0; }}
  .vega-bind label {{ display: flex; align-items: center; gap: 8px; min-height: 40px; }}
  .vega-bind input[type=range] {{ width: 180px; height: 28px; accent-color: {accent}; }}
  .vega-bind select {{ font: inherit; padding: 6px; max-width: 240px; }}

  /* Let taps reach the map through the tooltip. */
  .vega-embed {{ user-select: none; -webkit-user-select: none; }}  /* no blue highlight on double-clicks */
  #vg-tooltip-element {{ pointer-events: none; }}
  /* On touchscreens a tooltip can get stuck; the values are above the trend. */
  @media (hover: none) {{ #vg-tooltip-element {{ display: none; }} }}

  /* One layout for computers and one for phones. The unused one is hidden this
     way because "display: none" would also blank the other layout's color key. */
  .phone {{ position: absolute; visibility: hidden; width: 0; height: 0; overflow: hidden; }}
  @media (max-width: 799px) {{
    .computer {{ position: absolute; visibility: hidden; width: 0; height: 0; overflow: hidden; }}
    .phone {{ position: static; visibility: visible; width: auto; height: auto; overflow: visible; }}
    #vg-tooltip-element {{ left: 8px !important; }}
  }}
</style>
</head>
<body>
<main>
<h1>Sixty Years of American Wealth</h1>
<p>Which U.S. labor markets kept up with national wealth from 1960 to 2020, and which fell behind?
Each area is a commuting zone, a group of counties where people live and work. A value of 100 matches the
national median household in that year.</p>
<p class="note">Move the slider to change the year. Click a zone, or choose one from the list, to see its trend.
<span class="no-data"></span> Gray means no data: {missing} zones in Alaska and Hawaii in 1960.</p>
<div class="computer">{computer}</div>
<div class="phone">{phone}</div>
{findings}
<h2>Methods and limits</h2>
<p>Relative wealth is a zone's median household net worth divided by the national median in the same year,
times 100. Dollar amounts are in 2019 dollars. The map uses 1990 commuting zones, each named after its
largest place. The findings count every zone equally.</p>
<p>Wealth here is <strong>estimated by a model, not observed</strong>. Values for 1960 to 1980 rely on models
built from survey data collected from 1989 onward. Small zones have few survey records, so their estimates are
noisier, and some neighboring zones share one estimate because the census reports them together. These are
patterns, not evidence of what caused them.</p>
<h2>Source</h2>
<p>Suss, J., Kemeny, T. and Connor, D. S. (2024). GEOWEALTH-US: Spatial wealth inequality data for the United
States, 1960–2020. <em>Scientific Data</em>, 11, 253.
<a href="https://doi.org/10.1038/s41597-024-03059-9">doi.org/10.1038/s41597-024-03059-9</a>.
Zone names: USDA Economic Research Service.</p>
<p>The estimates and boundaries come from the authors'
<a href="https://github.com/jhsuss/wealth-inequality">GitHub repository</a>, shared under the
<a href="https://www.gnu.org/licenses/gpl-3.0.html">GPL-3.0 license</a>. For this page, relative wealth was
calculated from them and the boundaries were simplified.</p>
</main>
</body>
</html>
"""


# The map on its own, for showing inside a slide. The page around it has the text.
SLIDE_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Relative wealth by commuting zone, 1960 to 2020</title>
<style>
  body {{ margin: 0; background: white; color: #191919; overflow: hidden;
         font: 15px/1.4 system-ui, "Segoe UI", Arial, sans-serif; }}
  .vega-embed {{ display: flex !important; flex-direction: column-reverse; width: 100%; height: 100vh; }}
  .vega-embed .chart-wrapper {{ flex: 1; min-height: 0; }}
  .vega-bindings {{ padding: 0 26px; }}  /* lines up with the map */
  .vega-bind label {{ display: flex; align-items: center; gap: 10px; min-height: 44px; }}
  .vega-bind input[type=range] {{ flex: 1; max-width: 320px; height: 32px; accent-color: {accent}; }}
  .vega-embed {{ user-select: none; -webkit-user-select: none; }}  /* no blue highlight on double-clicks */
  #vg-tooltip-element {{ pointer-events: none; }}
  @media (hover: none) {{ #vg-tooltip-element {{ display: none; }} }}
</style>
</head>
<body>{chart}</body>
</html>
"""


def save_page(path, page):
    path.parent.mkdir(exist_ok=True)
    path.write_text(page, encoding="utf-8")
    print(f"Saved {path.name}: {path.stat().st_size / 1e6:.2f} MB")


def main():
    table = pd.read_csv(PROCESSED / "wealth_by_zone.csv")
    results = pd.read_csv(PROCESSED / "results.csv")
    shapes = gpd.read_file(PROCESSED / "zones.geojson")

    alt.data_transformers.disable_max_rows()  # Altair stops at 5,000 rows by default
    map_data = build_map_data(table, shapes)
    trend = build_trend_data(table)
    missing = table["czone"].nunique() - (table["year"] == 1960).sum()

    page = PAGE.format(
        computer=chart_html(build_chart(map_data, trend, width=800), "computer-chart"),
        phone=chart_html(build_chart(map_data, trend, width=320), "phone-chart"),
        findings=build_findings(results), missing=missing, no_data=NO_DATA, accent=GREEN,
    )
    save_page(OUTPUT, page)
    save_page(SLIDE, SLIDE_PAGE.format(
        chart=chart_html(build_slide_chart(map_data), "slide-chart"), accent=GREEN
    ))


if __name__ == "__main__":
    main()
