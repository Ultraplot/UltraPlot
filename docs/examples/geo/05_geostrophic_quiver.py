"""
Geostrophic wind quiver on a map
================================

500 hPa geopotential height contours, regridded geostrophic wind vectors,
speed-colored quivers, and reference keys on a Lambert Conformal map.

Why UltraPlot here?
-------------------
On :class:`~ultraplot.axes.GeoAxes`, UltraPlot defaults to a
``PlateCarree`` data transform for ``contourf``, ``contour``, and ``quiver``,
handles map extents and gridlines through :meth:`~ultraplot.axes.GeoAxes.format`,
and aligns panel-level colorbars automatically. Combining Cartopy's
``regrid_shape`` with magnitude masking and a framed ``quiverkey`` yields
publication-ready synoptic maps with minimal boilerplate.

Key functions: :py:meth:`ultraplot.axes.PlotAxes.quiver`,
:py:meth:`ultraplot.axes.PlotAxes.contourf`,
:py:meth:`ultraplot.axes.GeoAxes.format`.

See also
--------
* :doc:`Geographic projections </projections>`
* :doc:`2D plot types </2dplots>`
"""

import matplotlib.patches as mpatches
import numpy as np

import ultraplot as uplt

# Synthetic North Atlantic 500 hPa geopotential height field (meters).
# Pad the lon/lat grid beyond the Lambert Conformal viewport so the map fills edge-to-edge.
lon = np.linspace(-115, 55, 171)
lat = np.linspace(12, 82, 71)
LON, LAT = np.meshgrid(lon, lat)

# Meridional background height (pole-to-equator decrease) + Rossby trough/ridge dipole.
z_bg = 5560.0 - 310.0 * np.tanh((LAT - 47.0) / 13.5)
trough = -205.0 * np.exp(-((LON + 36.0) / 15.5) ** 2 - ((LAT - 54.0) / 9.0) ** 2)
ridge_east = 155.0 * np.exp(-((LON + 4.0) / 16.5) ** 2 - ((LAT - 43.0) / 9.5) ** 2)
ridge_west = 120.0 * np.exp(-((LON + 68.0) / 15.5) ** 2 - ((LAT - 43.0) / 10.0) ** 2)
z_anom = trough + ridge_east + ridge_west
z_total = z_bg + z_anom

# Derive geostrophic wind (u, v) in m/s from the geopotential height gradient.
g = 9.80665
omega = 7.2921e-5
r_earth = 6.371e6
lat_rad = np.deg2rad(LAT)
lon_rad = np.deg2rad(LON)
f = 2.0 * omega * np.sin(lat_rad)

dz_dlat = np.gradient(z_total, lat_rad[:, 0], axis=0)
dz_dlon = np.gradient(z_total, lon_rad[0, :], axis=1)

u = -(g / (f * r_earth)) * dz_dlat
v = (g / (f * r_earth * np.cos(lat_rad))) * dz_dlon
speed = np.hypot(u, v)

# Mask weak winds (< 8 m/s) in panel (a) so the jet streak and trough circulation stand out.
u_strong = np.where(speed >= 8.0, u, np.nan)
v_strong = np.where(speed >= 8.0, v, np.nan)


def add_quiver_key(ax, quiver):
    """Place a framed 25 m/s reference vector in the lower-right corner."""
    box = mpatches.FancyBboxPatch(
        (0.70, 0.03),
        0.28,
        0.11,
        boxstyle="round,pad=0.012,rounding_size=0.02",
        facecolor=(1.0, 1.0, 1.0, 0.88),
        edgecolor="#2f3640",
        linewidth=0.6,
        transform=ax.transAxes,
        zorder=6,
    )
    ax.add_patch(box)
    qk = ax.quiverkey(
        quiver,
        0.79,
        0.085,
        25,
        r"25 m s$^{-1}$",
        labelpos="E",
        labelsep=0.06,
        coordinates="axes",
        fontproperties={"size": 7.5, "weight": "bold"},
        color="#181c24",
    )
    qk.set_zorder(7)
    return qk


fig, axs = uplt.subplots(
    ncols=2,
    proj="lcc",
    proj_kw={"lon0": -30, "lat0": 48},
    refwidth=4.1,
    share=0,
)

axs.format(
    lonlim=(-78, 18),
    latlim=(26, 68),
    lonlines=20,
    latlines=10,
    labels=True,
    coast=True,
    coastcolor="#2f3640",
    coastlinewidth=0.65,
    borders=True,
    borderscolor="#57606f",
    borderslinewidth=0.35,
    gridcolor="#2f3640",
    gridalpha=0.2,
    abc="a)",
    abcloc="l",
    suptitle="North Atlantic 500 hPa Geostrophic Wind",
)

# Panel (a): Geopotential height anomaly + height contours + regridded wind vectors.
ax = axs[0]
cf = ax.contourf(
    LON,
    LAT,
    z_anom,
    levels=uplt.arange(-180, 180, 30),
    cmap="vik",
    extend="both",
    alpha=0.88,
)
ax.contour(
    LON,
    LAT,
    z_total / 10.0,  # decameters (dam)
    levels=uplt.arange(524, 588, 8),
    color="#1e272e",
    linewidth=0.65,
    alpha=0.7,
    labels=True,
    precision=0,
    labels_kw={"size": 6.8},
)
q1 = ax.quiver(
    LON,
    LAT,
    u_strong,
    v_strong,
    regrid_shape=14,
    pivot="mid",
    color="#181c24",
    scale=310,
    width=0.0046,
    headwidth=3.8,
    headlength=4.5,
    zorder=5,
)
q1.set_edgecolor("white")
q1.set_linewidth(0.35)
add_quiver_key(ax, q1)
ax.colorbar(cf, loc="b", label="500 hPa height anomaly (m)")
ax.format(title="Height anomaly & geostrophic vectors")

# Panel (b): Speed-colored wind vectors + jet-core isotachs over muted geography.
ax = axs[1]
ax.format(
    land=True,
    landcolor="#eae5da",
    ocean=True,
    oceancolor="#eef3f7",
)
q2 = ax.quiver(
    LON,
    LAT,
    u,
    v,
    speed,
    regrid_shape=18,
    pivot="mid",
    cmap="lapaz_r",
    vmin=0,
    vmax=35,
    scale=330,
    width=0.0052,
    headwidth=3.8,
    headlength=4.5,
    zorder=5,
)
ax.contour(
    LON,
    LAT,
    speed,
    levels=[20, 30],
    color="#b33939",
    linestyle="--",
    linewidth=0.85,
    labels=True,
    precision=0,
    labels_kw={"size": 6.8},
    zorder=4,
)
add_quiver_key(ax, q2)
ax.colorbar(q2, loc="b", extend="max", label=r"Wind speed (m s$^{-1}$)")
ax.format(title="Speed-colored vectors & jet isotachs")

fig.show()
