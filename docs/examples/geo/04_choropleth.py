"""
Simple choropleth
=================

Map synthetic values for southern Africa and hatch the country with missing data.

Why UltraPlot here?
-------------------
UltraPlot now exposes :meth:`~ultraplot.axes.GeoAxes.choropleth`, so you can
draw country-level thematic maps from plain ISO-style identifiers while using
the same concise colorbar and formatting API used elsewhere in the library.

Key functions: :py:func:`ultraplot.subplots`, :py:meth:`ultraplot.axes.GeoAxes.choropleth`.

See also
--------
* :doc:`Geographic projections </projections>`
"""

import numpy as np

import ultraplot as uplt

country_values = {
    "AGO": 1.2,
    "ZMB": 2.4,
    "MWI": 2.9,
    "MOZ": 1.5,
    "ZWE": 3.1,
    "BWA": np.nan,
    "NAM": 3.4,
    "ZAF": 2.0,
    "LSO": 3.3,
    "SWZ": 2.7,
    "MDG": 2.6,
}

fig, ax = uplt.subplots(proj="cyl", refwidth=4)

# Wada-inspired high-contrast archival palette.
ax.choropleth(
    country_values,
    country=True,
    cmap=("#f4d98c", "#c95b2b", "#1f4e45"),
    edgecolor="white",
    linewidth=0.7,
    colorbar="b",
    colorbar_kw={"label": "Index value"},
    missing_kw={"facecolor": "#d98a1c", "hatch": "//", "edgecolor": "white"},
)

ax.format(
    title="Southern Africa",
    lonlim=(8, 52),
    latlim=(-36, -4),
    ocean=True,
    oceancolor="#4b6b88",
    grid=False,
    labels=False,
)

fig.show()
