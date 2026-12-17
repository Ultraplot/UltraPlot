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

# Sanzo Wada, combination 339. Keep the land and ocean colours consistent.
axs.format(
    land=True,
    landcolor="#d8a37b",
    ocean=True,
    oceancolor="#a5c8d1",
    gridcolor="#40456a",
    gridalpha=0.25,
    labels=False,
)

axs[0].format(title="Mollweide", lonlines=60, latlines=30)
axs[1].format(title="South polar stereographic", boundinglat=-45)
axs[2].format(
    title="Lambert conformal",
    lonlim=(-10, 40),
    latlim=(32, 63),
    borders=True,
    borderscolor="#40456a",
    borderslinewidth=0.5,
)

fig.show()
