# Sixty Years of American Wealth

Which U.S. labor markets kept up with national wealth from 1960 to 2020, and which fell behind?

This project is in progress. It will contain a clean dataset, a statistical analysis with figures, and an interactive map, all built in Python.

## Raw data

The raw files are not stored in Git. Download them into `data/raw/`:

- From the [GEOWEALTH-US repository](https://github.com/jhsuss/wealth-inequality): `data/wealth_inequality.Rdata`, and `cz1990.shp`, `cz1990.shx`, `cz1990.dbf`, `cz1990.prj` and `cz1990.qpj` from `shapefiles/`
- From the [USDA commuting zones page](https://www.ers.usda.gov/data-products/commuting-zones-and-labor-market-areas): the "1980 and 1990 commuting zones and labor market areas" file

## Setup

You need [Anaconda or Miniconda](https://www.anaconda.com/download). In Anaconda Prompt, from this folder, run:

```text
conda create -n wealth-map --override-channels -c defaults python=3.14 pandas=3.0.6 numpy=2.5.4 geopandas=1.2.0 shapely=2.1.2 scipy=1.18.1 matplotlib=3.11.2 seaborn=0.13.2 altair=6.3.0 pytest=9.1.1 xlrd=2.0.2 pip
conda activate wealth-map
python -m pip install rdata==1.1.0
```

`requirements.txt` records the versions used. Install the compiled libraries with conda, as above, rather than with `pip install -r requirements.txt`: on some Windows computers, Application Control blocks the pip versions of Altair's dependencies.
