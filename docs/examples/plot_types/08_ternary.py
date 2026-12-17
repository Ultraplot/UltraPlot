"""
Ternary Plots
=============
Ternary plots display the proportions of three components that sum to a
constant and are widely used in geology, chemistry, materials science, and
ecology. UltraPlot integrates with ``mpltern`` so ternary axes support
``ax.format()``, color-coded component axes, barycentric ``text()`` and
``annotate()``, automatic legends, and on-the-fly colorbars.

Why UltraPlot here?
-------------------
With UltraPlot you can configure ternary axis labels, limits, percentage
formatters, major/minor grids, color-coded spines, and outer guides in one
``format()`` call, and use ``ax.legend()``, ``ax.text(t, l, r, s)``, and
``ax.annotate(..., xy=(t, l, r))`` directly on the axes.

See also
--------
* :ref:`External axes containers <ug_external_axes>`
"""

# %%
import numpy as np
from mpltern.datasets import get_shanon_entropies, get_spiral

import ultraplot as uplt

t, l, r, v = get_shanon_entropies()

fig, axs = uplt.subplots(
    ncols=2,
    projection="ternary",
    projection_kw={1: {}, 2: {"ternary_sum": 100.0}},
    refwidth=3.2,
    wspace=2.5,
)

# Panel A: continuous ternary field with on-the-fly colorbar and equi-t reference line
ax = axs[0]
ax.tripcolor(
    t,
    l,
    r,
    v,
    cmap="lapaz_r",
    shading="flat",
    vmin=0.0,
    vmax=1.0,
    colorbar="b",
    colorbar_kw={"title": "Shannon entropy", "length": 0.65},
)
ax.plot(*get_spiral(), color="white", lw=1.25)
ax.axtline(0.5, color="white", ls="--", lw=1.0, alpha=0.85)
ax.text(
    0.5,
    0.25,
    0.25,
    "t = 0.5",
    color="white",
    ha="center",
    va="center",
    border=True,
    bordercolor="black",
)
ax.format(
    title="Shannon Entropy Field",
    tlabel="Top",
    llabel="Left",
    rlabel="Right",
    labelposition="tick1",
    labelrotationmode="axis",
)

# Panel B: multi-group compositional scatter with color-coded percentage axes & legend
ax = axs[1]
rng = np.random.default_rng(19680801)
for alpha, label in (
    ((5.0, 2.0, 2.0), "Phase A"),
    ((2.0, 5.0, 2.0), "Phase B"),
    ((2.0, 2.0, 5.0), "Phase C"),
):
    pts = rng.dirichlet(alpha, size=18) * 100.0
    ax.scatter(pts[:, 0], pts[:, 1], pts[:, 2], s=30, alpha=0.7, label=label)
ax.annotate(
    "Centroid",
    xy=(33.3, 33.3, 33.3),
    xytext=(70.0, 15.0, 15.0),
    ha="center",
    border=True,
    arrowprops=dict(arrowstyle="->", color="black", lw=1.0),
)
ax.format(
    title="Compositional Clusters",
    tlabel="A (%)",
    llabel="B (%)",
    rlabel="C (%)",
    tcolor="#0f766e",
    lcolor="#c2593f",
    rcolor="#3255a4",
    locator=20,
    formatter="%.0f%%",
    grid=True,
    gridminor=True,
    gridalpha=0.35,
    gridminoralpha=0.18,
    tickdir="in",
)
ax.legend()

fig.format(abc="A.")
fig.show()
