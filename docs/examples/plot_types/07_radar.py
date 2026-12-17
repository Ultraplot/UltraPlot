"""
Radar chart
===========

Compare two products on six criteria, with each spoke running from zero at the
centre to five at the outer edge.

Key function: :py:meth:`ultraplot.axes.PlotAxes.radar_chart`.
"""

import pandas as pd

import ultraplot as uplt

data = pd.DataFrame(
    {
        "Design": [4.6, 2.7],
        "Speed": [3.4, 4.5],
        "Reliability": [1.8, 3.6],
        "Support": [3.2, 4.1],
        "Value": [4.4, 2.0],
        "Usability": [3.7, 2.9],
    },
    index=["Model A", "Model B"],
)

fig, ax = uplt.subplots(proj="polar", refwidth=3.6)
# Wada-inspired high-contrast archival palette.
ax.radar_chart(
    data,
    vmin=0,
    vmax=5,
    fill=True,
    cmap={"Model A": "#b82942", "Model B": "#1f6a6d"},
    marker_size=0,
    show_grid_label=False,
    grid_interval_ratio=0.2,
    grid_line_kw={"color": "#24354c", "ls": "solid", "alpha": 0.4},
    line_kw_handler=lambda name: {"lw": 1.8},
    label_kw_handler=lambda name: {"size": 10},
)
ax.format(title="Product scores out of five")
ax.legend(loc="bottom", frame=False)
fig.show()
