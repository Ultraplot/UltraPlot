#!/usr/bin/env python3
"""
Utilities for processing input data passed to plotting commands.
"""

import functools
import sys
from typing import Any, Callable, TypeVar, cast

import numpy as np
import numpy.ma as ma

from . import ic  # noqa: F401
from . import _not_none, context, warnings
from .kwargs import _alias_kwargs

try:
    from cartopy.crs import PlateCarree
except ModuleNotFoundError:
    PlateCarree = object
try:
    from matplotlib.tri import Triangulation
except ModuleNotFoundError:
    Triangulation = object

_F = TypeVar("_F", bound=Callable[..., Any])


# Constants
BASEMAP_FUNCS = (  # default latlon=True
    "barbs",
    "contour",
    "contourf",
    "hexbin",
    "imshow",
    "pcolor",
    "pcolormesh",
    "plot",
    "quiver",
    "scatter",
    "streamplot",
    "step",
)
CARTOPY_FUNCS = (  # default transform=PlateCarree()
    "barbs",
    "contour",
    "contourf",
    "fill",
    "fill_between",
    "fill_betweenx",  # NOTE: not sure if these work
    "imshow",
    "pcolor",
    "pcolormesh",
    "plot",
    "quiver",
    "scatter",
    "streamplot",
    "step",
    "tricontour",
    "tricontourf",
    "tripcolor",  # NOTE: not sure why these work
)


def _load_objects():
    """
    Load array-like objects.
    """
    # NOTE: We just want to detect if *input arrays* belong to these types -- and if
    # this is the case, it means the module has already been imported! So, we only
    # try loading these classes within autoformat calls. This saves >500ms of import
    # time. We use ndarray as the default value for unimported types and in loops we
    # are careful to check membership to np.ndarray before anything else.
    global ndarray, DataArray, Dataset, DataFrame, Series, Index, Quantity
    ndarray = np.ndarray
    DataArray = getattr(sys.modules.get("xarray", None), "DataArray", ndarray)
    Dataset = getattr(sys.modules.get("xarray", None), "Dataset", ndarray)
    DataFrame = getattr(sys.modules.get("pandas", None), "DataFrame", ndarray)
    Series = getattr(sys.modules.get("pandas", None), "Series", ndarray)
    Index = getattr(sys.modules.get("pandas", None), "Index", ndarray)
    Quantity = getattr(sys.modules.get("pint", None), "Quantity", ndarray)


_load_objects()


# Type utilities
def _is_numeric(data):
    """
    Test whether input is numeric array rather than datetime or strings.
    """
    array = _to_numpy_array(data)
    return len(data) and (
        np.issubdtype(array.dtype, np.number)
        or np.issubdtype(array.dtype, object)
        and all(isinstance(_, np.number) for _ in array.flat)
    )


def _is_categorical(data):
    """
    Test whether input is array of strings.
    """
    array = _to_numpy_array(data)
    return len(data) and (
        np.issubdtype(array.dtype, str)
        or np.issubdtype(array.dtype, object)
        and any(isinstance(_, str) for _ in array.flat)
    )


def _is_descending(data):
    """
    Test whether the input data is descending. This is used for auto axis reversal.
    """
    # NOTE: Want this to work with e.g. datetime object arrays and numpy datetime
    # arrays so use try except clause.
    data = _to_numpy_array(data)
    if data.ndim > 1 or data.size < 2:
        return False
    try:
        return all(x != abs(x) for x in np.diff(data))
    except TypeError:
        return False


def _to_duck_array(data, strip_units=False):
    """
    Convert arbitrary input to duck array. Preserve array containers with metadata.
    """
    _load_objects()
    if data is None:
        raise ValueError("Invalid data None.")
    if not isinstance(
        data, (ndarray, DataArray, DataFrame, Series, Index, Quantity)
    ) or not np.iterable(data):
        # WARNING: this strips e.g. scalar DataArray metadata
        data = _to_numpy_array(data)
    if strip_units:  # used for z coordinates that cannot have units
        if isinstance(data, (ndarray, Quantity)):
            if Quantity is not ndarray and isinstance(data, Quantity):
                data = data.magnitude
        elif isinstance(data, DataArray):
            if Quantity is not ndarray and isinstance(data.data, Quantity):
                data = data.copy(deep=False)
                data.data = data.data.magnitude
    return data


def _to_numpy_array(data, strip_units=False):
    """
    Convert arbitrary input to numpy array. Preserve masked arrays and unit arrays.
    """
    _load_objects()
    if data is None:
        raise ValueError("Invalid data None.")
    if isinstance(data, ndarray):
        pass
    elif isinstance(data, DataArray):
        data = data.data  # support pint quantities that get unit-stripped later
    elif isinstance(data, (DataFrame, Series, Index)):
        data = data.values

    if Quantity is not ndarray and isinstance(data, Quantity):
        if strip_units:
            return np.atleast_1d(data.magnitude)
        else:
            return np.atleast_1d(data.magnitude) * data.units
    try:
        return np.atleast_1d(data)  # natively preserves masked arrays
    except (TypeError, ValueError):
        # handle  non-homogeneous data
        return np.array(data, dtype=object)


def _to_masked_array(data, *, copy=False):
    """
    Convert numpy array to masked array with consideration for datetimes and quantities.
    """
    units = None
    if ndarray is not Quantity and isinstance(data, Quantity):
        data, units = data.magnitude, data.units
    else:
        data = _to_numpy_array(data)
    if data.dtype == "O":
        data = ma.array(data, mask=False)
    else:
        data = ma.masked_invalid(data, copy=copy)
    if np.issubdtype(data.dtype, np.integer):
        data = data.astype(np.float64)
    if np.issubdtype(data.dtype, np.number):
        data.fill_value *= np.nan  # default float fill_value is 1e+20 or 1e+20 + 0j
    else:
        pass  # leave with default fill_value (e.g. NaT for datetime data)
    return data, units


# Input data transformations
def _to_edges(x, y, z):
    """
    Enforce that coordinates are edges. Convert from centers if possible.
    """
    from ..utils import edges, edges2d

    xlen, ylen = x.shape[-1], y.shape[0]
    if z.ndim == 2 and z.shape[1] == xlen and z.shape[0] == ylen:
        # Get edges given centers
        if all(z.ndim == 1 and z.size > 1 and _is_numeric(z) for z in (x, y)):
            x = edges(x)
            y = edges(y)
        else:
            if x.ndim == 2 and x.shape[0] > 1 and x.shape[1] > 1 and _is_numeric(x):
                x = edges2d(x)
            if y.ndim == 2 and y.shape[0] > 1 and y.shape[1] > 1 and _is_numeric(y):
                y = edges2d(y)
    elif z.shape[-1] != xlen - 1 or z.shape[0] != ylen - 1:
        # Helpful error message
        raise ValueError(
            f"Input shapes x {x.shape} and y {y.shape} must match "
            f"array centers {z.shape} or "
            f"array borders {tuple(i + 1 for i in z.shape)}."
        )
    return x, y


def _to_centers(x, y, z):
    """
    Enforce that coordinates are centers. Convert from edges if possible.
    """
    xlen, ylen = x.shape[-1], y.shape[0]
    if z.ndim == 2 and z.shape[1] == xlen - 1 and z.shape[0] == ylen - 1:
        # Get centers given edges
        if all(z.ndim == 1 and z.size > 1 and _is_numeric(z) for z in (x, y)):
            x = 0.5 * (x[1:] + x[:-1])
            y = 0.5 * (y[1:] + y[:-1])
        else:
            if x.ndim == 2 and x.shape[0] > 1 and x.shape[1] > 1 and _is_numeric(x):
                x = 0.25 * (x[:-1, :-1] + x[:-1, 1:] + x[1:, :-1] + x[1:, 1:])
            if y.ndim == 2 and y.shape[0] > 1 and y.shape[1] > 1 and _is_numeric(y):
                y = 0.25 * (y[:-1, :-1] + y[:-1, 1:] + y[1:, :-1] + y[1:, 1:])
    elif z.shape[-1] != xlen or z.shape[0] != ylen:
        # Helpful error message
        raise ValueError(
            f"Input shapes x {x.shape} and y {y.shape} "
            f"must match z centers {z.shape} "
            f"or z borders {tuple(i+1 for i in z.shape)}."
        )
    return x, y


# Input argument processing
def _is_dataframe(data):
    """
    Return whether input is a pandas DataFrame.
    """
    _load_objects()
    return ndarray is not DataFrame and isinstance(data, DataFrame)


def _is_dataset(data):
    """
    Return whether input is an xarray Dataset.
    """
    _load_objects()
    return ndarray is not Dataset and isinstance(data, Dataset)


def _is_dataarray(data):
    """
    Return whether input is an xarray DataArray.
    """
    _load_objects()
    return ndarray is not DataArray and isinstance(data, DataArray)


def _data_keys(data):
    """
    Return available column or variable names for a DataFrame or Dataset.
    """
    if _is_dataframe(data):
        return data.columns
    if _is_dataset(data):
        return data.variables
    return ()


def _is_data_column_ref(data, value):
    """
    Return whether value references one or more names in a DataFrame or Dataset.
    """
    keys = _data_keys(data)
    if len(keys) == 0:
        return False
    if isinstance(value, str):
        return value in keys
    if isinstance(value, (list, tuple)) and value:
        return all(isinstance(item, str) and item in keys for item in value)
    return False


def _collect_data_columns(data, value):
    """
    Return list of referenced names from a DataFrame/Dataset key or sequence of keys.
    """
    if not _is_data_column_ref(data, value):
        return []
    if isinstance(value, str):
        return [value]
    return list(value)


def _dataset_vars_to_array(ds, var_names, domain_dim=None):
    """
    Convert one or more Dataset variables into a DataArray ready for 1D plotting.
    """
    var_names = list(var_names)
    if len(var_names) == 1:
        return ds[var_names[0]]
    arr = ds[var_names].to_array(dim="variable")
    other_dims = [dim for dim in arr.dims if dim != "variable"]
    if domain_dim in other_dims:
        other_dims = [domain_dim] + [dim for dim in other_dims if dim != domain_dim]
    return arr.transpose(*other_dims, "variable")


def _format_group_label(name):
    """
    Format a scalar or tuple group key into a display label string.
    """
    if isinstance(name, tuple):
        return ", ".join(map(str, name))
    return str(name)


def _split_dataframe_groups(data, group_by):
    """
    Split a DataFrame into ordered ``(label, sub_df)`` pairs.
    """
    if isinstance(group_by, str):
        if group_by not in data.columns:
            raise KeyError(
                f"Group column {group_by!r} not found in DataFrame columns "
                f"{list(data.columns)!r}."
            )
        grouped = list(data.groupby(group_by, sort=False, observed=True))
        return grouped, group_by, [group_by]
    if (
        isinstance(group_by, (list, tuple))
        and group_by
        and all(isinstance(col, str) for col in group_by)
    ):
        missing = [col for col in group_by if col not in data.columns]
        if missing:
            raise KeyError(
                f"Group column(s) {missing!r} not found in DataFrame columns "
                f"{list(data.columns)!r}."
            )
        grouped = list(data.groupby(list(group_by), sort=False, observed=True))
        return grouped, ", ".join(group_by), list(group_by)
    grouped = list(data.groupby(group_by, sort=False, observed=True))
    return grouped, getattr(group_by, "name", None), []


def _build_wide_groups_frame(grouped, value_col, group_title):
    """
    Convert grouped DataFrames into a wide DataFrame with one column per group.
    """
    columns = {
        _format_group_label(name): sub[value_col].reset_index(drop=True)
        for name, sub in grouped
    }
    wide = DataFrame(columns)
    wide.columns.name = group_title
    wide.name = value_col
    return wide


def _pop_guide_kwargs(kwargs):
    """
    Pop on-the-fly legend/colorbar keyword arguments for grouped plotting.
    """
    guide_keys = (
        "legend",
        "legend_kw",
        "queue_legend",
        "colorbar",
        "colorbar_kw",
        "queue_colorbar",
    )
    return {key: kwargs.pop(key) for key in guide_keys if key in kwargs}


def _wrap_grouped_artists(all_objs):
    """
    Wrap collected per-group artists into a matplotlib ``silent_list``.
    """
    from matplotlib import cbook

    if not all_objs:
        return cbook.silent_list("Artist", [])
    type_name = type(all_objs[0]).__name__
    return cbook.silent_list(type_name, all_objs)


def _finalize_grouped_guide(ax, result, guide_kw, group_title, autoformat=None):
    """
    Attach a combined legend or colorbar after drawing all groups.
    """
    from ..config import rc

    if not guide_kw:
        return
    if autoformat is None:
        autoformat = rc["autoformat"]
    if guide_kw.get("legend") and group_title and autoformat:
        legend_kw = dict(guide_kw.get("legend_kw") or {})
        legend_kw.setdefault("title", group_title)
        guide_kw["legend_kw"] = legend_kw
    ax._update_guide(result, **guide_kw)


def _slice_grouped_value(val, mask, n_obs):
    """
    Slice a 1D array-like value by a boolean mask, preserving Series/DataArray metadata.
    """
    if (
        val is None
        or isinstance(val, str)
        or not hasattr(val, "__len__")
        or len(val) != n_obs
    ):
        return val
    _load_objects()
    if (ndarray is not DataArray and isinstance(val, DataArray)) or (
        ndarray is not Series and isinstance(val, Series)
    ):
        return val[mask]
    return np.asarray(val)[mask]


def _pack_ragged_2d(arrays):
    """
    Pack a sequence of 1D arrays of varying lengths into a 2D float array padded
    with ``np.nan`` along axis 0 (shape ``(max_len, n_cols)``).
    """
    n_cols = len(arrays)
    max_len = max((len(a) for a in arrays), default=0)
    out = np.full((max_len, n_cols), np.nan, dtype=float)
    for col, arr in enumerate(arrays):
        if len(arr):
            out[: len(arr), col] = arr
    return out


def _compute_dodged_geometry(ax, domain_order, n_groups, group_width=0.8):
    """
    Compute center coordinates and per-group slot widths for dodged distributions
    at each unique domain value, matching UltraPlot's grouped ``bar`` geometry.
    """
    is_categorical = False
    try:
        arr = np.asarray(domain_order)
        if (
            arr.dtype == bool
            or arr.dtype.kind in ("U", "S", "O")
            or not np.issubdtype(arr.dtype, np.number)
        ):
            is_categorical = True
    except (TypeError, ValueError):
        is_categorical = True

    if is_categorical:
        centers = np.arange(len(domain_order), dtype=float)
        tick_labels = [str(v) for v in domain_order]
        total_w = np.full(len(centers), float(group_width), dtype=float)
    else:
        centers = np.asarray(domain_order, dtype=float)
        tick_labels = None
        if len(centers) >= 2:
            total_w = np.asarray(
                ax._convert_bar_width(centers, float(group_width)), dtype=float
            )
        else:
            total_w = np.full(len(centers), float(group_width), dtype=float)

    slot_w = total_w / max(n_groups, 1)
    return centers, is_categorical, tick_labels, slot_w


def _dispatch_dodged_distributions(
    ax,
    wrapped,
    name,
    domain_vals,
    data_vals,
    group_vals,
    *,
    group_order,
    group_title,
    domain_label,
    val_label,
    kwargs,
):
    """
    Draw dodged side-by-side distributions (boxplot/boxploth/violinplot/violinploth)
    for each ``(domain, group)`` combination at shared domain coordinates.
    """
    from ..config import rc

    is_box = name in ("boxplot", "boxploth")
    is_vert = name in ("boxplot", "violinplot")
    axis_name = "x" if is_vert else "y"

    domain_arr = np.asarray(domain_vals, dtype=object)
    data_arr = np.asarray(data_vals, dtype=float)
    group_arr = np.asarray(group_vals, dtype=object)

    domain_order = list(dict.fromkeys(domain_arr.tolist()))
    n_groups = len(group_order)

    kw = dict(kwargs)
    guide_kw = _pop_guide_kwargs(kw)
    cycle = kw.pop("cycle", None)
    cycle_kw = kw.pop("cycle_kw", None)
    explicit_labels = kw.pop("labels", None)
    kw.pop("label", None)
    autoformat = kw.get("autoformat", rc["autoformat"])

    group_width = _not_none(
        group_width=kw.pop("group_width", None),
        width=kw.pop("width", None),
        default=0.8,
    )
    gap = kw.pop("gap", 0.15)
    if not (0.0 <= gap < 1.0):
        raise ValueError(f"Expected 'gap' in [0, 1), got {gap!r}.")
    user_widths = kw.pop("widths", None)
    manage_ticks = kw.pop("manage_ticks", True)

    centers, is_categorical, tick_labels, slot_w = _compute_dodged_geometry(
        ax, domain_order, n_groups, group_width=group_width
    )
    offset_center = 0.5 * (n_groups - 1)

    if cycle is not None or cycle_kw is not None:
        ax._parse_cycle(n_groups, cycle=cycle, cycle_kw=cycle_kw)
    else:
        ax._parse_cycle(n_groups)

    has_explicit_color = any(
        k in kw for k in ("facecolor", "fc", "color", "c", "fillcolor")
    )
    fill_flag = kw.get("fill", kw.get("filled", None))
    group_colors = (
        [None] * n_groups
        if has_explicit_color
        else [ax._get_patches_for_fill.get_next_color() for _ in range(n_groups)]
    )

    all_results = []
    legend_handles = []
    for idx, group_val in enumerate(group_order):
        group_label = (
            explicit_labels[idx]
            if explicit_labels is not None and idx < len(explicit_labels)
            else _format_group_label(group_val)
        )
        group_centers = centers + slot_w * (idx - offset_center)
        group_mask = group_arr == group_val

        valid_arrays = []
        valid_positions = []
        valid_widths = []
        for j, dom_val in enumerate(domain_order):
            cell = data_arr[group_mask & (domain_arr == dom_val)]
            cell = cell[~np.isnan(cell)]
            if cell.size == 0:
                continue
            valid_arrays.append(cell)
            valid_positions.append(group_centers[j])
            valid_widths.append(slot_w[j] * (1.0 - gap))

        if not valid_arrays:
            continue

        packed = _pack_ragged_2d(valid_arrays)
        pos_arr = np.asarray(valid_positions, dtype=float)
        if user_widths is not None:
            w_arg = user_widths
        elif np.allclose(valid_widths, valid_widths[0]):
            w_arg = float(valid_widths[0])
        else:
            w_arg = np.asarray(valid_widths, dtype=float)

        sub_kw = dict(kw)
        sub_kw["widths"] = w_arg
        if is_box:
            sub_kw["manage_ticks"] = False
            if group_colors[idx] is not None:
                if fill_flag is False:
                    sub_kw.setdefault("boxcolor", group_colors[idx])
                else:
                    sub_kw["facecolor"] = group_colors[idx]
        else:
            if group_colors[idx] is not None:
                sub_kw["facecolor"] = group_colors[idx]
            sub_kw["labels"] = [group_label] + [None] * (len(valid_arrays) - 1)

        res = wrapped(ax, pos_arr, packed, **sub_kw)
        all_results.append(res)

        handle = None
        if is_box and isinstance(res, dict):
            patches = res.get("patches") or ()
            boxes = res.get("boxes") or ()
            if patches:
                handle = patches[0]
            elif boxes:
                handle = boxes[0]
            if handle is not None:
                handle.set_label(group_label)
        elif not is_box:
            bodies = res[0] if isinstance(res, tuple) else res
            if bodies:
                handle = bodies[0]
        if handle is not None:
            legend_handles.append(handle)

    if manage_ticks and is_categorical and len(centers):
        ax._apply_boxplot_tick_manager(axis_name, centers, tick_labels=tick_labels)
    ax.autoscale_view()

    if autoformat:
        if domain_label:
            dom_setter = ax.set_xlabel if is_vert else ax.set_ylabel
            dom_getter = ax.get_xlabel if is_vert else ax.get_ylabel
            if not dom_getter():
                dom_setter(domain_label)
        if val_label:
            val_setter = ax.set_ylabel if is_vert else ax.set_xlabel
            val_getter = ax.get_ylabel if is_vert else ax.get_xlabel
            if not val_getter():
                val_setter(val_label)

    _finalize_grouped_guide(
        ax, legend_handles, guide_kw, group_title, autoformat=autoformat
    )
    return _wrap_grouped_artists(all_results)


def _dispatch_grouped_bar(
    ax,
    wrapped,
    name,
    domain_vals,
    data_vals,
    group_vals,
    *,
    group_order,
    group_title,
    domain_label,
    val_label,
    kwargs,
):
    """
    Dispatch grouped ``bar`` / ``barh`` by pivoting ``(domain, group)`` pairs
    into a wide DataFrame. Supports both unique pairs and repeated observations
    (distributions per ``(domain, group)`` aggregated via mean/median with
    optional UltraPlot error bars).
    """
    from matplotlib import container as mcontainer
    from ..config import rc

    _load_objects()
    domain_arr = np.asarray(domain_vals, dtype=object)
    data_arr = np.asarray(data_vals, dtype=float)
    group_arr = np.asarray(group_vals, dtype=object)

    domain_order = list(dict.fromkeys(domain_arr.tolist()))
    n_dom = len(domain_order)
    n_groups = len(group_order)

    bar_kwargs = dict(kwargs)
    use_means = bool(
        _not_none(
            means=bar_kwargs.pop("means", None),
            mean=bar_kwargs.pop("mean", None),
        )
    )
    use_medians = bool(
        _not_none(
            medians=bar_kwargs.pop("medians", None),
            median=bar_kwargs.pop("median", None),
        )
    )
    if use_means and use_medians:
        warnings._warn_ultraplot(
            "Cannot have both means=True and medians=True. Using former."
        )
        use_medians = False

    err_trigger_keys = (
        "barstds",
        "bars",
        "barstd",
        "barpctiles",
        "barpctile",
        "boxstds",
        "boxes",
        "boxstd",
        "boxpctiles",
        "boxpctile",
    )
    err_style_keys = (
        "capsize",
        "barcolor",
        "barlw",
        "barlinewidth",
        "baralpha",
        "barls",
        "barlinestyle",
        "boxcolor",
        "boxlw",
        "boxlinewidth",
        "boxalpha",
        "boxmarker",
        "markerfacecolor",
        "markeredgecolor",
        "markersize",
    )
    has_err_kw = any(bar_kwargs.get(k) not in (None, False) for k in err_trigger_keys)
    has_duplicates = False
    cell_distributions = []
    heights = np.full((n_dom, n_groups), np.nan, dtype=float)
    reducer = np.nanmedian if use_medians else np.nanmean

    for i, grp_val in enumerate(group_order):
        grp_mask = group_arr == grp_val
        col_cells = []
        for j, dom_val in enumerate(domain_order):
            cell = data_arr[grp_mask & (domain_arr == dom_val)]
            if cell.size > 1:
                has_duplicates = True
            valid = cell[~np.isnan(cell)]
            col_cells.append(valid)
            if valid.size == 1:
                heights[j, i] = float(valid[0])
            elif valid.size > 1:
                heights[j, i] = float(reducer(valid))
        cell_distributions.append(col_cells)

    draw_error_bars = has_duplicates and (has_err_kw or use_means or use_medians)
    err_kw = {}
    if draw_error_bars:
        for key in (*err_trigger_keys, *err_style_keys):
            if key in bar_kwargs:
                err_kw[key] = bar_kwargs.pop(key)

    col_labels = [_format_group_label(g) for g in group_order]
    wide = DataFrame(heights, index=domain_order, columns=col_labels)
    wide.columns.name = group_title
    wide.index.name = domain_label

    res = wrapped(ax, wide, **bar_kwargs)

    if draw_error_bars:
        orientation = "horizontal" if name == "barh" else "vertical"
        containers = [res] if isinstance(res, mcontainer.BarContainer) else list(res)
        for i, container in enumerate(containers):
            if not isinstance(container, mcontainer.BarContainer):
                continue
            col_cells = cell_distributions[i]
            valid_idx = [j for j, c in enumerate(col_cells) if c.size > 0]
            if not valid_idx:
                continue
            cx = []
            cy = []
            for j in valid_idx:
                patch = container.patches[j]
                if orientation == "horizontal":
                    cx.append(patch.get_y() + patch.get_height() / 2.0)
                    cy.append(patch.get_x() + patch.get_width())
                else:
                    cx.append(patch.get_x() + patch.get_width() / 2.0)
                    cy.append(patch.get_y() + patch.get_height())
            dist_i = _pack_ragged_2d([col_cells[j] for j in valid_idx])
            ax._add_error_bars(
                np.asarray(cx, dtype=float),
                np.asarray(cy, dtype=float),
                distribution=dist_i,
                default_barstds=True,
                orientation=orientation,
                **err_kw,
            )

    if bar_kwargs.get("autoformat", rc["autoformat"]) and val_label:
        setter = ax.set_ylabel if name == "bar" else ax.set_xlabel
        getter = ax.get_ylabel if name == "bar" else ax.get_xlabel
        if not getter():
            setter(val_label)

    return res


def _dispatch_grouped_arrays(ax, wrapped, args, kwargs, group_by, name=None):
    """
    Split non-DataFrame 1D array inputs by an array-like group vector.
    """
    if isinstance(group_by, str):
        raise ValueError(
            f"Column name {group_by!r} for 'hue'/'groupby'/'by' requires a "
            "DataFrame, Dataset, or DataArray passed as 'data' or as the first positional argument."
        )
    group_arr = np.asarray(group_by)
    if group_arr.ndim != 1:
        raise ValueError(
            f"Group vector for 'hue'/'groupby'/'by' must be 1D, got shape {group_arr.shape}."
        )
    n_obs = group_arr.shape[0]
    unique_groups = list(dict.fromkeys(group_arr.tolist()))
    group_title = getattr(group_by, "name", None)

    # Dodged distributions for 1D array boxplot/violinplot inputs with domain + hue
    if name in ("boxplot", "boxploth", "violinplot", "violinploth"):
        is_vert = name in ("boxplot", "violinplot")
        domain_key = "x" if is_vert else "y"
        val_key = "y" if is_vert else "x"
        kw_copy = dict(kwargs)
        dom_vals = kw_copy.pop(domain_key, None)
        if dom_vals is None and "positions" in kw_copy:
            pos_candidate = kw_copy.get("positions")
            if hasattr(pos_candidate, "__len__") and len(pos_candidate) == n_obs:
                dom_vals = kw_copy.pop("positions")
        val_vals = kw_copy.pop(val_key, None)
        if dom_vals is None and val_vals is None and len(args) >= 2:
            dom_vals, val_vals = args[0], args[1]
        elif dom_vals is not None and val_vals is None and len(args) >= 1:
            val_vals = args[0]
        if (
            dom_vals is not None
            and val_vals is not None
            and hasattr(dom_vals, "__len__")
            and hasattr(val_vals, "__len__")
            and len(dom_vals) == n_obs
            and len(val_vals) == n_obs
        ):
            return _dispatch_dodged_distributions(
                ax,
                wrapped,
                name,
                dom_vals,
                val_vals,
                group_arr,
                group_order=unique_groups,
                group_title=group_title,
                domain_label=getattr(dom_vals, "name", None),
                val_label=getattr(val_vals, "name", None),
                kwargs=kw_copy,
            )

    # Grouped bar/barh for 1D array inputs with domain + hue
    if name in ("bar", "barh"):
        domain_key = "x" if name == "bar" else "y"
        alt_val_key = "y" if name == "bar" else "x"
        kw_copy = dict(kwargs)
        dom_vals = kw_copy.pop(domain_key, None)
        val_vals = kw_copy.pop("height", None)
        if val_vals is None and alt_val_key in kw_copy:
            val_vals = kw_copy.pop(alt_val_key)
        if dom_vals is None and val_vals is None and len(args) >= 2:
            dom_vals, val_vals = args[0], args[1]
        elif dom_vals is not None and val_vals is None and len(args) >= 1:
            val_vals = args[0]
        if (
            dom_vals is not None
            and val_vals is not None
            and hasattr(dom_vals, "__len__")
            and hasattr(val_vals, "__len__")
            and len(dom_vals) == n_obs
            and len(val_vals) == n_obs
        ):
            return _dispatch_grouped_bar(
                ax,
                wrapped,
                name,
                dom_vals,
                val_vals,
                group_arr,
                group_order=unique_groups,
                group_title=group_title,
                domain_label=getattr(dom_vals, "name", None),
                val_label=getattr(val_vals, "name", None),
                kwargs=kw_copy,
            )

    guide_kw = _pop_guide_kwargs(kwargs)
    cycle = kwargs.pop("cycle", None)
    cycle_kw = kwargs.pop("cycle_kw", None)
    if cycle is not None or cycle_kw is not None:
        ax._parse_cycle(len(unique_groups), cycle=cycle, cycle_kw=cycle_kw)
    explicit_labels = kwargs.pop("labels", None)
    kwargs.pop("label", None)

    all_objs = []
    for idx, group_val in enumerate(unique_groups):
        mask = group_arr == group_val
        sub_args = [_slice_grouped_value(arg, mask, n_obs) for arg in args]
        sub_kwargs = {
            key: _slice_grouped_value(val, mask, n_obs) for key, val in kwargs.items()
        }
        if explicit_labels is not None and idx < len(explicit_labels):
            sub_kwargs["label"] = explicit_labels[idx]
        else:
            sub_kwargs["label"] = _format_group_label(group_val)
        res = wrapped(ax, *sub_args, **sub_kwargs)
        if isinstance(res, (list, tuple)):
            all_objs.extend(res)
        elif res is not None:
            all_objs.append(res)

    result = _wrap_grouped_artists(all_objs)
    _finalize_grouped_guide(
        ax, result, guide_kw, group_title, autoformat=kwargs.get("autoformat")
    )
    return result


def _extract_group_keys(data, grouped):
    """
    Build a per-row array of group keys aligned with ``data.index`` matching
    the group names returned by ``_split_dataframe_groups``.
    """
    key_series = Series(index=data.index, dtype=object)
    for group_name, sub_df in grouped:
        key_series.loc[sub_df.index] = _format_group_label(group_name)
    group_order = [_format_group_label(group_name) for group_name, _ in grouped]
    return key_series.to_numpy(dtype=object), group_order


def _try_grouped_wide_dispatch(
    ax, wrapped, name, data, grouped, group_title, group_cols, args, kwargs
):
    """
    Use native wide-DataFrame dispatch for hist, boxplot, violinplot, and bar
    when grouping produces aligned or ragged per-group distributions.
    """
    remaining_cols = [c for c in data.columns if c not in group_cols]

    # Histograms: share bins across groups via wide DataFrame
    if name in ("hist", "histh"):
        coord_key = "x" if name == "hist" else "y"
        val_col = kwargs.pop(coord_key, None)
        if val_col is None and args and isinstance(args[0], str):
            val_col = args[0]
            args = args[1:]
        if val_col is None and len(remaining_cols) == 1:
            val_col = remaining_cols[0]
        if isinstance(val_col, str) and val_col in data.columns:
            wide = _build_wide_groups_frame(grouped, val_col, group_title)
            res = wrapped(ax, wide, *args, **kwargs)
            from ..config import rc

            if kwargs.get("autoformat", rc["autoformat"]):
                setter = ax.set_xlabel if name == "hist" else ax.set_ylabel
                getter = ax.get_xlabel if name == "hist" else ax.get_ylabel
                if not getter():
                    setter(val_col)
            return True, res
        return False, None

    # Boxplots & violinplots: dodged per-(domain, group) distributions when a
    # domain column is provided, or one box/violin per group otherwise.
    if name in ("boxplot", "boxploth", "violinplot", "violinploth"):
        is_vert = name in ("boxplot", "violinplot")
        domain_key = "x" if is_vert else "y"
        val_key = "y" if is_vert else "x"

        # Check for domain + value columns (e.g. x="day", y="tip", hue="smoker")
        domain_col = kwargs.get(domain_key)
        used_positions_col = False
        if (
            domain_col is None
            and isinstance(kwargs.get("positions"), str)
            and kwargs["positions"] in data.columns
        ):
            domain_col = kwargs["positions"]
            used_positions_col = True

        if isinstance(domain_col, str) and domain_col in data.columns:
            val_col = kwargs.get(val_key)
            if val_col is None:
                other = [c for c in remaining_cols if c != domain_col]
                if len(other) == 1:
                    val_col = other[0]
            if isinstance(val_col, str) and val_col in data.columns:
                dist_kw = dict(kwargs)
                dist_kw.pop(domain_key, None)
                if used_positions_col:
                    dist_kw.pop("positions", None)
                dist_kw.pop(val_key, None)
                group_arr, group_order = _extract_group_keys(data, grouped)
                res = _dispatch_dodged_distributions(
                    ax,
                    wrapped,
                    name,
                    data[domain_col].to_numpy(dtype=object),
                    data[val_col].to_numpy(dtype=float),
                    group_arr,
                    group_order=group_order,
                    group_title=group_title,
                    domain_label=domain_col,
                    val_label=val_col,
                    kwargs=dist_kw,
                )
                return True, res

        if "positions" in kwargs:
            return False, None
        val_col = kwargs.pop(val_key, None)
        if val_col is None and args and isinstance(args[0], str):
            val_col = args[0]
            args = args[1:]
        if val_col is None and len(remaining_cols) == 1:
            val_col = remaining_cols[0]
        if isinstance(val_col, str) and val_col in data.columns:
            wide = _build_wide_groups_frame(grouped, val_col, group_title)
            res = wrapped(ax, wide, *args, **kwargs)
            from ..config import rc

            if kwargs.get("autoformat", rc["autoformat"]):
                setter = ax.set_ylabel if is_vert else ax.set_xlabel
                getter = ax.get_ylabel if is_vert else ax.get_xlabel
                if not getter():
                    setter(val_col)
            return True, res
        return False, None

    # Bar charts: pivot (domain, group) pairs for native side-by-side/stacked bars,
    # aggregating repeated observations per (domain, group) with optional error bars.
    if name in ("bar", "barh"):
        domain_key = "x" if name == "bar" else "y"
        alt_val_key = "y" if name == "bar" else "x"
        domain_col = kwargs.get(domain_key)
        val_col = kwargs.get("height")
        used_alt_key = False
        if val_col is None and alt_val_key in kwargs:
            val_col = kwargs.get(alt_val_key)
            used_alt_key = True
        if val_col is None and domain_col in data.columns:
            other = [c for c in remaining_cols if c != domain_col]
            if len(other) == 1:
                val_col = other[0]
        if (
            isinstance(domain_col, str)
            and domain_col in data.columns
            and isinstance(val_col, str)
            and val_col in data.columns
        ):
            bar_kwargs = dict(kwargs)
            bar_kwargs.pop(domain_key, None)
            bar_kwargs.pop("height", None)
            if used_alt_key:
                bar_kwargs.pop(alt_val_key, None)
            group_arr, group_order = _extract_group_keys(data, grouped)
            res = _dispatch_grouped_bar(
                ax,
                wrapped,
                name,
                data[domain_col].to_numpy(dtype=object),
                data[val_col].to_numpy(dtype=float),
                group_arr,
                group_order=group_order,
                group_title=group_title,
                domain_label=domain_col,
                val_label=val_col,
                kwargs=bar_kwargs,
            )
            return True, res
        return False, None

    return False, None


def _dispatch_grouped_dataarray(ax, wrapped, keys, da, args, kwargs, group_by):
    """
    Split an xarray DataArray by dimension or coordinate via ``hue``/``groupby``/``by``.
    """
    if not isinstance(group_by, str):
        return _dispatch_grouped_arrays(ax, wrapped, (da, *args), kwargs, group_by)

    if group_by in da.dims and da.ndim == 2:
        domain_key = keys[0] if keys and isinstance(keys[0], str) else None
        domain_dim = None
        if (
            domain_key in kwargs
            and isinstance(kwargs[domain_key], str)
            and kwargs[domain_key] in da.dims
        ):
            domain_dim = kwargs.pop(domain_key)
        else:
            other_dims = [dim for dim in da.dims if dim != group_by]
            if other_dims:
                domain_dim = other_dims[0]
        if domain_dim is not None and domain_dim != group_by:
            da_t = da.transpose(domain_dim, group_by)
            return wrapped(ax, da_t, *args, **kwargs)

    if group_by in da.coords or group_by in da.dims:
        grouped = list(da.groupby(group_by))
        guide_kw = _pop_guide_kwargs(kwargs)
        cycle = kwargs.pop("cycle", None)
        cycle_kw = kwargs.pop("cycle_kw", None)
        if cycle is not None or cycle_kw is not None:
            ax._parse_cycle(len(grouped), cycle=cycle, cycle_kw=cycle_kw)
        explicit_labels = kwargs.pop("labels", None)
        kwargs.pop("label", None)

        all_objs = []
        for idx, (group_name, sub_da) in enumerate(grouped):
            sub_kwargs = dict(kwargs)
            if explicit_labels is not None and idx < len(explicit_labels):
                sub_kwargs["label"] = explicit_labels[idx]
            else:
                sub_kwargs["label"] = _format_group_label(group_name)
            res = wrapped(ax, sub_da, *args, **sub_kwargs)
            if isinstance(res, (list, tuple)):
                all_objs.extend(res)
            elif res is not None:
                all_objs.append(res)

        result = _wrap_grouped_artists(all_objs)
        _finalize_grouped_guide(
            ax, result, guide_kw, group_by, autoformat=kwargs.get("autoformat")
        )
        return result

    raise KeyError(
        f"Group dimension or coordinate {group_by!r} not found in DataArray "
        f"dims {da.dims!r} or coords {list(da.coords)!r}."
    )


def _split_dataset_groups(ds, group_by):
    """
    Split an xarray Dataset into ordered ``(label, sub_ds)`` pairs.
    """
    if isinstance(group_by, str):
        if group_by in ds.dims:
            if group_by in ds.coords:
                coord_vals = ds.coords[group_by].values
                grouped = [
                    (
                        val.item() if hasattr(val, "item") else val,
                        ds.sel({group_by: val}),
                    )
                    for val in coord_vals
                ]
            else:
                size = ds.sizes[group_by]
                grouped = [(idx, ds.isel({group_by: idx})) for idx in range(size)]
            return grouped, group_by, [group_by]
        if group_by in ds.variables:
            grouped = list(ds.groupby(group_by))
            return grouped, group_by, [group_by]
        raise KeyError(
            f"Group variable or dimension {group_by!r} not found in Dataset "
            f"variables {list(ds.variables)!r}."
        )
    grouped = list(ds.groupby(group_by))
    return grouped, getattr(group_by, "name", None), []


def _dispatch_grouped_dataset(ax, wrapped, ds, args, kwargs, group_by):
    """
    Split an xarray Dataset by dimension, coordinate, or variable.
    """
    grouped, group_title, group_vars = _split_dataset_groups(ds, group_by)

    guide_kw = _pop_guide_kwargs(kwargs)
    cycle = kwargs.pop("cycle", None)
    cycle_kw = kwargs.pop("cycle_kw", None)
    if cycle is not None or cycle_kw is not None:
        ax._parse_cycle(len(grouped), cycle=cycle, cycle_kw=cycle_kw)
    explicit_labels = kwargs.pop("labels", None)
    kwargs.pop("label", None)

    referenced = set()
    for arg in args:
        referenced.update(_collect_data_columns(ds, arg))
    for val in kwargs.values():
        referenced.update(_collect_data_columns(ds, val))
    drop_vars = [v for v in group_vars if v not in referenced]

    all_objs = []
    for idx, (group_name, sub_ds) in enumerate(grouped):
        to_drop = [v for v in drop_vars if v in getattr(sub_ds, "data_vars", ())]
        if to_drop and hasattr(sub_ds, "drop_vars"):
            sub_ds = sub_ds.drop_vars(to_drop)
        sub_kwargs = dict(kwargs)
        if explicit_labels is not None and idx < len(explicit_labels):
            sub_kwargs["label"] = explicit_labels[idx]
        else:
            sub_kwargs["label"] = _format_group_label(group_name)
        res = wrapped(ax, *args, data=sub_ds, **sub_kwargs)
        if isinstance(res, (list, tuple)):
            all_objs.extend(res)
        elif res is not None:
            all_objs.append(res)

    result = _wrap_grouped_artists(all_objs)
    _finalize_grouped_guide(
        ax, result, guide_kw, group_title, autoformat=kwargs.get("autoformat")
    )
    return result


def _dispatch_grouped_call(ax, wrapped, name, keys, keywords, args, kwargs, group_by):
    """
    Split a plotting call by ``hue`` / ``groupby`` / ``by``.
    """
    data = kwargs.pop("data", None)
    if data is None and args and (_is_dataframe(args[0]) or _is_dataset(args[0])):
        data = args[0]
        args = args[1:]
    elif data is None and args and _is_dataarray(args[0]):
        return _dispatch_grouped_dataarray(
            ax, wrapped, keys, args[0], args[1:], kwargs, group_by
        )

    if data is None:
        return _dispatch_grouped_arrays(ax, wrapped, args, kwargs, group_by, name=name)
    if _is_dataset(data):
        return _dispatch_grouped_dataset(ax, wrapped, data, args, kwargs, group_by)
    if _is_dataarray(data):
        return _dispatch_grouped_dataarray(
            ax, wrapped, keys, data, args, kwargs, group_by
        )
    if not _is_dataframe(data):
        raise TypeError(
            "Grouping with 'hue'/'groupby'/'by' and 'data=' requires a pandas DataFrame "
            f"or xarray Dataset/DataArray, got {type(data).__name__}."
        )

    grouped, group_title, group_cols = _split_dataframe_groups(data, group_by)

    handled, result = _try_grouped_wide_dispatch(
        ax, wrapped, name, data, grouped, group_title, group_cols, args, kwargs
    )
    if handled:
        return result

    guide_kw = _pop_guide_kwargs(kwargs)
    cycle = kwargs.pop("cycle", None)
    cycle_kw = kwargs.pop("cycle_kw", None)
    if cycle is not None or cycle_kw is not None:
        ax._parse_cycle(len(grouped), cycle=cycle, cycle_kw=cycle_kw)
    explicit_labels = kwargs.pop("labels", None)
    kwargs.pop("label", None)

    # Keep group columns only if explicitly referenced by args/kwargs
    referenced = set()
    for arg in args:
        referenced.update(_collect_data_columns(data, arg))
    for val in kwargs.values():
        referenced.update(_collect_data_columns(data, val))
    drop_cols = [c for c in group_cols if c not in referenced]

    all_objs = []
    for idx, (group_name, sub_df) in enumerate(grouped):
        if drop_cols:
            sub_df = sub_df.drop(columns=drop_cols)
        sub_kwargs = dict(kwargs)
        if explicit_labels is not None and idx < len(explicit_labels):
            sub_kwargs["label"] = explicit_labels[idx]
        else:
            sub_kwargs["label"] = _format_group_label(group_name)
        res = wrapped(ax, *args, data=sub_df, **sub_kwargs)
        if isinstance(res, (list, tuple)):
            all_objs.extend(res)
        elif res is not None:
            all_objs.append(res)

    result = _wrap_grouped_artists(all_objs)
    _finalize_grouped_guide(
        ax, result, guide_kw, group_title, autoformat=kwargs.get("autoformat")
    )
    return result


def _from_data(data, *args):
    """
    Try to convert positional `key` arguments to `data[key]`. If argument is string
    it could be a valid positional argument like `fmt` so do not raise error.
    """
    if data is None:
        return
    is_df = _is_dataframe(data)
    is_ds = _is_dataset(data)
    args = list(args)
    found_in_data = False
    for i, arg in enumerate(args):
        if isinstance(arg, str):
            try:
                array = data[arg]
            except KeyError:
                pass
            else:
                args[i] = array
                found_in_data = True
        elif (
            is_df
            and isinstance(arg, (list, tuple))
            and arg
            and all(isinstance(item, str) and item in data.columns for item in arg)
        ):
            args[i] = data[list(arg)]
            found_in_data = True
        elif (
            is_ds
            and isinstance(arg, (list, tuple))
            and arg
            and all(isinstance(item, str) and item in data.variables for item in arg)
        ):
            args[i] = _dataset_vars_to_array(data, arg)
            found_in_data = True

    # If only one argument and it wasn't found in data, return the original scalar
    # This prevents scalar values like "none" from becoming ["none"]
    if len(args) == 1 and not found_in_data:
        return args[0]

    return args


def _parse_triangulation_inputs(*args, **kwargs):
    """
    Parse inputs using Matplotlib's `get_from_args_and_kwargs` method.
    Returns a Triangulation object, z values, and updated args/kwargs.
    """
    from matplotlib.tri import Triangulation

    triangulation, args, kwargs = Triangulation.get_from_args_and_kwargs(
        *args, **kwargs
    )
    if not args:
        raise ValueError(
            "No z values provided. Provide at least one positional argument for z."
        )
    z = args[0]  # Assume the first remaining argument is z
    return triangulation, z, args[1:], kwargs


def _parse_triangulation_with_preprocess(
    *keys, keywords=None, allow_extra=True
) -> Callable[[_F], _F]:
    """
    Combines _parse_triangulation with _preprocess_or_redirect for backwards compatibility.
    """

    def _decorator(func: _F) -> _F:
        def triangulation_wrapper(self, *args, **kwargs) -> Any:
            triangulation, z, remaining_args, updated_kwargs = (
                _parse_triangulation_inputs(*args, **kwargs)
            )
            return func(self, triangulation, z, *remaining_args, **updated_kwargs)

        # Manually set the name to the original function's name
        triangulation_wrapper.__name__ = func.__name__

        def _tri_cartopy_default(args, kwargs):
            # If the first parsed argument is already a Triangulation then it may
            # be in projected coordinates, so skip implicit PlateCarree defaults.
            return not (args and isinstance(args[0], Triangulation))

        final_wrapper = _preprocess_or_redirect(
            *keys,
            keywords=keywords,
            allow_extra=allow_extra,
            cartopy_default_transform=_tri_cartopy_default,
        )(triangulation_wrapper)

        # Finally make sure all other metadata is correct
        functools.update_wrapper(final_wrapper, func)
        return cast(_F, final_wrapper)

    return _decorator


def _preprocess_or_redirect(
    *keys, keywords=None, allow_extra=True, cartopy_default_transform=True
) -> Callable[[_F], _F]:
    """
    Redirect internal plotting calls to native matplotlib methods. Also convert
    keyword args to positional and pass arguments through 'data' dictionary.
    """
    # Keyword arguments processed through 'data'
    # Positional arguments are always processed through data
    keywords = keywords or ()
    if isinstance(keywords, str):
        keywords = (keywords,)

    def _decorator(func: _F) -> _F:
        name = func.__name__
        from . import _kwargs_to_args

        @functools.wraps(func)
        def _preprocess_or_redirect(self, *args, **kwargs) -> Any:
            if getattr(self, "_internal_call", None) or (
                getattr(self, "_integration_external", None) is not False
                and context._called_from_seaborn()
            ):
                # Redirect internal matplotlib or seaborn calls to native function
                from ..axes import PlotAxes

                func_native = getattr(super(PlotAxes, self), name)
                return func_native(*args, **kwargs)
            else:
                # Handle seaborn/pandas-style group splitting via hue/groupby/by
                group_by = _not_none(
                    hue=kwargs.pop("hue", None),
                    groupby=kwargs.pop("groupby", None),
                    by=kwargs.pop("by", None),
                )
                if group_by is not None:
                    return _dispatch_grouped_call(
                        self,
                        _preprocess_or_redirect,
                        name,
                        keys,
                        keywords,
                        args,
                        kwargs,
                        group_by,
                    )

                # Process data args
                # NOTE: Raises error if there are more args than keys
                data = kwargs.pop("data", None)
                supports_domain_fill = (
                    len(keys) >= 2
                    and keys[0] in ("x", "y")
                    and keys[1] in ("x", "y", "height")
                    and "z" not in keys
                    and "bins" not in keys
                )
                if (
                    data is None
                    and len(args) == 1
                    and supports_domain_fill
                    and _is_dataarray(args[0])
                    and keys[0] in kwargs
                    and keys[1] not in kwargs
                    and isinstance(kwargs[keys[0]], str)
                ):
                    da = args[0]
                    coord_name = kwargs[keys[0]]
                    if coord_name in da.dims:
                        kwargs.pop(keys[0])
                        other_dims = [d for d in da.dims if d != coord_name]
                        args = (da.transpose(coord_name, *other_dims),)
                    elif coord_name in da.coords:
                        kwargs.pop(keys[0])
                        args = (da.coords[coord_name], da)

                if (
                    data is None
                    and len(args) == 1
                    and (_is_dataframe(args[0]) or _is_dataset(args[0]))
                ):
                    flat_keys = []
                    for key in keys:
                        if isinstance(key, str):
                            flat_keys.append(key)
                        else:
                            flat_keys.extend(key)
                    flat_keys.extend(keywords)
                    if any(
                        key in kwargs and _is_data_column_ref(args[0], kwargs[key])
                        for key in flat_keys
                    ):
                        data = args[0]
                        args = ()

                args, kwargs = _kwargs_to_args(
                    keys, *args, allow_extra=allow_extra, **kwargs
                )
                if data is not None:
                    is_df = _is_dataframe(data)
                    is_ds = _is_dataset(data)
                    used_cols = []
                    domain_from_data = (
                        (is_df or is_ds)
                        and len(args) >= 2
                        and args[0] is not None
                        and _is_data_column_ref(data, args[0])
                        and args[1] is None
                    )
                    if is_df or is_ds:
                        for arg in args:
                            used_cols.extend(_collect_data_columns(data, arg))
                        for key in set(keywords) & set(kwargs):
                            used_cols.extend(_collect_data_columns(data, kwargs[key]))
                    args = _from_data(data, *args)
                    for key in set(keywords) & set(kwargs):
                        kwargs[key] = _from_data(data, kwargs[key])
                    if domain_from_data and supports_domain_fill:
                        if is_df:
                            remaining = [
                                col for col in data.columns if col not in used_cols
                            ]
                            if remaining:
                                args[1] = data[remaining]
                        elif is_ds:
                            remaining = [
                                var for var in data.data_vars if var not in used_cols
                            ]
                            if remaining:
                                domain_dim = (
                                    args[0].dims[0]
                                    if _is_dataarray(args[0]) and args[0].ndim == 1
                                    else None
                                )
                                args[1] = _dataset_vars_to_array(
                                    data, remaining, domain_dim=domain_dim
                                )

                # Impose default coordinate system using parsed inputs. This keeps
                # behavior consistent across positional/keyword/data pathways.
                from ..constructor import Proj

                if self._name == "basemap" and name in BASEMAP_FUNCS:
                    if kwargs.get("latlon", None) is None:
                        kwargs["latlon"] = True
                if self._name == "cartopy" and name in CARTOPY_FUNCS:
                    if kwargs.get("transform", None) is None:
                        use_default_transform = cartopy_default_transform
                        if callable(use_default_transform):
                            use_default_transform = bool(
                                use_default_transform(args, kwargs)
                            )
                        if use_default_transform:
                            kwargs["transform"] = PlateCarree()
                    else:
                        kwargs["transform"] = Proj(kwargs["transform"])

                # Auto-setup matplotlib with the input unit registry
                _load_objects()
                for arg in args:
                    if ndarray is not DataArray and isinstance(arg, DataArray):
                        arg = arg.data
                    if ndarray is not Quantity and isinstance(arg, Quantity):
                        ureg = getattr(arg, "_REGISTRY", None)
                        if hasattr(ureg, "setup_matplotlib"):
                            ureg.setup_matplotlib(True)

                # Sanitize colors
                # Lookup can be a 2-tuple with colormap, and integer denoting the color from that map
                # it also sanitizes if the second color is a float. Note that for float, the color
                # will be picked proportional to idx/255
                from .. import colors as pcolor

                color = kwargs.pop("color", None)
                if isinstance(color, tuple) and len(color) == 2:
                    cmap, color = color
                    color = pcolor._cmap_database.get_cmap(cmap)(color)
                if color is not None:
                    kwargs["color"] = color
                # Call main function
                return func(self, *args, **kwargs)  # call unbound method

        return cast(_F, _preprocess_or_redirect)

    return _decorator


# Stats utiltiies
def _dist_finite(distribution, weights=None):
    """
    Return the finite subset of the distribution together with the matching
    subset of the weights. Used to sanitize input for `_dist_kde`.
    """
    distribution = _to_numpy_array(distribution).ravel()
    if weights is not None:
        weights = _to_numpy_array(weights).ravel()
        if weights.size != distribution.size:
            raise ValueError(
                f"Got {weights.size} weights but {distribution.size} data points."
            )
    mask = np.isfinite(distribution)
    if mask.all():  # no copy needed, and makes repeated calls cheap
        return distribution, weights
    return distribution[mask], None if weights is None else weights[mask]


def _dist_kde(
    distribution,
    *,
    coords=None,
    points=None,
    margin=0.0,
    bw_method=None,
    weights=None,
):
    """
    Return the coordinates and gaussian kernel density estimate of the input
    distribution. This is the single entry point for the kernel density
    estimates drawn by `~ultraplot.axes.PlotAxes.hist` and
    `~ultraplot.axes.PlotAxes.ridgeline`.

    Parameters
    ----------
    distribution : array-like
        The sample. Flattened to 1D and stripped of non-finite values.
    coords : array-like, optional
        The coordinates to evaluate the estimate on. If ``None`` an evenly
        spaced grid is built from the data range (see `points` and `margin`).
    points : int, default: :rc:`kde.points`
        The number of evenly spaced evaluation coordinates. Larger values give
        smoother curves at the cost of speed. Ignored if `coords` was passed.
    margin : float, default: 0
        The fraction of the data range used to pad either side of the
        evaluation grid. Ignored if `coords` was passed.
    bw_method : str, float, or callable, optional
        The bandwidth selector passed to `scipy.stats.gaussian_kde`. Can be
        ``'scott'``, ``'silverman'``, a scalar, or a callable.
    weights : array-like, optional
        The per-sample weights passed to `scipy.stats.gaussian_kde`.

    Returns
    -------
    coords : ndarray
        The evaluation coordinates.
    density : ndarray
        The probability density evaluated on `coords`. Integrates to ``1``.
    """
    # NOTE: scipy is an optional dependency so it is imported lazily here rather
    # than at the top of the module. This is the only place ultraplot needs it.
    try:
        from scipy.stats import gaussian_kde
    except ModuleNotFoundError:
        raise ImportError(
            "Kernel density estimation requires scipy. Install it with "
            "'pip install scipy' or 'pip install ultraplot[stats]'."
        ) from None

    distribution, weights = _dist_finite(distribution, weights)
    if distribution.size < 2:
        raise ValueError(
            "Kernel density estimation requires at least 2 finite data points "
            f"but got {distribution.size}."
        )
    if coords is None:
        from .._config import rc  # avoid a circular import at module load

        try:
            points = int(_not_none(points, rc["kde.points"]))
        except (TypeError, ValueError):
            raise ValueError(
                f"Number of evaluation points must be an integer but got {points!r}."
            ) from None
        if points < 2:
            raise ValueError(
                f"Number of evaluation points must be at least 2 but got {points}."
            )
        lo, hi = distribution.min(), distribution.max()
        pad = margin * (hi - lo)
        coords = np.linspace(lo - pad, hi + pad, points)
    else:
        coords = _to_numpy_array(coords).ravel()

    try:
        density = gaussian_kde(distribution, bw_method=bw_method, weights=weights)
    except np.linalg.LinAlgError:
        raise ValueError(
            "Kernel density estimation failed because the distribution has zero "
            "variance. Pass varying data or use hist=True instead."
        ) from None
    return coords, density(coords)


def _dist_clean(distribution):
    """
    Clean the distribution data for processing by `boxplot` or `violinplot`.
    Handles np.ndarrays where the ndarray is a list of lists of variable sizes.
    """
    if isinstance(distribution, np.ndarray):
        if distribution.dtype == object:
            # Handle list of lists with variable sizes
            return tuple(
                np.array(sublist, dtype=float)
                for sublist in distribution
                if len(sublist) > 0
            )
        else:
            # Handle regular numpy arrays
            if distribution.ndim == 1:
                distribution = distribution[:, None]
            distribution, units = _to_masked_array(distribution)  # no copy needed
            distribution = tuple(
                distribution[..., i].compressed() for i in range(distribution.shape[-1])
            )
            if units is not None:
                distribution = tuple(dist * units for dist in distribution)
            return distribution
    elif isinstance(distribution, list):
        # Handle list of lists directly
        return tuple(
            np.array(sublist, dtype=float)
            for sublist in distribution
            if len(sublist) > 0
        )
    else:
        raise ValueError("Input must be a numpy array or a list of lists")


@_alias_kwargs("plot.statistics")
def _dist_reduce(data, *, means=None, medians=None, **kwargs):
    """
    Reduce statistical distributions to means and medians. Tack on a
    distribution keyword argument for processing down the line.
    """
    # TODO: Permit 3D array with error dimension coming first
    if means and medians:
        warnings._warn_ultraplot(
            "Cannot have both means=True and medians=True. Using former."
        )
        medians = None
    if means or medians:
        distribution, units = _to_masked_array(data)
        distribution = distribution.filled()
        if distribution.ndim != 2:
            raise ValueError(
                f"Expected 2D array for means=True. Got {distribution.ndim}D."
            )
        if units is not None:
            distribution = distribution * units
        if means:
            data = np.nanmean(distribution, axis=0)
        else:
            data = np.nanmedian(distribution, axis=0)
        kwargs["distribution"] = distribution

    # Save argument passed to _error_bars
    return (data, kwargs)


def _dist_range(
    data,
    distribution,
    *,
    errdata=None,
    absolute=False,
    label=False,
    stds=None,
    pctiles=None,
    stds_default=None,
    pctiles_default=None,
):
    """
    Return a plottable characteristic range for the statistical distribution
    relative to the input coordinate (generally a mean or median).
    """
    # Parse stds arguments
    # NOTE: Have to guard against "truth value of an array is ambiguous" errors
    if stds is True:
        stds = stds_default
    elif stds is False or stds is None:
        stds = None
    else:
        stds = np.atleast_1d(stds)
        if stds.size == 1:
            stds = sorted((-stds.item(), stds.item()))
        elif stds.size != 2:
            raise ValueError("Expected scalar or length-2 stdev specification.")

    # Parse pctiles arguments
    if pctiles is True:
        pctiles = pctiles_default
    elif pctiles is False or pctiles is None:
        pctiles = None
    else:
        pctiles = np.atleast_1d(pctiles)
        if pctiles.size == 1:
            delta = (100 - pctiles.item()) / 2.0
            pctiles = sorted((delta, 100 - delta))
        elif pctiles.size != 2:
            raise ValueError("Expected scalar or length-2 pctiles specification.")

    # Incompatible settings
    if distribution is None and any(_ is not None for _ in (stds, pctiles)):
        raise ValueError(
            "To automatically compute standard deviations or percentiles on "
            "columns of data you must pass means=True or medians=True."
        )
    if stds is not None and pctiles is not None:
        warnings._warn_ultraplot(
            "Got both a standard deviation range and a percentile range for "
            "auto error indicators. Using the standard deviation range."
        )
        pctiles = None
    if distribution is not None and errdata is not None:
        stds = pctiles = None
        warnings._warn_ultraplot(
            "You explicitly provided the error bounds but also requested "
            "automatically calculating means or medians on data columns. "
            'It may make more sense to use the "stds" or "pctiles" keyword args '
            "and have *ultraplot* calculate the error bounds."
        )

    # Compute error data in format that can be passed to maxes.Axes.errorbar()
    # NOTE: Include option to pass symmetric deviation from central points
    if errdata is not None:
        # Manual error data
        if data.ndim != 1:
            raise ValueError(
                "Passing both 2D data coordinates and 'errdata' is not yet supported."
            )
        label_default = "uncertainty"
        err = _to_numpy_array(errdata)
        if (
            err.ndim not in (1, 2)
            or err.shape[-1] != data.size
            or err.ndim == 2
            and err.shape[0] != 2
        ):
            raise ValueError(
                f"Input 'errdata' has shape {err.shape}. Expected (2, {data.size})."
            )
        if err.ndim == 1:
            abserr = err
            err = np.empty((2, err.size))
            err[0, :] = data - abserr  # translated back to absolute deviations below
            err[1, :] = data + abserr
    elif stds is not None:
        # Standard deviations
        # NOTE: Invalid values were handled by _dist_reduce
        label_default = rf"{abs(stds[1])}$\sigma$ range"
        stds = _to_numpy_array(stds)[:, None]
        err = data + stds * np.nanstd(distribution, axis=0)
    elif pctiles is not None:
        # Percentiles
        # NOTE: Invalid values were handled by _dist_reduce
        label_default = f"{pctiles[1] - pctiles[0]}% range"
        err = np.nanpercentile(distribution, pctiles, axis=0)
    else:
        warnings._warn_ultraplot(
            "Error indications are missing from the dataset reduced by a "
            "mean or median operation. Consider passing e.g. bars=True."
        )
        err = None

    # Adjust error bounds
    if err is not None and not absolute:  # for errorbar() ingestion
        err = err - data
        err[0, :] *= -1  # absolute deviations from central points

    # Apply legend entry
    if isinstance(label, str):
        pass
    elif label:  # e.g. label=True says to use a default label
        label = label_default
    else:
        label = None

    return err, label


def _safe_mask(mask, *args):
    """
    Safely apply the mask to the input arrays, accounting for existing masked
    or invalid values. Values matching ``False`` are set to `np.nan`.
    """
    # NOTE: Could also convert unmasked data to masked. But other way around is
    # easier becase np.ma gives us correct fill values for data subtypes.
    _load_objects()
    invalid = ~mask  # True if invalid
    args_masked = []
    for data in args:
        data, units = _to_masked_array(data, copy=True)
        nan = data.fill_value
        data = data.filled()
        if data.size > 1 and data.shape != invalid.shape:
            raise ValueError(
                f"Mask shape {mask.shape} incompatible with array shape {data.shape}."
            )
        if data.size == 1 or invalid.size == 1:  # NOTE: happens with _restrict_inbounds
            pass
        elif invalid.size == 1:
            data = nan if invalid.item() else data
        elif data.size > 1:
            data[invalid] = nan
        if units is not None:
            data = data * units
        args_masked.append(data)
    return args_masked[0] if len(args_masked) == 1 else args_masked


def _safe_range(data, lo=0, hi=100):
    """
    Safely return the minimum and maximum (default) or percentile range accounting
    for masked values. Use min and max functions when possible for speed. Return
    ``None`` if we fail to get a valid range.
    """
    _load_objects()
    data, units = _to_masked_array(data)
    data = data.compressed()  # remove all invalid values
    min_ = max_ = None
    if data.size:
        min_ = np.min(data) if lo <= 0 else np.percentile(data, lo)
        if hasattr(min_, "dtype") and np.issubdtype(min_.dtype, np.integer):
            min_ = np.float64(min_)
        try:
            is_finite = np.isfinite(min_)
        except TypeError:
            is_finite = True
        if not is_finite:
            min_ = None
        elif units is not None:
            min_ *= units
    if data.size:
        max_ = np.max(data) if hi >= 100 else np.percentile(data, hi)
        if hasattr(max_, "dtype") and np.issubdtype(max_.dtype, np.integer):
            max_ = np.float64(max_)
        try:
            is_finite = np.isfinite(min_)
        except TypeError:
            is_finite = True
        if not is_finite:
            max_ = None
        elif units is not None:
            max_ *= units
    return min_, max_


# Metadata utilities
def _meta_coords(*args, which="x", **kwargs):
    """
    Return the index arrays associated with string coordinates and
    keyword arguments updated with index locators and formatters.
    """
    # NOTE: Why FixedLocator and not IndexLocator? The ticks chosen by the latter
    # depend on other plotted content.
    # NOTE: Why IndexFormatter and not FixedFormatter? The former ensures labels
    # correspond to indices while the latter can mysteriously truncate labels.
    from ..constructor import Formatter, Locator

    res = []
    for data in args:
        data = _to_duck_array(data)
        if not _is_categorical(data):
            res.append(data)
            continue
        if data.ndim > 1:
            raise ValueError("Non-1D string coordinate input is unsupported.")
        ticks = np.arange(len(data))
        labels = list(map(str, _to_numpy_array(data)))
        kwargs.setdefault(which + "locator", Locator(ticks))
        kwargs.setdefault(which + "formatter", Formatter(labels, index=True))
        kwargs.setdefault(which + "minorlocator", Locator("null"))
        res.append(ticks)  # use these as data coordinates
    return (*res, kwargs)


def _meta_labels(data, axis=0, always=True):
    """
    Return the array-like "labels" along axis `axis`. If `always` is ``False``
    we return ``None`` for simple ndarray input.
    """
    # NOTE: Previously inferred 'axis 1' metadata of 1D variable using the
    # data values metadata but that is incorrect. The paradigm for 1D plots
    # is we have row coordinates representing x, data values representing y,
    # and column coordinates representing individual series.
    _load_objects()
    labels = None
    if axis not in (0, 1, 2):
        raise ValueError(f"Invalid axis {axis}.")
    if isinstance(data, (ndarray, Quantity)):
        if not always:
            pass
        elif axis < data.ndim:
            labels = np.arange(data.shape[axis])
        else:  # requesting 'axis 1' on a 1D array
            labels = np.array([0])
    # Xarray object
    # NOTE: Even if coords not present .coords[dim] auto-generates indices
    elif isinstance(data, DataArray):
        if axis < data.ndim:
            labels = data.coords[data.dims[axis]]
        elif not always:
            pass
        else:
            labels = np.array([0])
    # Pandas object
    elif isinstance(data, (DataFrame, Series, Index)):
        if axis == 0 and isinstance(data, (DataFrame, Series)):
            labels = data.index
        elif axis == 1 and isinstance(data, (DataFrame,)):
            labels = data.columns
        elif not always:
            pass
        else:  # beyond dimensionality
            labels = np.array([0])
    # Everything else
    # NOTE: Ensure data is at least 1D in _to_duck_array so this covers everything
    else:
        raise ValueError(f"Unrecognized array type {type(data)}.")
    return labels


def _meta_title(data, include_units=True):
    """
    Return the "title" of an array-like object with metadata.
    Include units in the title if `include_units` is ``True``.
    """
    _load_objects()
    title = units = None
    if isinstance(data, ndarray):
        pass
    # Xarray object with possible long_name, standard_name, and units attributes.
    # Output depends on if units is True. Prefer long_name (come last in loop).
    elif isinstance(data, DataArray):
        title = getattr(data, "name", None)
        for key in ("standard_name", "long_name"):
            title = data.attrs.get(key, title)
        if include_units:
            units = _meta_units(data)
    # Pandas object. DataFrame has no native name attribute but user can add one
    # See: https://github.com/pandas-dev/pandas/issues/447
    elif isinstance(data, (DataFrame, Series, Index)):
        title = getattr(data, "name", None) or None
    # Pint Quantity
    elif isinstance(data, Quantity):
        if include_units:
            units = _meta_units(data)
    # Add units or return units alone
    if title and units:
        title = f"{title} ({units})"
    else:
        title = title or units
    if title is not None:
        title = str(title).strip()
    return title


def _meta_units(data):
    """
    Get the unit string from the `xarray.DataArray` attributes or the
    `pint.Quantity`. Format the latter with :rcraw:`unitformat`.
    """
    _load_objects()
    # Get units from the attributes
    if ndarray is not DataArray and isinstance(data, DataArray):
        units = data.attrs.get("units", None)
        data = data.data
        if units is not None:
            return units
    # Get units from the quantity
    if ndarray is not Quantity and isinstance(data, Quantity):
        from .._config import rc

        fmt = rc.unitformat
        try:
            units = format(data.units, fmt)
        except (TypeError, ValueError):
            warnings._warn_ultraplot(
                f"Failed to format pint quantity with format string {fmt!r}."
            )
        else:
            if "L" in fmt:  # auto-apply LaTeX math indicator
                units = "$" + units + "$"
            return units


# Geographic utiltiies
def _geo_basemap_1d(x, *ys, xmin=-180, xmax=180):
    """
    Fix basemap geographic 1D data arrays.
    """
    ys = _geo_clip(*ys)
    x_orig, ys_orig, ys = x, ys, []
    for y_orig in ys_orig:
        x, y = _geo_inbounds(x_orig, y_orig, xmin=xmin, xmax=xmax)
        ys.append(y)
    return (x, *ys)


def _geo_basemap_2d(x, y, *zs, xmin=-180, xmax=180, globe=False):
    """
    Fix basemap geographic 2D data arrays.
    """
    y = _geo_clip(y)
    x_orig, y_orig, zs_orig, zs = x, y, zs, []
    for z_orig in zs_orig:
        x, y, z = x_orig, y_orig, z_orig
        x, z = _geo_inbounds(x, z, xmin=xmin, xmax=xmax)
        if globe and z is not None and x.ndim == 1 and y.ndim == 1:
            x, y, z = _geo_globe(x, y, z, xmin=xmin, modulo=False)
        zs.append(z)
    return (x, y, *zs)


def _geo_cartopy_1d(x, *ys):
    """
    Fix cartopy geographic 1D data arrays.
    """
    ys = _geo_clip(ys)
    return (x, *ys)


def _geo_cartopy_2d(x, y, *zs, globe=False):
    """
    Fix cartopy geographic 2D data arrays.
    """
    y = _geo_clip(y)
    x_orig, y_orig, zs_orig = x, y, zs
    zs = []
    for z_orig in zs_orig:
        x, y, z = x_orig, y_orig, z_orig
        if globe and z is not None and x.ndim == 1 and y.ndim == 1:
            x, y, z = _geo_globe(x, y, z, modulo=True)
        zs.append(z)
    return (x, y, *zs)


def _geo_clip(*ys):
    """
    Ensure latitudes fall within ``-90`` to ``90``. Important if we
    add graticule edges with `edges`.
    """
    ys = tuple(np.clip(y, -90, 90) for y in ys)
    return ys[0] if len(ys) == 1 else ys


def _geo_inbounds(x, y, xmin=-180, xmax=180):
    """
    Fix conflicts with map coordinates by rolling the data to fall between the
    minimum and maximum longitudes and masking out-of-bounds data points.
    """
    # Roll in same direction if some points on right-edge extend
    # more than 360 above min longitude; *they* should be on left side
    if x.ndim != 1:
        return x, y
    lonroll = np.where(x > xmin + 360)[0]  # tuple of ids
    if lonroll.size:  # non-empty
        roll = x.size - lonroll.min()
        x = np.roll(x, roll)
        y = np.roll(y, roll, axis=-1)
        x[:roll] -= 360  # make monotonic
    # Set NaN where data not in range xmin, xmax. Must be done for regional smaller
    # projections or get weird side-effects from valid data outside boundaries
    y, units = _to_masked_array(y)
    nan = y.fill_value
    y = y.filled()
    if not y.shape:
        pass
    elif x.size - 1 == y.shape[-1]:  # test western/eastern grid cell edges
        mask = (x[1:] < xmin) | (x[:-1] > xmax)
        y[..., mask] = nan
    elif x.size == y.shape[-1]:  # test the centers and pad by one for safety
        (where,) = np.where((x < xmin) | (x > xmax))
        y[..., where[1:-1]] = nan
    return x, y


def _geo_globe(x, y, z, xmin=-180, modulo=False):
    """
    Ensure global coverage by fixing gaps over poles and across
    longitude seams. Increases the size of the arrays.
    """
    # Cover gaps over poles by appending polar data
    with np.errstate(all="ignore"):
        p1 = np.mean(z[0, :])  # do not ignore NaN if present
        p2 = np.mean(z[-1, :])
    ps = (-90, 90) if (y[0] < y[-1]) else (90, -90)
    z1 = np.repeat(p1, z.shape[1])
    z2 = np.repeat(p2, z.shape[1])
    y = ma.concatenate((ps[:1], y, ps[1:]))
    z = ma.concatenate((z1[None, :], z, z2[None, :]), axis=0)
    # Cover gaps over cartopy longitude seam
    # Ensure coordinates span 360 after modulus
    if modulo:
        if x[0] % 360 != (x[-1] + 360) % 360:
            x = ma.concatenate((x, (x[0] + 360,)))
            z = ma.concatenate((z, z[:, :1]), axis=1)
    # Cover gaps over basemap longitude seam
    # Ensure coordinates span exactly 360
    else:
        # Interpolate coordinate centers to seam. Size possibly augmented by 2
        if x.size == z.shape[1]:
            if x[0] + 360 != x[-1]:
                xi = np.array([x[-1], x[0] + 360])  # input coordinates
                xq = xmin + 360  # query coordinate
                zq = ma.concatenate((z[:, -1:], z[:, :1]), axis=1)
                zq = (zq[:, :1] * (xi[1] - xq) + zq[:, 1:] * (xq - xi[0])) / (
                    xi[1] - xi[0]
                )  # noqa: E501
                x = ma.concatenate(((xmin,), x, (xmin + 360,)))
                z = ma.concatenate((zq, z, zq), axis=1)
        # Extend coordinate edges to seam. Size possibly augmented by 1.
        elif x.size - 1 == z.shape[1]:
            if x[0] != xmin:
                x = ma.append(xmin, x)
                x[-1] = xmin + 360
                z = ma.concatenate((z[:, -1:], z), axis=1)
        else:
            raise ValueError("Unexpected shapes of coordinates or data arrays.")
    return x, y, z
