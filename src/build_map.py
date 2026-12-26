"""Phase 4: build the interactive page, plus a small map-only version.

Run from the project folder, after analyze.py:  python src/build_map.py

Altair draws the charts. src/controls.js runs the search, slider and play button.
"""

import json

import altair as alt
import geopandas as gpd
import pandas as pd
from shapely.geometry import MultiPolygon
from shapely.geometry.polygon import orient

from figures import COLOR_STEPS, DARK_GREEN, GREEN, GRID, MUTED, NO_DATA, TEXT, get_estimate
from prepare import PROCESSED, PROJECT

OUTPUT = PROJECT / "output" / "wealth_map.html"
SLIDE = PROJECT / "output" / "wealth_map_slide.html"  # small enough to show inside another page
CONTROLS = PROJECT / "src" / "controls.js"
YEARS = list(range(1960, 2021, 10))
COMPARE = "#A16207"  # dark gold, for the second area
BAND = "#E4EBDD"

# The four views. Each keeps one fixed color scale for every year, with "mid"
# halfway through the colors. Values past the ends get the end color.
METRICS = {
    "rel": {
        "label": "Wealth compared with the nation", "low": 40, "mid": 100, "high": 200,
        "ticks": [40, 70, 100, 150, 200], "title": "Relative wealth (national median = 100)",
        "trend": "Relative wealth over time",
        "note": "Dashed line: national median. Shaded: the middle half of areas.",
    },
    "change": {
        "label": "Change since 1960", "low": -80, "mid": 0, "high": 80,
        "ticks": [-80, -40, 0, 40, 80], "title": "Change in relative wealth since 1960 (points)",
        "trend": "Change in relative wealth since 1960",
        "note": "Dashed line: kept pace with the nation. Shaded: the middle half of areas.",
    },
    "gini": {
        "label": "Inequality within each area (Gini index)", "low": 0.60, "mid": 0.72, "high": 0.84,
        "ticks": [0.60, 0.66, 0.72, 0.78, 0.84], "title": "Wealth Gini index (higher means more unequal)",
        "trend": "Wealth Gini index over time",
        "note": "Dashed line: the whole nation. Shaded: the middle half of areas.",
    },
    "top10": {
        "label": "Share of wealth held by the richest 10%", "low": 0.40, "mid": 0.55, "high": 0.70,
        "ticks": [0.40, 0.47, 0.55, 0.63, 0.70], "title": "Share of each area's wealth held by its richest 10%",
        "trend": "Share held by the richest 10% over time",
        "note": "Dashed line: the whole nation. Shaded: the middle half of areas.",
    },
}


# --- Data for the page -------------------------------------------------------

def make_clockwise(shape):
    """Altair needs clockwise outer rings, or a zone can fill the whole map."""
    if shape.geom_type == "MultiPolygon":
        return MultiPolygon([orient(part, -1.0) for part in shape.geoms])
    return orient(shape, -1.0)


def build_shapes(table, shapes):
    """One map shape per zone, with its ID and name."""
    names = table[["czone", "name"]].drop_duplicates()
    zones = shapes.merge(names, on="czone")
    zones["geometry"] = zones.geometry.apply(make_clockwise)
    return zones.to_geo_dict()["features"]


def build_values(table):
    """One row per zone and year, with every number the page shows."""
    values = table[["czone", "year"]].copy()
    values["id"] = table["czone"].astype(str) + "-" + table["year"].astype(str)
    values["rel"] = table["relative_wealth"].round(3)
    values["med"] = table["median"].round(0)
    # 1 = wealthiest. Zones that share an estimate share a rank.
    values["rank"] = table.groupby("year")["relative_wealth"].rank(ascending=False, method="min").astype(int)
    start = table[table["year"] == 1960].set_index("czone")["relative_wealth"]
    values["start"] = table["czone"].map(start).round(3)
    values["change"] = (table["relative_wealth"] - table["czone"].map(start)).round(3)
    values["gini"] = table["gini"].round(4)
    values["top10"] = table["top10"].round(4)
    return values


def build_typical(values, national):
    """For each view and year: the middle half of zones, and the nation."""
    nation = national.set_index("year")
    lines = {"rel": 100, "change": 0, "gini": nation["national_gini"], "top10": nation["national_top10"]}
    parts = []
    for metric, line in lines.items():
        by_year = values.groupby("year")[metric]
        part = pd.DataFrame({"lower": by_year.quantile(0.25), "upper": by_year.quantile(0.75)}).round(4)
        part["nation"] = line
        parts.append(part.reset_index().assign(view=metric))
    return pd.concat(parts)


def to_records(table):
    """Rows as plain dictionaries, with missing values as None."""
    return json.loads(table.to_json(orient="records"))


# --- The charts --------------------------------------------------------------
# controls.js sets these parameters: the year, the view, areas a and b, and the
# ends and middle of the color scale.

def make_params():
    start = METRICS["rel"]
    return [
        alt.param(name="yr", value=2020), alt.param(name="metric", value="rel"),
        alt.param(name="a", value=32000), alt.param(name="b", value=-1),
        alt.param(name="low", value=start["low"]), alt.param(name="mid", value=start["mid"]),
        alt.param(name="high", value=start["high"]),
    ]


def pick_view(prefix=""):
    """A chart expression for the current view's column.

    It names every column, because the charts can't tell that the shorter
    datum[metric] depends on them, and would keep showing old values.
    """
    rel, change, gini, top10 = [f"datum.{prefix}{view}" for view in ["rel", "change", "gini", "top10"]]
    return f"(metric === 'rel' ? {rel} : metric === 'change' ? {change} : metric === 'gini' ? {gini} : {top10})"


def write_value(value):
    """A chart expression that writes a number in the current view's format."""
    return (
        f"(metric === 'top10' ? format({value}, '.0%') : metric === 'gini' ? format({value}, '.2f') : "
        f"abs({value}) < 0.5 ? '0' : replace(format({value}, metric === 'change' ? '+.0f' : '.0f'), '-', '\u2212'))"
    )


# The hover box: the area, the year, and only the numbers this view needs.
TOOLTIP = alt.expr(
    "isValid(datum.rel) ? ("
    "metric === 'rel' ? {'Area': datum.name, 'Year': '' + yr, 'Relative wealth': format(datum.rel, '.0f'), "
    "'Median wealth': format(datum.med, '$,.0f')} : "
    "metric === 'change' ? {'Area': datum.name, 'Year': '' + yr, 'Change since 1960': isValid(datum.change) ? "
    + write_value("datum.change") + " + ' points' : 'No data', 'Relative wealth': format(datum.rel, '.0f')} : "
    "metric === 'gini' ? {'Area': datum.name, 'Year': '' + yr, 'Gini index': format(datum.gini, '.2f')} : "
    "{'Area': datum.name, 'Year': '' + yr, 'Richest 10% hold': format(datum.top10, '.0%')}"
    ") : {'Area': datum.name, 'Year': '' + yr, 'Value': 'No data'}"
)


def set_style(chart, height="container"):
    """Every chart stretches to fill its place on the page."""
    return (
        chart.properties(width="container", height=height)
        .configure(font="system-ui, Segoe UI, Arial, sans-serif", background="transparent")
        .configure_view(stroke=None)
        .configure_scale(invalid={"color": {"value": NO_DATA}})
        .configure_axis(labelFontSize=12, titleFontSize=12, titleFontWeight="normal",
                        labelColor=MUTED, titleColor=MUTED, gridColor=GRID, domainColor=GRID,
                        tickColor=GRID)
    )


def build_map():
    base = (
        alt.Chart(alt.NamedData("zones"))
        .transform_calculate(
            czone="datum.properties.czone", name="datum.properties.name",
            id="datum.properties.czone + '-' + yr",
        )
        .transform_lookup(
            lookup="id",
            from_=alt.LookupData(alt.NamedData("values"), key="id",
                                 fields=["rel", "med", "change", "gini", "top10"]),
        )
        # Turn the shown value into a place on the color scale, from 0 to 1.
        .transform_calculate(shown=pick_view())
        .transform_calculate(
            place="!isValid(datum.shown) ? null : datum.shown < mid ? (datum.shown - low) / (mid - low) / 2 "
                  ": 0.5 + (datum.shown - mid) / (high - mid) / 2"
        )
    )
    steps = [i / (len(COLOR_STEPS) - 1) for i in range(len(COLOR_STEPS))]
    # invalid="show" keeps zones without data on the map, in the gray set above.
    colors = base.mark_geoshape(
        stroke="white", strokeWidth=0.15, invalid="show", tooltip=TOOLTIP
    ).encode(
        color=alt.Color("place:Q", legend=None, scale=alt.Scale(
            domain=steps, range=COLOR_STEPS, interpolate="rgb", clamp=True))
    )
    layers = [colors]
    for area, color in [("b", COMPARE), ("a", TEXT)]:
        # A white line under the colored one keeps the outline visible anywhere.
        chosen = base.transform_filter(f"datum.czone === {area}")
        layers.append(chosen.mark_geoshape(filled=False, stroke="white", strokeWidth=3.5))
        layers.append(chosen.mark_geoshape(filled=False, stroke=color, strokeWidth=1.5))
    return set_style(alt.layer(*layers).project("albersUsa").add_params(*make_params()))


def build_trend():
    """The chosen areas over time, against the nation and the middle half of zones."""
    x = alt.X("year:Q", title=None, scale=alt.Scale(domain=[1957, 2023], nice=False),
              axis=alt.Axis(values=YEARS, format="d", grid=False))

    def y(field):
        return alt.Y(field, title=None, scale=alt.Scale(zero=False, padding=14),
                     axis=alt.Axis(tickCount=5, labelExpr=write_value("datum.value")))

    typical = alt.Chart(alt.NamedData("typical")).transform_filter("datum.view === metric")
    band = typical.mark_area(color=BAND).encode(x=x, y=y("lower:Q"), y2="upper:Q")
    nation = typical.mark_line(color=MUTED, strokeDash=[6, 4], strokeWidth=1.5).encode(x=x, y=y("nation:Q"))
    chosen_year = typical.transform_filter("datum.year === yr").mark_rule(color="#c4c4c4").encode(x=x)

    areas = (
        alt.Chart(alt.NamedData("values"))
        .transform_filter("datum.czone === a || datum.czone === b")
        .transform_calculate(value=pick_view(), area="datum.czone === a ? 'a' : 'b'",
                             other="(datum.czone === a ? b : a) + '-' + datum.year")
        .transform_filter("isValid(datum.value)")
    )
    color = alt.Color("area:N", legend=None, scale=alt.Scale(domain=["a", "b"], range=[DARK_GREEN, COMPARE]))
    line = areas.mark_line(strokeWidth=2.5).encode(x=x, y=y("value:Q"), color=color)
    dots = areas.mark_circle(opacity=1, stroke="white").encode(
        x=x, y=y("value:Q"), color=color,
        size=alt.condition("datum.year === yr", alt.value(190), alt.value(65)),
    )
    # With two areas, the higher one is labeled above its line and the lower one below.
    labeled = areas.transform_lookup(
        lookup="other", from_=alt.LookupData(alt.NamedData("values"), key="id", fields=["rel", "change", "gini", "top10"]),
        as_=["o_rel", "o_change", "o_gini", "o_top10"],
    ).transform_calculate(
        text=write_value("datum.value"), rival=pick_view("o_"),
    ).transform_calculate(
        below="isValid(datum.rival) && (datum.value < datum.rival || "
              "(datum.value === datum.rival && datum.area === 'b'))",
    )
    labels = []
    for test, dy in [("!datum.below", -14), ("datum.below", 16)]:
        label = labeled.transform_filter(test).encode(x=x, y=y("value:Q"), text="text:N")
        # A white copy underneath keeps the number readable where a line crosses it.
        labels.append(label.mark_text(dy=dy, fontSize=12, fontWeight="bold", stroke="white", strokeWidth=4))
        labels.append(label.mark_text(dy=dy, fontSize=12, fontWeight="bold").encode(color=color))
    return set_style(alt.layer(band, nation, chosen_year, line, dots, *labels).add_params(*make_params()))


def build_scatter():
    """Every zone in 1960 against the chosen year, linked to the map."""
    limits = alt.Scale(type="log", domain=[17, 600], nice=False)
    ticks = [25, 50, 100, 200, 400]
    x = alt.X("start:Q", title="Relative wealth in 1960", scale=limits, axis=alt.Axis(values=ticks, format="d"))
    y = alt.Y("rel:Q", title="Relative wealth in chosen year", scale=limits, axis=alt.Axis(values=ticks, format="d"))
    dots = (
        alt.Chart(alt.NamedData("values"))
        .transform_filter("datum.year === yr && isValid(datum.start)")
        .transform_lookup(lookup="czone", from_=alt.LookupData(alt.NamedData("names"), key="czone", fields=["name"]))
    )
    tooltip = [
        alt.Tooltip("name:N", title="Area"), alt.Tooltip("start:Q", title="1960", format=".0f"),
        alt.Tooltip("rel:Q", title="Chosen year", format=".0f"),
    ]
    diagonal = alt.Chart(pd.DataFrame({"start": [17, 600], "rel": [17, 600]})).mark_line(
        color=MUTED, strokeDash=[6, 4], strokeWidth=1.5
    ).encode(x=x, y=y)
    everyone = dots.mark_circle(color=GREEN, size=30, opacity=0.4).encode(x=x, y=y, tooltip=tooltip)
    layers = [diagonal, everyone]
    for area, color in [("b", COMPARE), ("a", DARK_GREEN)]:
        chosen = dots.transform_filter(f"datum.czone === {area}")
        layers.append(chosen.mark_circle(color=color, size=190, opacity=1, stroke="white", strokeWidth=2)
                      .encode(x=x, y=y, tooltip=tooltip))
    return set_style(alt.layer(*layers).add_params(*make_params()))


def build_script(specs, data):
    """Everything controls.js needs, followed by controls.js itself."""
    page = {"specs": specs, "data": data, "metrics": METRICS}
    text = json.dumps(page, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return f"const PAGE = {text};\n{CONTROLS.read_text(encoding='utf-8')}"


# --- The words around the charts ---------------------------------------------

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
<div class="columns three">
<div><h3>A place's 1960 rank only partly predicts its 2020 rank</h3>
<p>The rank correlation is {signed(persistence)}, where 1 would mean the same order in both years.
<span class="limit">Limit: error in the estimates tends to make this link look weaker than it was.</span></p></div>
<div><h3>Poorer places gained ground on average</h3>
<p>Zones that started 10% higher in 1960 grew about {abs(slope_1960) * 10:.0f}% less by 2020, relative to the
nation (β = {signed(slope_1960)}).
<span class="limit">Limit: random error in the 1960 estimates can create this pattern by itself.
Starting from 1970, the link is weaker (β = {signed(slope_1970)}).</span></p></div>
<div><h3>Even so, places have spread further apart since 1980</h3>
<p>The spread (the standard deviation of the log of relative wealth) rose from {signed(spread[1980])} in 1980 to
{signed(spread[2020])} in 2020. Both can be true: old gaps shrank, but places also rose or fell for reasons
their starting point doesn't predict, and that opened new gaps.
<span class="limit">Limit: estimation error adds to the spread.</span></p></div>
</div>
"""


# Styles and controls that both pages use.
SHARED_STYLE = """
  .player { display: flex; align-items: flex-start; gap: 14px; }
  .player button { font: inherit; font-size: 14px; min-width: 92px; min-height: 40px; cursor: pointer;
                   color: white; background: #14532D; border: 0; border-radius: 6px; }
  .player button:hover { background: #15803D; }
  .player button:focus-visible, input:focus-visible, select:focus-visible { outline: 3px solid #EAB308; outline-offset: 1px; }
  .slider { flex: 1; max-width: 420px; }
  .slider input { display: block; width: 100%; height: 24px; margin: 0; accent-color: #15803D; cursor: pointer; }
  #ticks { display: flex; justify-content: space-between; font-size: 12px; color: #666; }
  #ticks span { width: 0; display: flex; justify-content: center; }
  .slider { padding: 0 12px; }
  #ticks { padding: 0 8px; }
  #year-now { font-size: 26px; line-height: 40px; font-weight: 700; min-width: 62px; font-variant-numeric: tabular-nums; }
  .chart { width: 100%; user-select: none; -webkit-user-select: none; }
  .chart path[aria-roledescription=geoshape], .chart .mark-symbol path { cursor: pointer; }
  .key { position: relative; max-width: 420px; padding: 0 0 20px; font-size: 12px; color: #666; }
  .key-bar { height: 12px; margin-top: 4px; background: linear-gradient(to right, COLORS); }
  #key-ticks span { position: absolute; bottom: 0; transform: translateX(-50%); white-space: nowrap; }
  #key-ticks span:first-child { transform: none; }
  #key-ticks span:last-child { transform: translateX(-100%); }
  .under-map { display: flex; justify-content: space-between; align-items: flex-end; gap: 4px 20px; flex-wrap: wrap; }
  .key { flex: 1 1 260px; }
  #no-data { font-size: 11px; color: #8a8a8a; }
  @media (max-width: 420px) {
    #ticks span:nth-child(even), #key-ticks span:nth-child(even) { visibility: hidden; }
  }
  [hidden] { display: none !important; }
  /* On touchscreens a tooltip can get stuck; the values are also shown as text. */
  #vg-tooltip-element { pointer-events: none; }
  @media (hover: none) { #vg-tooltip-element { display: none; } }
""".replace("COLORS", ", ".join(COLOR_STEPS))

LIBRARIES = "\n".join(
    f'<script src="https://cdn.jsdelivr.net/npm/{name}"></script>'
    for name in ["vega@6", "vega-lite@6.4.1", "vega-embed@7"]
)

PLAYER = """<div class="player">
<button type="button" id="play">\u25B6 Play</button>
<div class="slider"><input type="range" id="year" min="1960" max="2020" step="10" value="2020" aria-label="Year"><div id="ticks" aria-hidden="true"></div></div>
<output id="year-now" for="year"></output>
</div>"""

UNDER_MAP = """<div class="under-map">
<div class="key"><span id="key-title"></span><div class="key-bar"></div><div id="key-ticks"></div></div>
<span id="no-data">Gray: 13 Alaska and Hawaii areas without 1960 data</span>
</div>"""


def build_figure(label, field):
    return (
        f'<div><dt>{label}</dt><dd data-area="a" data-field="{field}"></dd>'
        f'<dd class="second" data-area="b" data-field="{field}"></dd></div>'
    )


FIGURES = "\n".join(build_figure(label, field) for label, field in [
    ("Relative wealth", "rel"), ("Median wealth", "med"), ("Rank (1 = wealthiest)", "rank"),
    ("Points since 1960", "change"), ("Gini index", "gini"), ("Richest 10% hold", "top10"),
])

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sixty Years of American Wealth</title>
{libraries}
<style>
  body {{ margin: 0; background: white; color: #191919; font: 16px/1.55 system-ui, "Segoe UI", Arial, sans-serif; }}
  main {{ max-width: 960px; margin: 0 auto; padding: 24px 16px 24px; }}
  h1 {{ font-size: 1.9rem; line-height: 1.2; margin: 0 0 8px; }}
  h2 {{ font-size: 1.3rem; margin: 28px 0 8px; }}
  h3 {{ font-size: 1.05rem; margin: 0 0 4px; }}
  p {{ margin: 0 0 12px; max-width: 70ch; }}
  .limit, .note {{ color: #595959; }}
  .limit {{ display: block; margin-top: 4px; }}
{shared}
  .choices {{ display: grid; grid-template-columns: 1fr 1fr 1.35fr; gap: 12px 16px; margin: 18px 0 14px; }}
  .choices label {{ display: block; font-size: 13px; color: #595959; margin-bottom: 3px; }}
  .choices input, .choices select {{ box-sizing: border-box; width: 100%; height: 40px; font: inherit; font-size: 15px;
    padding: 0 10px; color: #191919; background: white; border: 1px solid #b5b5b5; border-radius: 6px; }}
  .choices div {{ position: relative; }}
  #clear-b {{ position: absolute; right: 4px; bottom: 4px; width: 32px; height: 32px; font-size: 18px; border: 0;
             background: white; color: #595959; cursor: pointer; }}
  #search-message {{ min-height: 1.4em; margin: 0; font-size: 13px; color: #9A3412; }}
  #map {{ aspect-ratio: 1.6; }}
  .areas {{ display: flex; flex-wrap: wrap; gap: 2px 24px; margin: 28px 0 10px; font-size: 1.3rem; font-weight: 700; }}
  .areas span::before {{ content: ""; display: inline-block; width: 12px; height: 12px; margin-right: 8px; border-radius: 50%; background: #14532D; }}
  .areas .second::before {{ background: {compare}; }}
  .figures {{ display: grid; grid-template-columns: repeat(6, auto); gap: 14px 20px; margin: 0 0 20px; }}
  .figures dt {{ font-size: 12px; color: #595959; }}
  .figures dd {{ margin: 0; font-size: 1.3rem; line-height: 1.3; font-weight: 700; color: #14532D; font-variant-numeric: tabular-nums; }}
  .figures .second {{ color: {compare}; }}
  .pair {{ display: grid; grid-template-columns: 1.35fr 1fr; gap: 24px 32px; }}
  .pair > div {{ min-width: 0; }}
  .pair h3 {{ margin: 0; }}
  .pair p {{ font-size: 13px; color: #595959; margin: 0 0 6px; min-height: 2.9em; }}
  #trend, #scatter {{ height: 330px; }}
  .terms {{ display: grid; grid-template-columns: 1fr 1fr; gap: 8px 32px; margin-top: 18px; font-size: 14px; color: #595959; }}
  .terms p {{ margin: 0; }}
  .terms strong {{ color: #191919; }}
  .columns {{ display: grid; gap: 0 32px; font-size: 15px; }}
  .columns h3 {{ line-height: 1.35; }}
  .three {{ grid-template-columns: repeat(3, 1fr); }}
  .two {{ grid-template-columns: 1.35fr 1fr; }}
  @media (max-width: 760px) {{
    .choices, .pair, .terms, .columns {{ grid-template-columns: 1fr; }}
    .pair p {{ min-height: 0; }}
    .figures {{ grid-template-columns: repeat(2, 1fr); }}
    #trend {{ height: 270px; }}
  }}
  @media (max-width: 480px) {{
    .player {{ gap: 6px; }}
    .player button {{ min-width: 80px; }}
    #year-now {{ font-size: 20px; min-width: 46px; }}
    #ticks {{ font-size: 11px; }}
  }}
</style>
</head>
<body>
<main>
<h1>Sixty Years of American Wealth</h1>
<p>Which U.S. labor markets kept up with national wealth from 1960 to 2020, and which fell behind?
Press play to watch the years go by, or click any area on the map to see its numbers.</p>

<div class="choices">
<div><label for="search-a">Find an area</label><input id="search-a" list="area-names" autocomplete="off" placeholder="Type a city"></div>
<div><label for="search-b">Compare with</label><input id="search-b" list="area-names" autocomplete="off" placeholder="Type a second city"><button type="button" id="clear-b" aria-label="Remove the comparison" hidden>&times;</button></div>
<div><label for="metric">Show on the map</label><select id="metric">{options}</select></div>
</div>
<datalist id="area-names"></datalist>
{player}
<p id="search-message" role="status"></p>
<div id="map" class="chart"></div>
{under_map}

<div class="areas"><span data-name="a"></span><span class="second" data-name="b" hidden></span></div>
<dl class="figures">
{figures}
</dl>
<div class="pair">
<div><h3 id="trend-title"></h3><p id="trend-note"></p><div id="trend" class="chart"></div></div>
<div><h3>1960 against <span data-year></span></h3><p>Each dot is an area. Above the dashed line, it gained on the nation. Click a dot to choose it.</p><div id="scatter" class="chart"></div></div>
</div>
<div class="terms">
<p><strong>Relative wealth</strong> is an area's median household wealth compared with the national median that year,
set to 100. A value of 120 means 20% above the nation, and 80 means 20% below.</p>
<p><strong>Dollar amounts</strong> are in 2019 dollars: they are adjusted for inflation, so 1960 and 2020 can be
compared fairly.</p>
<p><strong>The Gini index</strong> measures how unevenly wealth is spread within an area, from 0 (everyone has the
same) towards 1 (one household has everything).</p>
<p><strong>Richest 10% hold</strong> is the share of an area's total wealth owned by its richest tenth of
households.</p>
</div>
{findings}
<div class="columns two">
<div><h2>Methods and limits</h2>
<p>Each area is a commuting zone, a group of counties where people live and work, named after its largest place.
Wealth means household net worth. The map uses 1990 commuting zones, and the findings count every zone equally.</p>
<p>Wealth here is <strong>estimated by a model, not observed</strong>. Values for 1960 to 1980 rely on models
built from survey data collected from 1989 onward. Small zones have few survey records, so their estimates are
noisier, and some neighboring zones share one estimate because the census reports them together. These are
patterns, not evidence of what caused them.</p>
</div>
<div><h2>Source</h2>
<p>Suss, J., Kemeny, T. and Connor, D. S. (2024). GEOWEALTH-US: Spatial wealth inequality data for the United
States, 1960–2020. <em>Scientific Data</em>, 11, 253.
<a href="https://doi.org/10.1038/s41597-024-03059-9">doi.org/10.1038/s41597-024-03059-9</a>.
Zone names: USDA Economic Research Service.</p>
<p>The estimates and boundaries come from the authors'
<a href="https://github.com/jhsuss/wealth-inequality">GitHub repository</a>, shared under the
<a href="https://www.gnu.org/licenses/gpl-3.0.html">GPL-3.0 license</a>. For this page, relative wealth was
calculated from them and the boundaries were simplified.</p></div>
</div>
</main>
<script>
{script}
</script>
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
{libraries}
<style>
  body {{ margin: 0; height: 100vh; display: flex; flex-direction: column; background: white; color: #191919;
         overflow: hidden; font: 15px/1.4 system-ui, "Segoe UI", Arial, sans-serif; }}
{shared}
  #map {{ flex: 1; min-height: 0; }}
  .area {{ margin: 8px 0 4px; }}
  .under-map {{ min-height: 52px; }}
  @media (max-width: 420px) {{
    .player {{ gap: 4px; }}
    .player button {{ min-width: 76px; }}
    #year-now {{ font-size: 18px; min-width: 42px; }}
    #ticks {{ font-size: 10px; }}
  }}
</style>
</head>
<body>
{player}
<div class="area"><strong data-name="a"></strong><br><span data-area="a" data-field="rel"></span>
(median wealth <span data-area="a" data-field="med"></span>)</div>
<div id="map" class="chart"></div>
{under_map}
<script>
{script}
</script>
</body>
</html>
"""


def save_page(path, page):
    path.parent.mkdir(exist_ok=True)
    path.write_text(page, encoding="utf-8")
    print(f"Saved {path.name}: {path.stat().st_size / 1e6:.2f} MB")


def main():
    table = pd.read_csv(PROCESSED / "wealth_by_zone.csv")
    national = pd.read_csv(PROCESSED / "national.csv")
    results = pd.read_csv(PROCESSED / "results.csv")
    shapes = gpd.read_file(PROCESSED / "zones.geojson")

    zones = build_shapes(table, shapes)
    values = build_values(table)
    data = {
        "zones": zones,
        "values": to_records(values),
        "typical": to_records(build_typical(values, national)),
        "names": to_records(table[["czone", "name"]].drop_duplicates()),
    }
    specs = {"map": build_map().to_dict(), "trend": build_trend().to_dict(), "scatter": build_scatter().to_dict()}
    save_page(OUTPUT, PAGE.format(
        libraries=LIBRARIES, shared=SHARED_STYLE, compare=COMPARE, player=PLAYER, under_map=UNDER_MAP,
        options="".join(f'<option value="{key}">{view["label"]}</option>' for key, view in METRICS.items()),
        figures=FIGURES, findings=build_findings(results), script=build_script(specs, data),
    ))

    # The slide needs only the map and two of the numbers.
    small = {"zones": zones, "values": to_records(values[["czone", "year", "id", "rel", "med"]])}
    save_page(SLIDE, SLIDE_PAGE.format(
        libraries=LIBRARIES, shared=SHARED_STYLE, player=PLAYER, under_map=UNDER_MAP,
        script=build_script({"map": specs["map"]}, small),
    ))


if __name__ == "__main__":
    main()
