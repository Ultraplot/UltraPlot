# ---
# jupyter:
#   jupytext:
#     text_representation:
#       extension: .py
#       format_name: percent
#       format_version: '1.3'
#       jupytext_version: 1.11.4
#   kernelspec:
#     display_name: Python 3
#     language: python
#     name: python3
# ---

# %% [raw] raw_mimetype="text/restructuredtext"
# .. _ug_data_aware:
#
# Data-aware plotting
# ===================
#
# UltraPlot recognizes labelled data from pandas, xarray, and pint. Pass a
# :class:`pandas.Series`, :class:`pandas.DataFrame`, or :class:`xarray.DataArray`
# directly to an axes plotting method and UltraPlot infers coordinates, axis
# labels, units, and legend entries automatically.
#
# This guide explains how to feed tabular and labelled data into UltraPlot
# plotting methods, and which input forms each method family supports.
#
# Wide DataFrames (columns as series)
# -----------------------------------
#
# When you pass a wide :class:`~pandas.DataFrame` directly to a 1D plotting
# method, UltraPlot treats the **index** as the coordinate axis and each
# **column** as a separate series (or distribution, for statistical plots).
# Column names become legend or category labels, and ``index.name`` /
# ``columns.name`` become axis or legend titles.

# %%
import numpy as np
import pandas as pd
import ultraplot as uplt

dates = pd.date_range("2025-01-01", periods=24, freq="MS")
season = np.sin(np.linspace(0, 2 * np.pi, dates.size))
data = pd.DataFrame(
    {
        "observed": 18 + 3 * season,
        "smoothed": 18 + 2.5 * season,
    },
    index=dates,
)
data.index.name = "Date"

fig, ax = uplt.subplots()
ax.plot(data)
ax.format(title="Monthly temperature", ylabel="Temperature (°C)")
ax.legend(loc="ur", ncols=1)


# %% [raw] raw_mimetype="text/restructuredtext"
# Long-form DataFrames with ``data=`` and column names
# ----------------------------------------------------
#
# Every plotting method decorated with UltraPlot's input preprocessor accepts a
# ``data=`` mapping (a :class:`~pandas.DataFrame`, :class:`~xarray.Dataset`, or
# ``dict``) together with column names as positional or keyword arguments:
#
# - ``ax.plot("date", "observed", data=df)`` or ``ax.plot(x="date", y="observed", data=df)``
# - ``ax.scatter("x", "y", c="temp", s="size", data=df)``
# - Passing a DataFrame positionally with coordinate column keywords, such as
#   ``ax.plot(df, x="date")`` (uses ``df["date"]`` as the domain and plots the
#   remaining columns) or ``ax.plot(df, x="date", y=["observed", "smoothed"])``.
#
# The example below feeds columns from a long-form DataFrame into
# :meth:`~ultraplot.axes.PlotAxes.scatter` using ``data=``.

# %%
rng = np.random.default_rng(42)
long_df = pd.DataFrame(
    {
        "day": np.tile(np.arange(1, 13), 2),
        "temp": np.concatenate([14 + rng.normal(0, 1.5, 12), 20 + rng.normal(0, 1.5, 12)]),
        "humidity": rng.uniform(40, 80, 24),
        "city": ["Amsterdam"] * 12 + ["Lisbon"] * 12,
    }
)

fig, ax = uplt.subplots()
ax.scatter("day", "temp", c="humidity", data=long_df, cmap="viridis", colorbar="r")
ax.format(title="Column lookup with data=")


# %% [raw] raw_mimetype="text/restructuredtext"
# Splitting by group
# ------------------
#
# There are two ways to split a long-form DataFrame by a grouping column:
#
# 1. **Same axes (axes-level grouping)**: pass ``hue="city"`` (or its aliases
#    ``groupby="city"`` / ``by="city"``) to split a DataFrame into per-group
#    series, bars, histograms, or distributions on one axes:
#
#    .. code-block:: python
#
#       # Line or scatter plot split by group with automatic cycle and legend
#       ax.plot(long_df, x="day", y="temp", hue="city", legend="r")
#       ax.scatter(long_df, x="day", y="temp", groupby="city", cycle="viridis")
#
#       # Side-by-side grouped bars, shared-bin histograms, and distributions
#       ax.bar(long_df, x="day", height="temp", hue="city", legend="r")
#       ax.bar(tips_df, x="day", y="tip", hue="smoker", barstds=1, legend="r")
#       ax.hist(long_df, x="temp", hue="city", legend="r")
#       ax.boxplot(long_df, y="temp", by="city")
#       ax.boxplot(tips_df, x="day", y="tip", hue="smoker", legend="r")
#       ax.violinplot(tips_df, x="day", y="tip", hue="smoker", legend="r")
#
#    Multi-column grouping (``groupby=["city", "season"]``) and 1D array-like
#    group vectors (``ax.scatter(x, y, hue=labels)``) are also supported.
#
#    The same keywords work with xarray objects:
#
#    .. code-block:: python
#
#       # 2D DataArray: pick the domain and group dimensions explicitly
#       ax.plot(da, x="time", hue="city", legend="r")
#
#       # Dataset: select the domain variable or split along a dimension/coord
#       ax.plot(ds, x="time")
#       ax.plot(ds, x="time", y="temp", groupby="city", legend="r")
#
# 2. **Separate subplots (faceting)**: zip a :class:`~ultraplot.gridspec.SubplotGrid`
#    with ``df.groupby(...)`` to draw one subplot per group with shared axes.

# %%
groups = list(long_df.groupby("city", sort=False))
fig, axs = uplt.subplots(ncols=len(groups), share=True)
for ax, (city, sub) in zip(axs, groups):
    ax.plot("day", "temp", data=sub, marker="o")
    ax.format(title=city)
axs.format(suptitle="Faceting across subplots with df.groupby()")


# %% [raw] raw_mimetype="text/restructuredtext"
# xarray DataArrays and Datasets
# ------------------------------
#
# :class:`xarray.DataArray` and :class:`xarray.Dataset` objects follow the same
# rules as pandas DataFrames, while also carrying ``long_name`` and ``units``
# metadata from ``attrs``:
#
# - Pass a 2D :class:`~xarray.DataArray` directly to plot axis 0 as the domain
#   and axis 1 as separate labelled series.
# - Pass an :class:`~xarray.Dataset` to ``data=`` and refer to coordinates or
#   variables by name (e.g. ``ax.plot("day", "observed", data=ds)``).
# - Use ``x="<dim_or_var>"`` to pick the domain dimension on a ``DataArray``
#   (transposing it to axis 0 automatically) or the domain variable on a
#   ``Dataset`` (plotting only the remaining ``data_vars``).
# - Use ``hue=`` / ``groupby=`` / ``by=`` to split a ``DataArray`` along a
#   dimension or coordinate, or to split a ``Dataset`` along a dimension,
#   coordinate, or variable.

# %%
import xarray as xr

days = xr.DataArray(
    np.arange(1, 13),
    dims=("day",),
    attrs={"long_name": "day of month"},
)
cities = xr.DataArray(
    ["Amsterdam", "Lisbon"],
    dims=("city",),
    attrs={"long_name": "city"},
)
temp_da = xr.DataArray(
    np.column_stack(
        [
            14 + 3 * np.sin(np.linspace(0, np.pi, 12)),
            20 + 2 * np.sin(np.linspace(0, np.pi, 12)),
        ]
    ),
    dims=("day", "city"),
    coords={"day": days, "city": cities},
    name="temperature",
    attrs={"long_name": "temperature", "units": "°C"},
)
temp_ds = xr.Dataset(
    {
        "observed": ("day", temp_da.sel(city="Amsterdam").values),
        "smoothed": ("day", temp_da.sel(city="Lisbon").values),
    },
    coords={"day": days},
)

fig, axs = uplt.subplots(ncols=2, share=False)
axs[0].plot(temp_da, legend="ul")
axs[0].format(title="2D DataArray (coords + units)")

axs[1].plot("day", "observed", data=temp_ds, label="observed")
axs[1].plot("day", "smoothed", data=temp_ds, label="smoothed")
axs[1].legend(loc="ul")
axs[1].format(title="Dataset lookup with data=")


# %% [raw] raw_mimetype="text/restructuredtext"
# Supported methods and input forms
# ---------------------------------
#
# The table below summarizes how each plotting method family consumes pandas
# DataFrames and xarray objects:
#
# .. list-table::
#    :header-rows: 1
#
#    * - Method family
#      - Wide DataFrame / 2D DataArray
#      - ``data=`` + column / variable names
#      - ``x=``/``y=`` domain + remaining cols / vars
#      - ``hue`` / ``groupby`` / ``by``
#    * - ``plot``, ``plotx``, ``step``, ``stepx``, ``stem``, ``stemx``
#      - Axis 0 = coord, axis 1 = lines
#      - Yes (``x``, ``y``)
#      - Yes (DataFrame, Dataset, DataArray)
#      - Splits DataFrame, Dataset, DataArray, or 1D arrays into labelled series
#    * - ``scatter``, ``scatterx``
#      - Axis 0 = coord, axis 1 = series
#      - Yes (``x``, ``y``, ``s``, ``c``, ``lw``, ``ec``)
#      - Yes (DataFrame, Dataset, DataArray)
#      - Splits DataFrame, Dataset, DataArray, or 1D arrays into labelled series
#    * - ``bar``, ``barh``, ``lollipop``, ``lollipoph``
#      - Axis 0 = positions, axis 1 = side-by-side / stacked groups
#      - Yes (``x``/``y``, ``height``, ``width``, ``bottom``/``left``)
#      - Yes (DataFrame, Dataset, DataArray)
#      - Pivots unique ``(domain, group)`` pairs for side-by-side / stacked bars
#    * - ``fill_between``, ``fill_betweenx``, ``area``, ``areax``
#      - Axis 0 = coord, axis 1 = stacked / overlaid fills
#      - Yes (``x``/``y``, ``y1``/``x1``, ``y2``/``x2``, ``where``)
#      - No (explicit bounds)
#      - Splits into labelled fills
#    * - ``hist``, ``histh``
#      - Columns = overlaid / stacked histograms with shared bins
#      - Yes (``x``/``y``, ``bins``, ``weights``)
#      - No (single distribution variable)
#      - Shared-bin histogram per group
#    * - ``boxplot``, ``boxploth``, ``violinplot``, ``violinploth``
#      - Columns = categories / distributions
#      - Yes (``positions``, ``y``/``x``)
#      - No (single distribution variable)
#      - One box or violin per group
#    * - ``raincloud``, ``ridgeline``, ``ridgelineh``
#      - Columns = categories / distributions
#      - ``ridgeline`` supports ``data=``
#      - No
#      - Pass wide DataFrame or 2D DataArray (axis 1 = groups)
#    * - ``contour``, ``contourf``, ``pcolor``, ``pcolormesh``, ``heatmap``, ``imshow``
#      - 2D grid (axis 0 = y, axis 1 = x)
#      - Yes (``x``, ``y``, ``z``)
#      - No (2D array)
#      - Not applicable
#
# You can disable automatic axis and legend labelling on any call with
# ``autoformat=False`` (or globally via :rcraw:`autoformat`).
#
# For ``MultiIndex`` tables, 2D labelled grids, and ``pint.Quantity`` units,
# see the :ref:`1D integration guide <ug_1dintegration>` and
# :ref:`2D integration guide <ug_2dintegration>`.
