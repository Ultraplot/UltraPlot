"""
Map projections and features
============================

Compare different map projections and add geographic features.

Why UltraPlot here?
-------------------
UltraPlot's :class:`~ultraplot.axes.GeoAxes` supports many projections via
``proj`` and makes adding features like land, ocean, and borders trivial
via :meth:`~ultraplot.axes.GeoAxes.format`.

Key functions: :py:func:`ultraplot.subplots`, :py:meth:`ultraplot.axes.GeoAxes.format`.

See also
--------
* :doc:`Geographic projections </projections>`
"""

import ultraplot as uplt

fig, axs = uplt.subplots(
    [[1, 1], [2, 3]],
    proj=["moll", "spstere", "lcc"],
    proj_kw={3: {"lon0": 15, "lat0": 50}},
    refwidth=4.8,
    share=0,
)

# Wada-inspired high-contrast archival palette. Keep land and ocean consistent.
axs.format(
    land=True,
    landcolor="#d8b48c",
    ocean=True,
    oceancolor="#c5dce2",
    coast=True,
    coastlinewidth=0.5,
    gridcolor="#24354c",
    gridalpha=0.28,
    labels=False,
)

axs[0].format(title="Mollweide", lonlines=60, latlines=30)
axs[1].format(title="South polar stereographic", boundinglat=-45)
axs[2].format(
    title="Lambert conformal",
    lonlim=(-10, 40),
    latlim=(32, 63),
    borders=True,
    borderscolor="#24354c",
    borderslinewidth=0.55,
)

fig.show()
