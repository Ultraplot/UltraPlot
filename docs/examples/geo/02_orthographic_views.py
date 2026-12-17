"""
Orthographic comparison
=======================

Two orthographic views of the same signal to emphasize projection control.

Why UltraPlot here?
-------------------
UltraPlot handles multiple projections in one figure with a consistent API
and shared formatting calls. This makes side-by-side map comparisons simple.

Key functions: :py:func:`ultraplot.figure.Figure.subplot`, :py:meth:`ultraplot.axes.GeoAxes.format`.

See also
--------
* :doc:`Geographic projections </projections>`
"""

import cartopy.crs as ccrs
import numpy as np

import ultraplot as uplt

lon = np.linspace(-180, 180, 220)
lat = 26 * np.sin(np.deg2rad(lon * 2))

fig = uplt.figure(refwidth=3, share=0)
ax1 = fig.subplot(121, proj="ortho", proj_kw={"lon0": -100, "lat0": 35})
ax2 = fig.subplot(122, proj="ortho", proj_kw={"lon0": 80, "lat0": -15})

# Sanzo Wada, combination 345.
for ax, title in zip([ax1, ax2], ["Western Hemisphere", "Eastern Hemisphere"]):
    ax.plot(lon, lat, transform=ccrs.PlateCarree(), lw=2, color="#793327")
    ax.format(
        lonlines=60,
        latlines=30,
        title=title,
        land=True,
        ocean=True,
        oceancolor="#bce4e5",
        landcolor="#62c6bf",
        gridcolor="#6450a1",
        gridalpha=0.25,
    )

fig.format(suptitle="Orthographic views of a global track")

fig.show()
