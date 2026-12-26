# Sixty Years of American Wealth

Which U.S. labor markets kept up with national wealth from 1960 to 2020, and which fell behind?

This project maps the wealth of 741 local labor markets in each census year from 1960 to 2020, measures how much their order changed, and presents the results in an interactive page.

![Maps of relative wealth in 1960, 1980, 2000 and 2020](figures/1_maps.png)

## The interactive map

The **[interactive map](https://jonathandxu.github.io/projects/wealth-map.html)** is online, and the same page is in `output/wealth_map.html`. It loads its chart library from the internet. It has:

- a play button and slider that move through the years from 1960 to 2020
- a search for any area, with a second area for comparison
- four views: relative wealth, change since 1960, the Gini index and the share held by the richest 10%
- a scatter plot of every area in 1960 against the chosen year, linked to the map

## What the data shows

| Finding | Estimate (95% interval) | Limit |
|---|---|---|
| A place's 1960 rank only partly predicts its 2020 rank | Rank correlation 0.47 (0.41 to 0.53) | Error in the estimates tends to make this link look weaker than it was |
| Poorer places gained ground on average | β = −0.47 (−0.56 to −0.39) from 1960; −0.29 (−0.37 to −0.21) from 1970 | Random error in the starting year can create this pattern by itself |
| Places have spread further apart since 1980 | Standard deviation of log relative wealth: 0.29 in 1980, 0.37 in 2020 | Estimation error adds to the spread |

The last two can both be true: old gaps shrank, while places rose or fell for reasons their starting point doesn't predict. These are patterns, not evidence of what caused them.

## Data

- **Wealth and boundaries:** GEOWEALTH-US (Suss, Kemeny and Connor, 2024), with estimates for 741 commuting zones in each census year from 1960 to 2020. A commuting zone is a group of counties where people live and work.
- **Zone names:** USDA Economic Research Service. Each zone is named after its largest place.
- **Missing data:** 13 zones in Alaska and Hawaii have no 1960 estimate. They are left blank, not filled in.

## Methods

- **Relative wealth (R):** a zone's median household net worth divided by the national median in the same year, times 100. A value of 100 matches the nation.
- **Persistence:** the Spearman rank correlation between a zone's relative wealth in the first and last year.
- **Catch-up:** β from a regression of ln(R in 2020 / R in the starting year) on ln(R in the starting year). Below zero means poorer zones gained ground on average.
- **Spread:** the standard deviation of ln(R) across zones.
- **Inequality:** the wealth Gini index and the share held by the richest 10%, as published by the authors. The page shows them but the findings above don't use them.
- **Uncertainty:** 95% BCa bootstrap intervals from 5,000 resamples of zones.
- **Checks:** every result is repeated with zones weighted by households, and with zones that share an estimate counted once. All versions are in `data/processed/results.csv`.

## Limits

- Wealth is **estimated by a model, not observed**. Values for 1960 to 1980 rely on models built from survey data collected from 1989 onward.
- Some neighboring zones share one estimate because the census reports them together. Small zones have few survey records, so their estimates are noisier.
- The intervals leave out error in the wealth model and similarity between neighboring zones, so the real uncertainty is larger.
- The main results count every zone equally, whatever its population.

## Reproducing the results

### Raw data

The raw files are not stored in Git. The code reads them from `data/raw/`, and they come from two places:

- The [GEOWEALTH-US repository](https://github.com/jhsuss/wealth-inequality): `data/wealth_inequality.Rdata`, and `cz1990.shp`, `cz1990.shx`, `cz1990.dbf`, `cz1990.prj` and `cz1990.qpj` from `shapefiles/`
- The [USDA commuting zones page](https://www.ers.usda.gov/data-products/commuting-zones-and-labor-market-areas): the "1980 and 1990 commuting zones and labor market areas" file

### Python environment

The project runs in a conda environment from [Anaconda or Miniconda](https://www.anaconda.com/download), created with:

```text
conda create -n wealth-map --override-channels -c defaults python=3.14 pandas=3.0.6 numpy=2.5.4 geopandas=1.2.0 shapely=2.1.2 scipy=1.18.1 matplotlib=3.11.2 seaborn=0.13.2 altair=6.3.0 pytest=9.1.1 xlrd=2.0.2 pip
conda activate wealth-map
python -m pip install rdata==1.1.0
```

`requirements.txt` records the versions used. The compiled libraries come from conda rather than pip because Application Control on some Windows computers blocks the pip versions of Altair's dependencies.

### Steps

Each script uses the files saved by the ones before it, and the tests check the finished data, results and map:

```text
python src/prepare.py
python src/analyze.py
python src/figures.py
python src/build_map.py
python -m pytest
```

| Step | What it makes |
|---|---|
| `prepare.py` | `data/processed/wealth_by_zone.csv`, `national.csv` and `zones.geojson` |
| `analyze.py` | `data/processed/results.csv` |
| `figures.py` | Four figures in `figures/`, each as PNG and SVG |
| `build_map.py` | `output/wealth_map.html`, and `output/wealth_map_slide.html`, a map-only version that appears on my website |

Altair draws the charts. `src/controls.js` holds the JavaScript for the search, slider and play button, and `build_map.py` copies it into the pages.

## Citation and licenses

Suss, J., Kemeny, T. and Connor, D. S. (2024). GEOWEALTH-US: Spatial wealth inequality data for the United States, 1960–2020. *Scientific Data*, 11, 253. https://doi.org/10.1038/s41597-024-03059-9

- **Estimates and boundaries:** downloaded from the authors' [GitHub repository](https://github.com/jhsuss/wealth-inequality), which carries the [GPL-3.0 license](https://www.gnu.org/licenses/gpl-3.0.html). The processed files here are changed versions: columns were selected, relative wealth was calculated and boundaries were simplified.
- **Official archive:** the authors also publish the data at [ICPSR](https://doi.org/10.3886/E192306). Its terms were not checked for this project, which doesn't use that copy.
- **Zone names:** USDA Economic Research Service, a U.S. government source.
- **Article:** CC BY 4.0.
- **This project:** shared under the [GPL-3.0 license](LICENSE), the same license as the authors' repository.

This project was built in Python, with a small JavaScript file for the page controls.
