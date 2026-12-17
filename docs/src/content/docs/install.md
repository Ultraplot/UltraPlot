---
title: "Installation"
description: "Install UltraPlot via pip, conda-forge, or from source, including optional dependencies."
section: "Getting started"
order: 5
---
Ultraplot is published on [PyPi](https://pypi.org/project/ultraplot/) and [conda-forge](https://conda-forge.org). It can be installed with `pip` or `conda` as follows:

```bash
pip install ultraplot
conda install -c conda-forge ultraplot
```

For astronomical images with sky coordinates, install the `astro` extra.

```bash
pip install 'ultraplot[astro]'
```

pyCirclize-based plots require the optional `circos` extra:

```bash
pip install 'ultraplot[circos]'
```

The `docs` extra also includes Astropy and pyCirclize for building the documentation.

Use `all` to install the `astro`, `circos`, `docs`, and `stats` extras together.

```bash
pip install 'ultraplot[all]'
```

Likewise, an existing installation of ultraplot can be upgraded to the latest version with:

```bash
pip install --upgrade ultraplot
conda upgrade ultraplot
```

To install a development version of ultraplot, you can use `pip install git+https://github.com/ultraplot/ultraplot.git` or clone the repository and run `pip install -e .` inside the `ultraplot` folder.

ultraplot's only hard dependency is [matplotlib](https://matplotlib.org/). The *soft* dependencies are [astropy](https://docs.astropy.org/en/stable/), [cartopy](https://cartopy.readthedocs.io/stable/), [basemap](https://matplotlib.org/basemap/index.html), [xarray](http://xarray.pydata.org), and [pandas](https://pandas.pydata.org). See the documentation for details.
