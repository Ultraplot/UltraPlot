from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Iterable, Optional, Tuple, Union

import matplotlib.axes as maxes
import matplotlib.patches as mpatches
import matplotlib.path as mpath
import matplotlib.text as mtext
import numpy as np
from matplotlib import cm as mcm
from matplotlib import colors as mcolors
from matplotlib.colors import is_color_like as _mpl_is_color_like
from matplotlib import lines as mlines
from matplotlib import legend as mlegend
from matplotlib import legend_handler as mhandler
from matplotlib.markers import MarkerStyle

from ._config import rc
from .internals import (
    _alias_kwargs,
    _not_none,
    _pop_props,
    context,
    docstring,
    guides,
    inputs,
    rcsetup,
)
from .utils import _fontsize_to_pt, units

try:
    from typing import override
except ImportError:
    from typing_extensions import override

try:  # optional cartopy-dependent geometry support
    import cartopy.crs as ccrs
    from cartopy.io import shapereader as cshapereader
    from cartopy.mpl.feature_artist import FeatureArtist as _CartopyFeatureArtist
    from cartopy.mpl.path import shapely_to_path as _cartopy_shapely_to_path
except Exception:
    ccrs = None
    cshapereader = None
    _CartopyFeatureArtist = None
    _cartopy_shapely_to_path = None

try:  # optional shapely support for direct geometry legend handles
    from shapely.geometry.base import BaseGeometry as _ShapelyBaseGeometry
    from shapely.ops import unary_union as _shapely_unary_union
except Exception:
    _ShapelyBaseGeometry = None
    _shapely_unary_union = None

__all__ = [
    "Legend",
    "LegendEntry",
    "GeometryEntry",
]


def _wedge_legend_patch(
    legend,
    orig_handle,
    xdescent,
    ydescent,
    width,
    height,
    fontsize,
):
    """
    Draw wedge-shaped legend keys for pie wedge handles.
    """
    center = (-xdescent + width * 0.5, -ydescent + height * 0.5)
    radius = 0.5 * min(width, height)
    theta1 = float(getattr(orig_handle, "theta1", 0.0))
    theta2 = float(getattr(orig_handle, "theta2", 300.0))
    if theta2 == theta1:
        theta2 = theta1 + 300.0
    return mpatches.Wedge(center, radius, theta1=theta1, theta2=theta2)


class LegendEntry(mlines.Line2D):
    """
    Convenience artist for custom legend entries.

    This is a lightweight wrapper around `matplotlib.lines.Line2D` that
    initializes with empty data so it can be passed directly to
    `Axes.legend()` or `Figure.legend()` handles.
    """

    def __init__(
        self,
        label=None,
        *,
        color=None,
        line=True,
        marker=None,
        linestyle="-",
        linewidth=2,
        markersize=6,
        markerfacecolor=None,
        markeredgecolor=None,
        markeredgewidth=None,
        alpha=None,
        marker_capstyle=None,
        marker_joinstyle=None,
        marker_transform=None,
        **kwargs,
    ):
        # ``Line2D`` exposes capstyle/joinstyle/transform/fillstyle only via the
        # marker object, not as kwargs. Wrap the marker spec in a ``MarkerStyle``
        # so these properties survive into the rendered legend entry. Pop
        # ``fillstyle`` from kwargs first so it doesn't reach ``Line2D.__init__``
        # twice when ``MarkerStyle`` consumes it.
        fillstyle = kwargs.pop("fillstyle", None)
        if (
            marker_capstyle is not None
            or marker_joinstyle is not None
            or marker_transform is not None
            or fillstyle is not None
        ) and not isinstance(marker, MarkerStyle):
            marker_kw = {}
            if marker_capstyle is not None:
                marker_kw["capstyle"] = marker_capstyle
            if marker_joinstyle is not None:
                marker_kw["joinstyle"] = marker_joinstyle
            if marker_transform is not None:
                marker_kw["transform"] = marker_transform
            if fillstyle is not None:
                marker_kw["fillstyle"] = fillstyle
            marker = MarkerStyle(marker, **marker_kw)
        marker = "o" if marker is None and not line else marker
        linestyle = "none" if not line else linestyle
        if markerfacecolor is None and color is not None:
            markerfacecolor = color
        if markeredgecolor is None and color is not None:
            markeredgecolor = color
        super().__init__(
            [],
            [],
            label=label,
            color=color,
            marker=marker,
            linestyle=linestyle,
            linewidth=linewidth,
            markersize=markersize,
            markerfacecolor=markerfacecolor,
            markeredgecolor=markeredgecolor,
            markeredgewidth=markeredgewidth,
            alpha=alpha,
            **kwargs,
        )

    @classmethod
    def line(cls, label=None, **kwargs):
        """
        Build a line-style legend entry.
        """
        return cls(label=label, line=True, **kwargs)

    @classmethod
    def marker(cls, label=None, marker="o", **kwargs):
        """
        Build a marker-style legend entry.
        """
        return cls(label=label, line=False, marker=marker, **kwargs)


class _Line2DLegendHandler(mhandler.HandlerLine2D):
    """
    Match single-point marker plots by hiding the legend connector line.
    """

    def create_artists(self, legend, orig_handle, *args, **kwargs):
        artists = super().create_artists(legend, orig_handle, *args, **kwargs)
        if isinstance(orig_handle, LegendEntry):
            return artists
        marker = orig_handle.get_marker()
        if marker in (None, "", "none", "None"):
            return artists
        try:
            xdata = orig_handle.get_xdata(orig=False)
            ydata = orig_handle.get_ydata(orig=False)
        except Exception:
            return artists
        if len(np.atleast_1d(xdata)) <= 1 and len(np.atleast_1d(ydata)) <= 1:
            for artist in artists:
                if isinstance(artist, mlines.Line2D):
                    artist.set_linestyle("None")
        return artists


_GEOMETRY_SHAPE_PATHS = {
    "circle": mpath.Path.unit_circle(),
    "square": mpath.Path.unit_rectangle(),
    "triangle": mpath.Path.unit_regular_polygon(3),
    "diamond": mpath.Path.unit_regular_polygon(4),
    "pentagon": mpath.Path.unit_regular_polygon(5),
    "hexagon": mpath.Path.unit_regular_polygon(6),
    "star": mpath.Path.unit_regular_star(5),
    "rectangle": mpath.Path(
        [[0, 0], [2, 0], [2, 1], [0, 1], [0, 0]], closed=True, readonly=True
    ),
    "line": mpath.Path([[0, 0], [1, 0]], readonly=True),
}
_GEOMETRY_SHAPE_ALIASES = {
    "box": "square",
    "rect": "rectangle",
    "rec": "rectangle",
    "tri": "triangle",
    "pent": "pentagon",
    "hex": "hexagon",
}
_DEFAULT_GEO_JOINSTYLE = "bevel"


def _normalize_shape_name(value: str) -> str:
    """
    Normalize geometry shape shorthand names.
    """
    key = str(value).strip().lower().replace("_", "").replace("-", "").replace(" ", "")
    return _GEOMETRY_SHAPE_ALIASES.get(key, key)


def _normalize_country_resolution(resolution: str) -> str:
    """
    Normalize Natural Earth shorthand resolution.
    """
    value = str(resolution).strip().lower()
    if value in {"10", "10m"}:
        return "10m"
    if value in {"50", "50m"}:
        return "50m"
    if value in {"110", "110m"}:
        return "110m"
    raise ValueError(
        f"Invalid country resolution {resolution!r}. "
        "Use one of: '10m', '50m', '110m'."
    )


def _country_geometry_for_legend(geometry: Any, *, include_far: bool = False) -> Any:
    """
    Reduce multi-part country geometry for readability while preserving local islands.

    This avoids tiny legend glyphs for countries with distant overseas territories
    (e.g., Netherlands in Natural Earth datasets), but tries to keep nearby islands.
    """
    if include_far:
        return geometry
    geoms = getattr(geometry, "geoms", None)
    if geoms is None:
        return geometry
    parts = []
    for part in geoms:
        area = float(getattr(part, "area", 0.0) or 0.0)
        if area > 0:
            parts.append((area, part))
    if not parts:
        return geometry
    dominant = max(parts, key=lambda item: item[0])[1]

    # Preserve local components near the dominant polygon (e.g. nearby coastal islands)
    # while dropping very distant territories that make legend glyphs too tiny.
    minx, miny, maxx, maxy = dominant.bounds
    span = max(maxx - minx, maxy - miny, 1e-6)
    neighborhood = dominant.buffer(1.5 * span)
    keep = [part for _, part in parts if part.intersects(neighborhood)]
    if not keep:
        return dominant
    if len(keep) == 1:
        return keep[0]
    if _shapely_unary_union is None:
        return dominant
    try:
        return _shapely_unary_union(keep)
    except Exception:
        return dominant


def _resolve_country_projection(country_proj: Any) -> Any:
    """
    Resolve shorthand strings to cartopy projections for country legend geometries.
    """
    if country_proj is None:
        return None
    if callable(country_proj) and not hasattr(country_proj, "project_geometry"):
        return country_proj
    if hasattr(country_proj, "project_geometry"):
        return country_proj
    if isinstance(country_proj, str):
        if ccrs is None:
            raise ValueError(
                "country_proj requires cartopy. Install cartopy or pass a callable."
            )
        key = (
            country_proj.strip()
            .lower()
            .replace("_", "")
            .replace("-", "")
            .replace(" ", "")
        )
        mapping = {
            "platecarree": ccrs.PlateCarree,
            "pc": ccrs.PlateCarree,
            "mercator": ccrs.Mercator,
            "robinson": ccrs.Robinson,
            "mollweide": ccrs.Mollweide,
            "equalearth": ccrs.EqualEarth,
            "orthographic": ccrs.Orthographic,
        }
        if key not in mapping:
            raise ValueError(
                f"Unknown country_proj {country_proj!r}. "
                "Use a cartopy CRS, callable, or one of: "
                + ", ".join(sorted(mapping))
                + "."
            )
        # Orthographic needs center lon/lat.
        if key == "orthographic":
            return mapping[key](0, 0)
        return mapping[key]()
    raise ValueError(
        "country_proj must be None, a cartopy CRS, a projection name string, or "
        "a callable accepting and returning a geometry."
    )


def _project_geometry_for_legend(geometry: Any, country_proj: Any) -> Any:
    """
    Project geometry for legend rendering when requested.
    """
    projection = _resolve_country_projection(country_proj)
    if projection is None:
        return geometry
    if callable(projection) and not hasattr(projection, "project_geometry"):
        out = projection(geometry)
        if out is None:
            raise ValueError("country_proj callable returned None geometry.")
        return out
    if ccrs is None:
        raise ValueError(
            "country_proj cartopy projection requested but cartopy missing."
        )
    try:
        return projection.project_geometry(geometry, src_crs=ccrs.PlateCarree())
    except TypeError:
        return projection.project_geometry(geometry, ccrs.PlateCarree())


@lru_cache(maxsize=256)
def _resolve_country_geometry(
    code: str, resolution: str = "110m", include_far: bool = False
):
    """
    Resolve a country shorthand code (e.g., ``AU`` or ``AUS``) to a geometry.
    """
    if cshapereader is None:
        raise ValueError(
            "Country shorthand requires cartopy's shapereader support. "
            "Pass a shapely geometry directly instead."
        )
    key = str(code).strip().upper()
    if not key:
        raise ValueError("Country shorthand cannot be empty.")
    resolution = _normalize_country_resolution(resolution)
    try:
        path = cshapereader.natural_earth(
            resolution=resolution,
            category="cultural",
            name="admin_0_countries",
        )
        reader = cshapereader.Reader(path)
    except Exception as exc:
        raise ValueError(
            "Unable to load Natural Earth country geometries for shorthand parsing. "
            "This usually means cartopy data is not available offline yet. "
            "Pass a shapely geometry directly (e.g. from GeoPandas), or pre-download "
            "the Natural Earth dataset."
        ) from exc

    fields = (
        "ADM0_A3",
        "ISO_A3",
        "ISO_A3_EH",
        "SOV_A3",
        "SU_A3",
        "GU_A3",
        "BRK_A3",
        "ADM0_A3_US",
        "ISO_A2",
        "ISO_A2_EH",
        "ABBREV",
        "NAME",
        "NAME_LONG",
        "ADMIN",
    )
    for record in reader.records():
        attrs = record.attributes or {}
        values = {str(attrs.get(field, "")).strip().upper() for field in fields}
        values.discard("")
        if key in values:
            return _country_geometry_for_legend(
                record.geometry, include_far=include_far
            )
    raise ValueError(f"Unknown country shorthand {code!r}.")


def _geometry_to_path(
    geometry: Any,
    *,
    country_reso: str = "110m",
    country_territories: bool = False,
    country_proj: Any = None,
) -> mpath.Path:
    """
    Convert geometry/path shorthand input to a matplotlib path.
    """
    if isinstance(geometry, mpath.Path):
        return geometry
    if isinstance(geometry, str):
        spec = geometry.strip()
        shape = _normalize_shape_name(spec)
        if shape in _GEOMETRY_SHAPE_PATHS:
            return _GEOMETRY_SHAPE_PATHS[shape]
        if spec.lower().startswith("country:"):
            geometry = _resolve_country_geometry(
                spec.split(":", 1)[1],
                country_reso,
                include_far=country_territories,
            )
            geometry = _project_geometry_for_legend(geometry, country_proj)
        elif spec.isalpha() and len(spec) in (2, 3):
            geometry = _resolve_country_geometry(
                spec,
                country_reso,
                include_far=country_territories,
            )
            geometry = _project_geometry_for_legend(geometry, country_proj)
        else:
            options = ", ".join(sorted(_GEOMETRY_SHAPE_PATHS))
            raise ValueError(
                f"Unknown geometry shorthand {geometry!r}. "
                f"Use a shapely geometry, country code, or one of: {options}."
            )
    if hasattr(geometry, "geom_type") and _cartopy_shapely_to_path is not None:
        return _cartopy_shapely_to_path(geometry)
    raise TypeError(
        "Geometry must be a matplotlib Path, shapely geometry, geometry shorthand, "
        "or country shorthand."
    )


def _fit_path_to_handlebox(
    path: mpath.Path,
    *,
    xdescent: float,
    ydescent: float,
    width: float,
    height: float,
    pad: float = 0.08,
    preserve_aspect: bool = True,
) -> mpath.Path:
    """
    Normalize an arbitrary path into the legend-handle box.
    """
    verts = np.array(path.vertices, copy=True, dtype=float)
    finite = np.isfinite(verts).all(axis=1)
    if not finite.any():
        return mpath.Path.unit_rectangle()
    xmin, ymin = verts[finite].min(axis=0)
    xmax, ymax = verts[finite].max(axis=0)
    dx = max(float(xmax - xmin), 1e-12)
    dy = max(float(ymax - ymin), 1e-12)
    px = max(width * pad, 0.0)
    py = max(height * pad, 0.0)
    span_x = max(width - 2 * px, 1e-12)
    span_y = max(height - 2 * py, 1e-12)
    cx = -xdescent + width * 0.5
    cy = -ydescent + height * 0.5
    if preserve_aspect:
        scale_x = scale_y = min(span_x / dx, span_y / dy)
    else:
        scale_x = span_x / dx
        scale_y = span_y / dy
    verts[finite, 0] = (verts[finite, 0] - (xmin + xmax) * 0.5) * scale_x + cx
    verts[finite, 1] = (verts[finite, 1] - (ymin + ymax) * 0.5) * scale_y + cy
    return mpath.Path(
        verts, None if path.codes is None else np.array(path.codes, copy=True)
    )


def _feature_geometry_path(handle: Any) -> Optional[mpath.Path]:
    """
    Extract the first geometry path from a cartopy feature artist.
    """
    feature = getattr(handle, "_feature", None)
    if feature is None or _cartopy_shapely_to_path is None:
        return None
    geoms = getattr(feature, "geometries", None)
    if geoms is None:
        return None
    try:
        iterator = iter(geoms())
    except Exception:
        return None
    try:
        geometry = next(iterator)
    except StopIteration:
        return None
    try:
        return _cartopy_shapely_to_path(geometry)
    except Exception:
        return None


def _first_scalar(value: Any, default: Any = None) -> Any:
    """
    Return first scalar from lists/arrays used by collection-style artists.
    """
    if value is None:
        return default
    if isinstance(value, np.ndarray):
        if value.size == 0:
            return default
        if value.ndim == 0:
            return value.item()
        if value.ndim >= 2:
            item = value[0]
        else:
            item = value
        if isinstance(item, np.ndarray) and item.size == 1:
            return item.item()
        return item
    if isinstance(value, (list, tuple)):
        if not value:
            return default
        item = value[0]
        if isinstance(item, np.ndarray) and item.size == 1:
            return item.item()
        return item
    return value


def _patch_joinstyle(value: Any, default: str = _DEFAULT_GEO_JOINSTYLE) -> str:
    """
    Resolve patch joinstyle from artist methods/kwargs with a sensible default.
    """
    getter = getattr(value, "get_joinstyle", None)
    if callable(getter):
        try:
            joinstyle = getter()
        except Exception:
            joinstyle = None
        if joinstyle:
            return joinstyle
    kwargs = getattr(value, "_kwargs", None)
    if isinstance(kwargs, dict):
        for key in ("joinstyle", "solid_joinstyle", "linejoin"):
            joinstyle = kwargs.get(key, None)
            if joinstyle:
                return joinstyle
    return default


def _patch_color(
    orig_handle: Any,
    prop: str,
    default: Any = None,
) -> Any:
    """
    Resolve a patch color, preferring the artist's original color spec.

    Collection-like artists often report post-alpha RGBA arrays from
    `get_facecolor()` / `get_edgecolor()`. If we then also copy `alpha`, the
    legend proxy ends up visually double-dimmed. Prefer the original color
    attributes when available so patch proxies can apply alpha once.
    """
    original = getattr(orig_handle, f"_original_{prop}", None)
    if original is not None:
        value = _first_scalar(original, default=None)
        if value is not None:
            return value
    getter = getattr(orig_handle, f"get_{prop}", None)
    if not callable(getter):
        return default
    try:
        value = getter()
    except Exception:
        return default
    return _first_scalar(value, default=default)


_PATCH_STYLE_PROP_SPECS = {
    "facecolor": {"default": "none", "transform": None},
    "edgecolor": {"default": "none", "transform": None},
    "linewidth": {"default": 0.0, "transform": _first_scalar},
    "linestyle": {"default": None, "transform": _first_scalar},
    "hatch": {"default": None, "transform": None},
    "hatch_linewidth": {"default": None, "transform": None},
    "fill": {"default": None, "transform": None},
    "alpha": {"default": None, "transform": None},
    "capstyle": {"default": None, "transform": None},
}


def _copy_patch_style(
    legend_handle: mpatches.Patch,
    orig_handle: Any,
    *,
    joinstyle_default: str = _DEFAULT_GEO_JOINSTYLE,
) -> None:
    """
    Copy common patch-style properties from source artist to legend proxy.

    Matplotlib does not provide a reliable generic style-transfer API for
    cross-family artists here. In particular, `Artist.update_from()` is not
    safe for `Collection -> Patch` copies like `FeatureArtist -> PathPatch`,
    and `properties()` still leaves us to normalize collection-valued fields.
    So this helper intentionally copies the shared patch-style surface only.
    """
    for prop, spec in _PATCH_STYLE_PROP_SPECS.items():
        setter = getattr(legend_handle, f"set_{prop}", None)
        if not callable(setter):
            continue
        default = spec["default"]
        if prop in ("facecolor", "edgecolor"):
            value = _patch_color(orig_handle, prop, default=default)
        else:
            getter = getattr(orig_handle, f"get_{prop}", None)
            if not callable(getter):
                continue
            try:
                value = getter()
            except Exception:
                continue
            transform = spec["transform"]
            if transform is not None:
                value = transform(value, default=default)
            elif value is None:
                value = default
        if value is not None:
            setter(value)
    legend_handle.set_joinstyle(
        _patch_joinstyle(orig_handle, default=joinstyle_default)
    )


def _feature_legend_patch(
    legend,
    orig_handle,
    xdescent,
    ydescent,
    width,
    height,
    fontsize,
):
    """
    Draw a normalized geometry path for cartopy feature artists.
    """
    path = _feature_geometry_path(orig_handle)
    if path is None:
        path = mpath.Path.unit_rectangle()
    path = _fit_path_to_handlebox(
        path,
        xdescent=xdescent,
        ydescent=ydescent,
        width=width,
        height=height,
        preserve_aspect=False,
    )
    return mpatches.PathPatch(path, joinstyle=_DEFAULT_GEO_JOINSTYLE)


def _shapely_geometry_patch(
    legend,
    orig_handle,
    xdescent,
    ydescent,
    width,
    height,
    fontsize,
):
    """
    Draw shapely geometry handles in legend boxes.
    """
    if _cartopy_shapely_to_path is None:
        path = mpath.Path.unit_rectangle()
    else:
        try:
            path = _cartopy_shapely_to_path(orig_handle)
        except Exception:
            path = mpath.Path.unit_rectangle()
    path = _fit_path_to_handlebox(
        path,
        xdescent=xdescent,
        ydescent=ydescent,
        width=width,
        height=height,
        preserve_aspect=False,
    )
    return mpatches.PathPatch(path, joinstyle=_DEFAULT_GEO_JOINSTYLE)


def _geometry_entry_patch(
    legend,
    orig_handle,
    xdescent,
    ydescent,
    width,
    height,
    fontsize,
):
    """
    Draw a geometry entry path inside the legend-handle box.
    """
    path = _fit_path_to_handlebox(
        orig_handle.get_path(),
        xdescent=xdescent,
        ydescent=ydescent,
        width=width,
        height=height,
        preserve_aspect=True,
    )
    return mpatches.PathPatch(path, joinstyle=_DEFAULT_GEO_JOINSTYLE)


class _FeatureArtistLegendHandler(mhandler.HandlerPatch):
    """
    Legend handler for cartopy FeatureArtist instances.
    """

    def __init__(self):
        super().__init__(patch_func=_feature_legend_patch)

    def update_prop(self, legend_handle, orig_handle, legend):
        _copy_patch_style(legend_handle, orig_handle)
        legend._set_artist_props(legend_handle)
        legend_handle.set_clip_box(None)
        legend_handle.set_clip_path(None)


class _ShapelyGeometryLegendHandler(mhandler.HandlerPatch):
    """
    Legend handler for raw shapely geometries.
    """

    def __init__(self):
        super().__init__(patch_func=_shapely_geometry_patch)

    def update_prop(self, legend_handle, orig_handle, legend):
        # No style information is stored on shapely geometry objects.
        legend_handle.set_joinstyle(_DEFAULT_GEO_JOINSTYLE)
        legend._set_artist_props(legend_handle)
        legend_handle.set_clip_box(None)
        legend_handle.set_clip_path(None)


class _GeometryEntryLegendHandler(mhandler.HandlerPatch):
    """
    Legend handler for `GeometryEntry` custom handles.
    """

    def __init__(self):
        super().__init__(patch_func=_geometry_entry_patch)

    def update_prop(self, legend_handle, orig_handle, legend):
        super().update_prop(legend_handle, orig_handle, legend)
        legend_handle.set_joinstyle(_patch_joinstyle(orig_handle))
        legend_handle.set_clip_box(None)
        legend_handle.set_clip_path(None)


class GeometryEntry(mpatches.PathPatch):
    """
    Convenience geometry legend entry.

    Parameters
    ----------
    geometry
        Geometry shorthand (e.g. ``'triangle'`` or ``'country:AU'``),
        shapely geometry, or `matplotlib.path.Path`.
    """

    def __init__(
        self,
        geometry: Any = "square",
        *,
        country_reso: str = "110m",
        country_territories: bool = False,
        country_proj: Any = None,
        label: Optional[str] = None,
        facecolor: Any = "none",
        edgecolor: Any = "0.25",
        linewidth: float = 1.0,
        joinstyle: str = _DEFAULT_GEO_JOINSTYLE,
        alpha: Optional[float] = None,
        fill: Optional[bool] = None,
        **kwargs: Any,
    ):
        path = _geometry_to_path(
            geometry,
            country_reso=country_reso,
            country_territories=country_territories,
            country_proj=country_proj,
        )
        if fill is None:
            fill = facecolor not in (None, "none")
        super().__init__(
            path=path,
            label=label,
            facecolor=facecolor,
            edgecolor=edgecolor,
            linewidth=linewidth,
            joinstyle=joinstyle,
            alpha=alpha,
            fill=fill,
            **kwargs,
        )
        self._ultraplot_geometry = geometry


def _geometry_default_label(geometry: Any, index: int) -> str:
    """
    Derive default labels for geo legend entries.
    """
    if isinstance(geometry, str):
        return geometry
    return f"Entry {index + 1}"


def _geo_legend_entries(
    entries: Iterable[Any] | dict[Any, Any],
    labels: Optional[Iterable[Any]] = None,
    *,
    country_reso: str = "110m",
    country_territories: bool = False,
    country_proj: Any = None,
    patch_kw: dict = None,
):
    """
    Build geometry semantic legend handles and labels.

    Notes
    -----
    `entries` may be:
    - mapping of ``label -> geometry``
    - sequence of ``(label, geometry)`` or ``(label, geometry, options)`` tuples
      where ``options`` is either a projection spec or a dict of per-entry
      `GeometryEntry` keyword overrides (e.g., `country_proj`, `country_reso`)
    - sequence of geometries with explicit `labels`
    """
    entry_options = None
    if isinstance(entries, dict):
        label_list = [str(label) for label in entries]
        geometry_list = list(entries.values())
        entry_options = [{} for _ in geometry_list]
    else:
        entries = list(entries)
        if labels is None and all(
            isinstance(entry, tuple) and len(entry) in (2, 3) for entry in entries
        ):
            label_list = []
            geometry_list = []
            entry_options = []
            for entry in entries:
                if len(entry) == 2:
                    label, geometry = entry
                    options = {}
                else:
                    label, geometry, options = entry
                    if options is None:
                        options = {}
                    elif isinstance(options, dict):
                        options = dict(options)
                    else:
                        # Convenience shorthand for per-entry projection only.
                        options = {"country_proj": options}
                label_list.append(str(label))
                geometry_list.append(geometry)
                entry_options.append(options)
        else:
            geometry_list = list(entries)
            entry_options = [{} for _ in geometry_list]
            if labels is None:
                label_list = [
                    _geometry_default_label(geometry, idx)
                    for idx, geometry in enumerate(geometry_list)
                ]
            else:
                label_list = [str(label) for label in labels]
    if len(label_list) != len(geometry_list):
        raise ValueError(
            "Labels and geometry entries must have the same length. "
            f"Got {len(label_list)} labels and {len(geometry_list)} entries."
        )
    if patch_kw is None:
        patch_kw = {}
    facecolor = patch_kw.get("facecolor", "none")
    edgecolor = patch_kw.get("edgecolor", "0.25")
    linewidth = patch_kw.get("linewidth", 1.0)
    alpha = patch_kw.get("alpha", None)
    fill = patch_kw.get("fill", None)

    handles = []
    for idx, (geometry, label, options) in enumerate(
        zip(geometry_list, label_list, entry_options)
    ):
        # Resolve per-entry values (scalar → all; list → cycled; dict → matched by label)
        fc = _style_lookup(facecolor, label, idx, default="none", prop="facecolor")
        ec = _style_lookup(edgecolor, label, idx, default="0.25", prop="edgecolor")
        lw = _style_lookup(linewidth, label, idx, default=1.0, prop=None)
        a = _style_lookup(alpha, label, idx, default=None, prop=None)
        fl = _style_lookup(fill, label, idx, default=None, prop=None)

        geo_kwargs = {
            "country_reso": country_reso,
            "country_territories": country_territories,
            "country_proj": country_proj,
            "facecolor": fc,
            "edgecolor": ec,
            "linewidth": lw,
            "alpha": a,
            "fill": fl,
        }
        # Apply any remaining patch properties (hatch, linestyle, capstyle, etc.)
        for k, v in patch_kw.items():
            if k not in geo_kwargs:
                geo_kwargs[k] = _style_lookup(v, label, idx, default=None, prop=k)
        geo_kwargs.update(options or {})
        handles.append(GeometryEntry(geometry, label=label, **geo_kwargs))

    return handles, label_list


# _is_color_like should only check the following args
_COLOR_KEYS = {
    "color",
    "facecolor",
    "edgecolor",
    "markerfacecolor",
    "markeredgecolor",
    "markerfacecoloralt",
}


def _is_color_like(value):
    """
    Determine whether a value can be interpreted as a single color.

    A tuple or list of 3 or 4 numbers in ``[0, 1]`` is treated as one RGB(A)
    color rather than a per-entry style sequence — matching matplotlib's
    color parser and giving tuple/list symmetric behavior. Other lists fall
    through to per-entry resolution by ``_style_lookup``.
    """
    if value is None:
        return False
    if isinstance(value, (tuple, list)):
        if len(value) in (3, 4) and all(
            isinstance(v, (int, float)) and 0.0 <= v <= 1.0 for v in value
        ):
            return True
        return False
    return _mpl_is_color_like(value)


# Line2D / LegendEntry alias mapping. ``ec`` / ``fc`` are deliberately
# omitted: they already resolve to ``markeredgecolor`` / ``markerfacecolor``
# via ultraplot's internal ``_pop_props(kwargs, "line")``.
_LINE_ALIAS_MAP = {
    "c": "color",
    "m": "marker",
    "ms": "markersize",
    "markersizes": "markersize",
    "ls": "linestyle",
    "lw": "linewidth",
    "mec": "markeredgecolor",
    "mew": "markeredgewidth",
    "mfc": "markerfacecolor",
    "mfcalt": "markerfacecoloralt",
    "aa": "antialiased",
    "fs": "fillstyle",
}

# Patch alias mapping
_PATCH_ALIAS_MAP = {
    "c": "color",
    "fc": "facecolor",
    "ec": "edgecolor",
    "ls": "linestyle",
    "lw": "linewidth",
    "aa": "antialiased",
}


def _style_lookup(style, key, index, default=None, *, prop=None):
    """
    Resolve a style value from scalar, mapping, or sequence inputs.

    Parameters
    ----------
    style : the style value (scalar, list, dict)
    key : dict key when `style` is a mapping (typically a label)
    index : list index when `style` is a sequence
    default : fallback value
    prop : optional attribute name; if it belongs to _COLOR_KEYS,
           the function treats color-like sequences as single colors.
    """
    if style is None:
        return default

    # Only perform color detection for known color properties
    check_color = prop is not None and prop in _COLOR_KEYS

    if check_color and _is_color_like(style):
        return style
    if isinstance(style, dict):
        return style.get(key, default)
    if isinstance(style, str):
        return style
    try:
        values = list(style)
    except TypeError:
        return style
    if not values:
        return default
    return values[index % len(values)]


def _format_label(value, fmt):
    """
    Format legend labels from values.
    """
    if fmt is None:
        return f"{value:g}" if isinstance(value, (float, np.floating)) else str(value)
    if callable(fmt):
        return str(fmt(value))
    return fmt.format(value)


def _default_cycle_colors():
    """
    Return default color cycle entries.
    """
    try:
        import matplotlib as mpl

        colors = mpl.rcParams["axes.prop_cycle"].by_key().get("color", None)
    except Exception:
        colors = None
    return colors or ["C0"]


_ENTRY_STYLE_FROM_COLLECTION = {
    "colors": "color",
    "edgecolors": "markeredgecolor",
    "facecolors": "markerfacecolor",
    "linestyles": "linestyle",
    "linewidths": "markeredgewidth",
}
_ENTRY_AREA_SIZE_KEYS = ("s", "size", "sizes")
_ENTRY_DIAMETER_SIZE_KEYS = ("markersize", "ms", "markersizes")
_ENTRY_MARKERSIZE_KEYS = (*_ENTRY_AREA_SIZE_KEYS, *_ENTRY_DIAMETER_SIZE_KEYS)


def _pop_aliases(kwargs: dict[str, Any], alias_map: dict[str, str]) -> dict[str, Any]:
    """Pop short aliases (``c``, ``ls``, …) from ``kwargs`` mapped to full names."""
    resolved = {}
    for alias in list(kwargs):
        if alias in alias_map:
            resolved[alias_map[alias]] = kwargs.pop(alias)
    return resolved


def _pop_plurals(kwargs: dict[str, Any], plural_map: dict[str, str]) -> dict[str, Any]:
    """Pop collection-style plurals (``colors``, ``linewidths``, …)."""
    explicit = {}
    for key in plural_map:
        if key in kwargs:
            explicit[key] = kwargs.pop(key)
    return explicit


def _area_to_markersize(value: Any) -> Any:
    """
    Convert area-style marker sizes to Line2D marker diameters.
    """
    if isinstance(value, Mapping):
        return {key: _area_to_markersize(val) for key, val in value.items()}
    if isinstance(value, str):
        return units(value, "pt")
    try:
        if np.isscalar(value):
            return float(np.sqrt(np.clip(value, 0, None)))
    except TypeError:
        return value
    try:
        values = list(value)
    except TypeError:
        return value
    return [_area_to_markersize(val) for val in values]


def _pop_marker_size(kwargs: dict[str, Any]) -> Any:
    """
    Pop marker-size aliases and return Line2D marker diameters.

    Semantic legend helpers accept scatter-style ``s`` / ``size`` / ``sizes``
    inputs as marker areas, but render handles with ``Line2D`` where
    ``markersize`` / ``ms`` are diameters.
    """
    area_opts = {key: kwargs.pop(key, None) for key in _ENTRY_AREA_SIZE_KEYS}
    diameter_opts = {key: kwargs.pop(key, None) for key in _ENTRY_DIAMETER_SIZE_KEYS}
    diameter = _not_none(**diameter_opts)
    if diameter is not None:
        return diameter
    area = _not_none(**area_opts)
    if area is None:
        return None
    return _area_to_markersize(area)


def _pop_line2d_setters(kwargs: dict[str, Any]) -> dict[str, Any]:
    """
    Pop remaining kwargs that correspond to ``Line2D`` setters.

    Catches properties that ``_pop_props(..., "line")`` does not know about
    (e.g. ``fillstyle``, ``solid_capstyle``) so they survive into the
    ``LegendEntry`` constructor instead of leaking through to ``Axes.legend``,
    where matplotlib rejects them.

    ``label``/``labels`` look like Line2D setters but are intentionally not
    consumed here — the semantic-legend validator (covered by
    ``test_semantic_legend_rejects_label{,s}_kwarg``) needs them to surface
    as ``TypeError`` from the public ``legend()`` call.
    """
    extracted = {}
    for key in list(kwargs):
        if key in ("labels", "label") or key.startswith("_"):
            continue
        if hasattr(mlines.Line2D, "set_" + key):
            extracted[key] = kwargs.pop(key)
    return extracted


def _pop_entry_props(kwargs: dict[str, Any]) -> dict[str, Any]:
    """
    Extract ``LegendEntry`` style properties from ``kwargs``.

    Resolution order (highest → lowest priority):

    1. Full-name properties recognised by ``_pop_props(kwargs, "line")``.
    2. Collection-style plurals (``colors`` → ``color``, …).
    3. Marker-size aliases. ``s`` / ``size`` / ``sizes`` are scatter-style
       areas converted to diameters; ``markersize`` / ``ms`` are diameters.
    4. Short aliases (``c`` → ``color``, ``ls`` → ``linestyle``, …).
    5. Any other valid ``Line2D`` setter still in ``kwargs``.

    Advanced ``MarkerStyle`` properties (``marker_capstyle``/``_joinstyle``/
    ``_transform``) are pulled out first so ``_pop_props`` does not consume
    them, and merged back at the end with full priority.
    """
    advanced_marker = {}
    for key in ("marker_capstyle", "marker_joinstyle", "marker_transform"):
        if key in kwargs:
            advanced_marker[key] = kwargs.pop(key)

    marker_size = _pop_marker_size(kwargs)
    resolved_aliases = _pop_aliases(kwargs, _LINE_ALIAS_MAP)
    explicit_collection = _pop_plurals(kwargs, _ENTRY_STYLE_FROM_COLLECTION)

    props = _pop_props(kwargs, "line", skip=_ENTRY_MARKERSIZE_KEYS)
    collection_props = _pop_props(
        kwargs,
        "collection",
        skip=_ENTRY_MARKERSIZE_KEYS,
    )
    collection_props.update(explicit_collection)

    for source, target in _ENTRY_STYLE_FROM_COLLECTION.items():
        value = collection_props.get(source, None)
        if value is not None and target not in props:
            props[target] = value

    if marker_size is not None and "markersize" not in props:
        props["markersize"] = marker_size

    for full_key, value in resolved_aliases.items():
        props.setdefault(full_key, value)

    for full_key, value in _pop_line2d_setters(kwargs).items():
        props.setdefault(full_key, value)

    props.update(advanced_marker)
    return props


_NUM_STYLE_FROM_COLLECTION = {
    "colors": "facecolor",
    "facecolors": "facecolor",
    "edgecolors": "edgecolor",
    "linestyles": "linestyle",
    "linewidths": "linewidth",
}


def _pop_num_props(kwargs: dict[str, Any]) -> dict[str, Any]:
    """
    Extract patch-style properties (and collection-plural / short aliases) for
    numeric semantic legend entries (``numlegend`` / ``geolegend``).
    """
    resolved_aliases = _pop_aliases(kwargs, _PATCH_ALIAS_MAP)
    explicit_collection = _pop_plurals(kwargs, _NUM_STYLE_FROM_COLLECTION)

    props = _pop_props(kwargs, "patch")
    collection_props = _pop_props(kwargs, "collection")
    collection_props.update(explicit_collection)

    for source, target in _NUM_STYLE_FROM_COLLECTION.items():
        value = collection_props.get(source, None)
        if value is not None and target not in props:
            props[target] = value

    for full_key, value in resolved_aliases.items():
        props.setdefault(full_key, value)

    return props


def _resolve_style_values(
    styles: dict[str, Any],
    label: Any,
    index: int,
) -> dict[str, Any]:
    """
    Resolve scalar, mapping, or sequence style values for one legend entry.
    """
    output = {}
    for key, value in styles.items():
        resolved = _style_lookup(value, label, index, default=None, prop=key)
        if resolved is not None:
            output[key] = resolved
    return output


def _cat_legend_entries(
    categories,
    *,
    color=None,
    marker="o",
    line=False,
    linestyle="-",
    linewidth=2.0,
    markersize=6.0,
    alpha=None,
    markeredgecolor=None,
    markeredgewidth=None,
    markerfacecolor=None,
    **entry_kwargs,
):
    """
    Build categorical semantic legend handles and labels.
    """
    labels = list(dict.fromkeys(categories))
    palette = _default_cycle_colors()
    base_styles = {
        "line": line,
        "linestyle": linestyle,
        "linewidth": linewidth,
        "markersize": markersize,
        "alpha": alpha,
        "markeredgecolor": markeredgecolor,
        "markeredgewidth": markeredgewidth,
        "markerfacecolor": markerfacecolor,
    }
    base_styles.update(entry_kwargs)
    handles = []
    for idx, label in enumerate(labels):
        styles = _resolve_style_values(base_styles, label, idx)
        line_value = bool(styles.pop("line", False))
        linestyle_value = styles.pop("linestyle", "-")
        marker_value = styles.pop("marker", None)

        # If line=False but user provides a non-default linestyle, automatically enable line=True
        if not line_value and linestyle_value not in (None, "-", "none", "None"):
            line_value = True

        color_val = _style_lookup(
            color, label, idx, default=palette[idx % len(palette)], prop="color"
        )
        marker_val = _style_lookup(marker, label, idx, default="o", prop="marker")
        if line_value and marker_val in (None, ""):
            marker_val = None
        handles.append(
            LegendEntry(
                label=str(label),
                color=color_val,
                line=line_value,
                marker=marker_val,
                linestyle=linestyle_value,
                **styles,
            )
        )
    return handles, [str(label) for label in labels]


def _entry_legend_entries(
    entries: Iterable[Any] | Mapping[Any, Any],
    *,
    line: bool,
    marker,
    color,
    linestyle,
    linewidth,
    markersize,
    alpha,
    markeredgecolor,
    markeredgewidth,
    markerfacecolor,
    styles: dict[str, Any],
):
    """
    Build generic semantic legend handles/labels from mixed entry specifications.
    """
    defaults = {
        "line": line,
        "marker": marker,
        "color": color,
        "linestyle": linestyle,
        "linewidth": linewidth,
        "markersize": markersize,
        "alpha": alpha,
        "markeredgecolor": markeredgecolor,
        "markeredgewidth": markeredgewidth,
        "markerfacecolor": markerfacecolor,
    }
    defaults.update(styles)
    handles = []
    labels = []

    if isinstance(entries, Mapping):
        source = list(entries.items())
    else:
        source = list(entries)

    for idx, item in enumerate(source):
        entry_label = None
        entry_spec = None
        if isinstance(entries, Mapping):
            entry_label, entry_spec = item
        elif hasattr(item, "get_label"):
            entry_label = item.get_label()
            entry_spec = item
        elif isinstance(item, Mapping):
            entry_spec = dict(item)
            entry_label = entry_spec.pop("label", entry_spec.pop("name", None))
            if entry_label is None:
                raise ValueError(
                    "entrylegend dict entries must include 'label' or 'name'."
                )
        elif isinstance(item, (tuple, list)) and len(item) == 2:
            first, second = item
            if hasattr(first, "get_label") and not hasattr(second, "get_label"):
                entry_label, entry_spec = second, first
            elif hasattr(second, "get_label") and not hasattr(first, "get_label"):
                entry_label, entry_spec = first, second
            else:
                entry_label, entry_spec = first, second
        else:
            entry_label = item
            entry_spec = {}

        if hasattr(entry_spec, "get_label"):
            handles.append(entry_spec)
            labels.append(str(entry_label))
            continue

        if isinstance(entry_spec, Mapping):
            entry_style = dict(entry_spec)
        elif entry_spec is None:
            entry_style = {}
        else:
            entry_style = {"color": entry_spec}
        entry_style.update(_pop_entry_props(entry_style))
        entry_label = entry_style.pop("label", entry_label)
        entry_label = entry_style.pop("name", entry_label)

        values = _resolve_style_values(defaults, entry_label, idx)
        values.update(entry_style)
        line_value = bool(values.pop("line", False))
        marker_value = values.pop("marker", None)
        if line_value and marker_value in ("", None):
            marker_value = None
        handles.append(
            LegendEntry(
                label=str(entry_label),
                line=line_value,
                marker=marker_value,
                **values,
            )
        )
        labels.append(str(entry_label))
    return handles, labels


def _size_legend_entries(
    levels: Iterable[float],
    *,
    label_values=None,
    labels=None,
    color="0.35",
    marker="o",
    area=True,
    scale=1.0,
    minsize=3.0,
    fmt=None,
    alpha=None,
    markeredgecolor=None,
    markeredgewidth=None,
    markerfacecolor=None,
    **entry_kwargs,
):
    """
    Build size semantic legend handles and labels.
    """
    values = np.asarray(list(levels), dtype=float)
    if values.size == 0:
        return [], []
    label_values = (
        values if label_values is None else np.asarray(label_values, dtype=float)
    )
    if label_values.size != values.size:
        raise ValueError("sizelegend label values must have the same length as levels.")
    if area:
        ms = np.sqrt(np.clip(values, 0, None))
    else:
        ms = np.abs(values)
    ms = np.maximum(ms * scale, minsize)
    if labels is None:
        label_list = [_format_label(value, fmt) for value in label_values]
    elif isinstance(labels, Mapping):
        label_list = []
        for value in label_values:
            key = float(value)
            if key not in labels:
                raise ValueError(
                    "sizelegend labels mapping must include a label for every level."
                )
            label_list.append(str(labels[key]))
    else:
        label_list = [str(label) for label in labels]
        if len(label_list) != len(values):
            raise ValueError("sizelegend labels must have the same length as levels.")
    base_styles = {
        "line": False,
        "alpha": alpha,
        "markeredgecolor": markeredgecolor,
        "markeredgewidth": markeredgewidth,
        "markerfacecolor": markerfacecolor,
    }
    base_styles.update(entry_kwargs)
    handles = []
    for idx, (label_value, label, size) in enumerate(zip(label_values, label_list, ms)):
        styles = _resolve_style_values(base_styles, float(label_value), idx)
        color_value = _style_lookup(
            color, float(label_value), idx, default="0.35", prop="color"
        )
        marker_value = _style_lookup(
            marker, float(label_value), idx, default="o", prop="marker"
        )
        line_value = bool(styles.pop("line", False))
        if line_value and marker_value in ("", None):
            marker_value = None
        marker_value = _not_none(styles.pop("marker", None), marker_value)
        markersize_value = float(styles.pop("markersize", size))
        handles.append(
            LegendEntry(
                label=label,
                color=color_value,
                line=line_value,
                marker=marker_value,
                markersize=markersize_value,
                **styles,
            )
        )
    return handles, label_list


def _scale_size_legend_values(
    values,
    *,
    source=None,
    vmin=None,
    vmax=None,
    smin=None,
    smax=None,
    area_size=True,
    absolute_size=None,
):
    """
    Transform semantic size values with the same rules used by scatter().
    """
    values = np.asarray(values, dtype=float)
    source = values if source is None else inputs._to_numpy_array(source)
    if absolute_size is None:
        absolute_size = np.size(source) == 1
    if not absolute_size or smin is not None or smax is not None:
        smin = _not_none(smin, 1)
        smax = _not_none(smax, rc["lines.markersize"] ** (1, 2)[area_size])
        dmin, dmax = inputs._safe_range(source)
        dmin = _not_none(vmin, dmin)
        dmax = _not_none(vmax, dmax)
        if dmin is not None and dmax is not None and dmin != dmax:
            values = smin + (smax - smin) * (values - dmin) / (dmax - dmin)
    areas = values ** (2, 1)[area_size]
    return np.sqrt(np.clip(areas, 0, None))


def _infer_size_legend_scale(axes, values):
    """
    Infer scatter-style size scaling from the latest compatible scatter artist.
    """
    values = np.asarray(values, dtype=float)
    finite_values = values[np.isfinite(values)]
    candidates = []
    for artist in getattr(axes, "collections", ()):
        metadata = getattr(artist, "_ultraplot_size_scale", None)
        if metadata and metadata.get("values", None) is not None:
            candidates.append(metadata)
    if not candidates:
        return None

    def _covers(metadata):
        if finite_values.size == 0:
            return False
        try:
            dmin, dmax = inputs._safe_range(metadata["values"])
            return (
                dmin is not None
                and dmax is not None
                and np.nanmin(finite_values) >= dmin
                and np.nanmax(finite_values) <= dmax
            )
        except Exception:
            return False

    compatible = [metadata for metadata in candidates if _covers(metadata)]
    if not compatible:
        return None
    return dict(compatible[-1])


def _num_legend_entries(
    levels=None,
    *,
    vmin=None,
    vmax=None,
    n: int = 5,
    cmap="viridis",
    norm=None,
    fmt=None,
    edgecolor="none",
    linewidth=0.0,
    linestyle=None,
    alpha=None,
    facecolor=None,
    **entry_kwargs,
):
    """
    Build numeric-color semantic legend handles and labels.
    """
    if levels is None:
        if vmin is None or vmax is None:
            raise ValueError("Please provide levels or both vmin and vmax.")
        values = np.linspace(float(vmin), float(vmax), int(n))
    elif np.isscalar(levels) and isinstance(levels, (int, np.integer)):
        if vmin is None or vmax is None:
            raise ValueError("Please provide vmin and vmax when levels is an integer.")
        values = np.linspace(float(vmin), float(vmax), int(levels))
    else:
        values = np.asarray(list(levels), dtype=float)
    if values.size == 0:
        return [], []
    if norm is None:
        lo = float(np.nanmin(values) if vmin is None else vmin)
        hi = float(np.nanmax(values) if vmax is None else vmax)
        norm = mcolors.Normalize(vmin=lo, vmax=hi)
    try:
        import matplotlib as mpl

        cmap_obj = mpl.colormaps.get_cmap(cmap)
    except Exception:
        cmap_obj = mcm.get_cmap(cmap)
    labels = [_format_label(value, fmt) for value in values]
    base_styles = {
        "edgecolor": edgecolor,
        "linewidth": linewidth,
        "linestyle": linestyle,
        "alpha": alpha,
        "facecolor": facecolor,
    }
    base_styles.update(entry_kwargs)
    handles = []
    for idx, (value, label) in enumerate(zip(values, labels)):
        styles = _resolve_style_values(base_styles, float(value), idx)
        facecolor_value = styles.pop("facecolor", None)
        if facecolor_value is None:
            facecolor_value = cmap_obj(norm(float(value)))
        handles.append(
            mpatches.Patch(
                facecolor=facecolor_value,
                label=label,
                **styles,
            )
        )
    return handles, labels


ALIGN_OPTS = {
    None: {
        "center": "center",
        "left": "center left",
        "right": "center right",
        "top": "upper center",
        "bottom": "lower center",
    },
    "left": {
        "center": "center right",
        "left": "center right",
        "right": "center right",
        "top": "upper right",
        "bottom": "lower right",
    },
    "right": {
        "center": "center left",
        "left": "center left",
        "right": "center left",
        "top": "upper left",
        "bottom": "lower left",
    },
    "top": {
        "center": "lower center",
        "left": "lower left",
        "right": "lower right",
        "top": "lower center",
        "bottom": "lower center",
    },
    "bottom": {
        "center": "upper center",
        "left": "upper left",
        "right": "upper right",
        "top": "upper center",
        "bottom": "upper center",
    },
}

LegendKw = dict[str, Any]
LegendHandles = Any
LegendLabels = Any


@dataclass(frozen=True)
class _LegendInputs:
    handles: LegendHandles
    labels: LegendLabels
    loc: Any
    align: Any
    width: Any
    pad: Any
    space: Any
    frameon: bool
    ncol: Any
    order: str
    label: Any
    title: Any
    fontsize: float
    fontweight: Any
    fontcolor: Any
    titlefontsize: float
    titlefontweight: Any
    titlefontcolor: Any
    handle_kw: Any
    handler_map: Any
    span: Optional[Union[int, Tuple[int, int]]]
    row: Optional[int]
    col: Optional[int]
    rows: Optional[Union[int, Tuple[int, int]]]
    cols: Optional[Union[int, Tuple[int, int]]]
    kwargs: dict[str, Any]


class Legend(mlegend.Legend):
    # Soft wrapper of matplotlib legend's class.
    # Currently we only override the syncing of the location.
    # The user may change the location and the legend_dict should
    # be updated accordingly. This caused an issue where
    # a legend format was not behaving according to the docs
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

    @classmethod
    def get_default_handler_map(cls):
        """
        Extend matplotlib defaults with a wedge handler for pie legends.
        """
        handler_map = dict(super().get_default_handler_map())
        handler_map[mlines.Line2D] = _Line2DLegendHandler()
        handler_map.setdefault(
            GeometryEntry,
            _GeometryEntryLegendHandler(),
        )
        handler_map.setdefault(
            mpatches.Wedge,
            mhandler.HandlerPatch(patch_func=_wedge_legend_patch),
        )
        if _CartopyFeatureArtist is not None:
            handler_map.setdefault(_CartopyFeatureArtist, _FeatureArtistLegendHandler())
        if _ShapelyBaseGeometry is not None:
            handler_map.setdefault(
                _ShapelyBaseGeometry, _ShapelyGeometryLegendHandler()
            )
        return handler_map

    @override
    def set_loc(self, loc=None):
        # Sync location setting with the move
        old_loc = None
        if self.axes is not None:
            # Get old location which is a tuple of location and
            # legend type
            for k, v in self.axes._legend_dict.items():
                if v is self:
                    old_loc = k
                    break
        super().set_loc(loc)
        if old_loc is not None:
            value = self.axes._legend_dict.pop(old_loc, None)
            where, type = old_loc
            self.axes._legend_dict[(loc, type)] = value

    def remove(self):
        """
        Remove the legend and sync Ultraplot guide tracking state.

        Matplotlib's base ``Legend.remove`` leaves Ultraplot's internal
        ``_legend_dict`` and ``legend_`` pointers untouched. When callers
        remove a legend (e.g., ``sns.move_legend``), stale entries can keep
        showing old legends alongside newly added ones. Keep both systems in
        sync before delegating to Matplotlib's removal logic.
        """
        ax = self.axes
        for target_ax in (ax, getattr(ax, "_panel_parent", None)):
            if (
                target_ax is not None
                and getattr(target_ax, "_legend_dict", None) is not None
            ):
                for loc_align, value in tuple(target_ax._legend_dict.items()):
                    if value is self:
                        target_ax._legend_dict.pop(loc_align, None)
        was_axes_legend = ax is not None and getattr(ax, "legend_", None) is self
        if was_axes_legend:
            ax.legend_ = None
        remove_method = getattr(self, "_remove_method", None)
        if remove_method is None or (
            ax is not None
            and remove_method == getattr(ax, "_remove_legend", None)
            and not was_axes_legend
        ):
            try:
                self.set_visible(False)
            except Exception:
                pass
            try:
                if getattr(self, "_legend_box", None) is not None:
                    self._legend_box.set_visible(False)
            except Exception:
                pass
            try:
                for child in list(self.get_children()):
                    try:
                        child.set_visible(False)
                    except Exception:
                        pass
            except Exception:
                pass
            return None
        return super().remove()


def _as_axes_sequence(obj: Any) -> Optional[list[maxes.Axes]]:
    """
    Return a list of Axes when ``obj`` is an Axes or a non-empty list/tuple
    (such as a SubplotGrid) of Axes; otherwise return ``None``.
    """
    if isinstance(obj, maxes.Axes):
        return [obj]
    if (
        isinstance(obj, (list, tuple))
        and len(obj) > 0
        and all(isinstance(item, maxes.Axes) for item in obj)
    ):
        return list(obj)
    return None


def _extract_seaborn_legend_entries(ax, leg, handler_map=None):
    """
    Extract logical ``(handles, labels)`` from an existing seaborn legend plus
    any newly added labeled artists on ``ax`` since that legend was built.
    """
    if hasattr(leg, "legend_handles"):
        raw_handles = list(leg.legend_handles)
    else:
        raw_handles = list(getattr(leg, "legendHandles", ()))
    raw_labels = [t.get_text() for t in leg.get_texts()]

    prev_ax_ids = getattr(leg, "_ultraplot_seaborn_ax_handles", None)
    if prev_ax_ids is not None and hasattr(ax, "_get_legend_handles"):
        current_ax_handles = ax._get_legend_handles(handler_map)
        new_ax_handles = [h for h in current_ax_handles if id(h) not in prev_ax_ids]
        if new_ax_handles:
            extra_handles, extra_labels = ax._parse_legend_group(
                new_ax_handles, None, handler_map=handler_map
            )
            raw_handles.extend(extra_handles)
            raw_labels.extend(extra_labels)
    return raw_handles, raw_labels


def _collect_axes_legend_entries(target_ax, source_axes, handler_map=None):
    """
    Collect ``(handles, labels)`` from one or more source Axes, preserving
    seaborn legends (including proxy-only legends from distribution plots).
    """
    handles, labels = [], []
    for axi in source_axes:
        leg = getattr(axi, "legend_", None)
        if isinstance(leg, mlegend.Legend) and getattr(
            leg, "_ultraplot_seaborn", False
        ):
            hs, ls = _extract_seaborn_legend_entries(axi, leg, handler_map=handler_map)
        elif hasattr(axi, "_get_legend_handles"):
            raw = axi._get_legend_handles(handler_map)
            hs, ls = target_ax._parse_legend_group(raw, None, handler_map=handler_map)
        else:
            hs, ls = axi.get_legend_handles_labels()
        handles.extend(hs)
        labels.extend(ls)
    return handles, labels


def _normalize_em_kwargs(kwargs: dict[str, Any], *, fontsize: float) -> dict[str, Any]:
    """
    Convert legend-related em unit kwargs to absolute values in points.
    """
    for setting in rcsetup.EM_KEYS:
        pair = setting.split("legend.", 1)
        if len(pair) == 1:
            continue
        _, key = pair
        value = kwargs.pop(key, None)
        if isinstance(value, str):
            value = units(value, "em", fontsize=fontsize)
        if value is not None:
            kwargs[key] = value
    return kwargs


_semantic_style_arg_docstring = """\
A style value resolved per legend entry. Accepts a **scalar** (applied
    to every entry), a **list / tuple / ndarray** (one value per entry,
    cycled to match the number of entries), or a **dict** (mapping from
    label — or from numeric value for ``sizelegend`` / ``numlegend`` — to
    style; missing keys fall back to the default). A 3- or 4-element
    sequence of floats in ``[0, 1]`` is treated as a single RGB(A) color
    rather than as per-entry values, so ``color=[0.5, 0.5, 0.5]`` and
    ``color=(0.5, 0.5, 0.5)`` behave the same."""

_semantic_style_kwargs_docstring = """\
Common style keywords accepted via ``handle_kw`` or ``**kwargs``:

``color`` / ``c``
    Marker (and line, when ``line=True``) color. ``c`` is the short alias.
``marker`` / ``m``
    Marker spec. Set to ``None`` or ``""`` to suppress the marker.
``markersize`` / ``ms``, ``markeredgewidth`` / ``mew``
    Marker dimensions. ``markersize`` / ``ms`` denote marker diameter in points.
``s`` / ``size`` / ``sizes``
    Scatter-style marker areas, converted to marker diameters for the legend
    handle. Use ``markersize`` / ``ms`` when specifying diameters directly.
``markerfacecolor`` / ``mfc``, ``markeredgecolor`` / ``mec``, ``markerfacecoloralt`` / ``mfcalt``
    Marker fills and edges.
``linestyle`` / ``ls``, ``linewidth`` / ``lw``
    Connector line styling. Setting a non-default ``linestyle`` implicitly
    enables ``line=True``.
``alpha``, ``antialiased`` / ``aa``, ``fillstyle`` / ``fs``
    Generic appearance.
``marker_capstyle``, ``marker_joinstyle``, ``marker_transform``
    Advanced ``MarkerStyle`` properties; wrapped into the rendered marker.

Plural forms (``colors``, ``markers``, ``edgecolors``, ``facecolors``,
``linestyles``, ``linewidths``) are accepted as synonyms for the singular
per-entry form for backward compatibility. ``sizes`` is accepted as a
scatter-style area alias.
Each value accepts the scalar / sequence / mapping forms described in
``%(legend.semantic_style_arg)s``."""

_semantic_num_style_kwargs_docstring = """\
Patch-style keywords accepted via ``handle_kw`` or ``**kwargs``:

``facecolor`` / ``fc``, ``edgecolor`` / ``ec``, ``color`` / ``c``
    Patch fills and edges.
``linewidth`` / ``lw``, ``linestyle`` / ``ls``
    Patch outline styling.
``alpha``, ``antialiased`` / ``aa``, ``hatch``, ``fill``,
``joinstyle``, ``capstyle``
    Generic patch appearance.

Plural collection forms (``colors``, ``facecolors``, ``edgecolors``,
``linestyles``, ``linewidths``) map to the singular per-entry form.
Each value accepts the scalar / sequence / mapping forms described in
``%(legend.semantic_style_arg)s``."""

_semantic_handle_kw_docstring = """\
handle_kw : dict, optional
    Style overrides applied to each generated handle. Same vocabulary as
    ``**kwargs``; useful when style kwargs would otherwise collide with
    matplotlib's :class:`~matplotlib.legend.Legend` keywords (``loc``,
    ``title``, …).
add : bool, default: True
    When ``True`` (default), draw the legend on the axes and return the
    legend artist. When ``False``, return ``(handles, labels)`` without
    drawing — useful for composing into a parent legend.
**kwargs
    Style keywords applied per entry (see above), plus any
    :class:`~matplotlib.legend.Legend` keyword."""

docstring._snippet_manager["legend.semantic_style_arg"] = _semantic_style_arg_docstring
docstring._snippet_manager["legend.semantic_style_kwargs"] = (
    _semantic_style_kwargs_docstring
)
docstring._snippet_manager["legend.semantic_num_style_kwargs"] = (
    _semantic_num_style_kwargs_docstring
)
docstring._snippet_manager["legend.semantic_handle_kw"] = _semantic_handle_kw_docstring


class UltraLegend:
    """
    Centralized legend builder for axes.
    """

    def __init__(self, axes):
        self.axes = axes

    @staticmethod
    def _validate_semantic_kwargs(method: str, kwargs: dict[str, Any]) -> None:
        """
        Prevent ambiguous legend kwargs for semantic legend helpers.
        """
        if "label" in kwargs:
            raise TypeError(
                f"{method}() does not accept the legend kwarg 'label'. "
                "Use title=... for the legend title."
            )
        if "labels" in kwargs:
            raise TypeError(
                f"{method}() does not accept the legend kwarg 'labels'. "
                "Semantic legend labels are derived from the helper inputs."
            )

    def entrylegend(
        self,
        entries: Iterable[Any] | Mapping[Any, Any],
        *,
        line: Optional[bool] = None,
        marker=None,
        color=None,
        handle_kw: Optional[dict[str, Any]] = None,
        add: bool = True,
        **kwargs: Any,
    ):
        """
        Build generic semantic legend entries and optionally draw a legend.
        Public docs live on :meth:`Axes.entrylegend`.
        """
        styles = {}
        if handle_kw:
            styles.update(_pop_entry_props(handle_kw))
        styles.update(_pop_entry_props(kwargs))

        line = _not_none(line, styles.pop("line", None), rc["legend.cat.line"])
        marker = _not_none(marker, styles.pop("marker", None), rc["legend.cat.marker"])
        color = _not_none(color, styles.pop("color", None))
        linestyle = _not_none(styles.pop("linestyle", None), rc["legend.cat.linestyle"])
        linewidth = _not_none(styles.pop("linewidth", None), rc["legend.cat.linewidth"])
        markersize = _not_none(
            styles.pop("markersize", None), rc["legend.cat.markersize"]
        )
        alpha = _not_none(styles.pop("alpha", None), rc["legend.cat.alpha"])
        markeredgecolor = _not_none(
            styles.pop("markeredgecolor", None), rc["legend.cat.markeredgecolor"]
        )
        markeredgewidth = _not_none(
            styles.pop("markeredgewidth", None), rc["legend.cat.markeredgewidth"]
        )
        markerfacecolor = _not_none(styles.pop("markerfacecolor", None), None)

        handles, labels = _entry_legend_entries(
            entries,
            line=line,
            marker=marker,
            color=color,
            linestyle=linestyle,
            linewidth=linewidth,
            markersize=markersize,
            alpha=alpha,
            markeredgecolor=markeredgecolor,
            markeredgewidth=markeredgewidth,
            markerfacecolor=markerfacecolor,
            styles=styles,
        )
        if not add:
            return handles, labels
        self._validate_semantic_kwargs("entrylegend", kwargs)
        return self.axes.legend(handles, labels, **kwargs)

    def catlegend(
        self,
        categories: Iterable[Any],
        *,
        color=None,
        marker=None,
        line: Optional[bool] = None,
        handle_kw: Optional[dict[str, Any]] = None,
        add: bool = True,
        **kwargs: Any,
    ):
        """
        Build categorical legend entries and optionally draw a legend.
        Public docs live on :meth:`Axes.catlegend`.
        """
        styles = {}
        if handle_kw:
            styles.update(_pop_entry_props(handle_kw))
        styles.update(_pop_entry_props(kwargs))

        line = _not_none(line, styles.pop("line", None), rc["legend.cat.line"])
        color = _not_none(color, styles.pop("color", None))
        marker = _not_none(marker, styles.pop("marker", None), rc["legend.cat.marker"])
        linestyle = _not_none(styles.pop("linestyle", None), rc["legend.cat.linestyle"])
        linewidth = _not_none(styles.pop("linewidth", None), rc["legend.cat.linewidth"])
        markersize = _not_none(
            styles.pop("markersize", None), rc["legend.cat.markersize"]
        )
        alpha = _not_none(styles.pop("alpha", None), rc["legend.cat.alpha"])
        markeredgecolor = _not_none(
            styles.pop("markeredgecolor", None), rc["legend.cat.markeredgecolor"]
        )
        markeredgewidth = _not_none(
            styles.pop("markeredgewidth", None), rc["legend.cat.markeredgewidth"]
        )
        markerfacecolor = _not_none(styles.pop("markerfacecolor", None), None)

        # Remaining styles are passed as additional entry properties
        # (e.g., 'markerfacecoloralt') to _cat_legend_entries
        handles, labels = _cat_legend_entries(
            categories,
            color=color,
            marker=marker,
            line=line,
            linestyle=linestyle,
            linewidth=linewidth,
            markersize=markersize,
            alpha=alpha,
            markeredgecolor=markeredgecolor,
            markeredgewidth=markeredgewidth,
            markerfacecolor=markerfacecolor,
            **styles,
        )
        if not add:
            return handles, labels
        self._validate_semantic_kwargs("catlegend", kwargs)
        return self.axes.legend(handles, labels, **kwargs)

    def sizelegend(
        self,
        levels: Iterable[float],
        *,
        labels=None,
        color=None,
        marker=None,
        area: Optional[bool] = None,
        values=None,
        vmin: Optional[float] = None,
        vmax: Optional[float] = None,
        smin: Optional[float] = None,
        smax: Optional[float] = None,
        area_size: Optional[bool] = None,
        absolute_size: Optional[bool] = None,
        scale: Optional[float] = None,
        minsize: Optional[float] = None,
        fmt=None,
        handle_kw: Optional[dict[str, Any]] = None,
        add: bool = True,
        **kwargs: Any,
    ):
        """
        Build size legend entries and optionally draw a legend.
        Public docs live on :meth:`Axes.sizelegend`.
        """
        area_input = area
        levels = np.asarray(list(levels), dtype=float)
        explicit_scaled = any(
            value is not None
            for value in (values, vmin, vmax, smin, smax, area_size, absolute_size)
        )
        auto_scale = None
        if not explicit_scaled and area_input is None:
            auto_scale = _infer_size_legend_scale(self.axes, levels)
        if auto_scale is not None:
            values = auto_scale.get("values", values)
            smin = auto_scale.get("smin", smin)
            smax = auto_scale.get("smax", smax)
            area_size = auto_scale.get("area_size", area_size)
            absolute_size = auto_scale.get("absolute_size", absolute_size)
        scaled = explicit_scaled or auto_scale is not None
        area = _not_none(area, rc["legend.size.area"])
        area_size = _not_none(area_size, area_input if scaled else None, True)
        styles = {}
        if handle_kw:
            styles.update(_pop_entry_props(handle_kw))
        styles.update(_pop_entry_props(kwargs))
        color = _not_none(color, styles.pop("color", None), rc["legend.size.color"])
        marker = _not_none(marker, styles.pop("marker", None), rc["legend.size.marker"])
        scale = _not_none(scale, rc["legend.size.scale"])
        minsize = _not_none(minsize, 0.0 if scaled else rc["legend.size.minsize"])
        fmt = _not_none(fmt, rc["legend.size.format"])
        alpha = _not_none(styles.pop("alpha", None), rc["legend.size.alpha"])
        markeredgecolor = _not_none(
            styles.pop("markeredgecolor", None), rc["legend.size.markeredgecolor"]
        )
        markeredgewidth = _not_none(
            styles.pop("markeredgewidth", None), rc["legend.size.markeredgewidth"]
        )
        markerfacecolor = _not_none(styles.pop("markerfacecolor", None), None)
        if scaled:
            visual_sizes = _scale_size_legend_values(
                levels,
                source=values,
                vmin=vmin,
                vmax=vmax,
                smin=smin,
                smax=smax,
                area_size=area_size,
                absolute_size=absolute_size,
            )
            area = False
        else:
            visual_sizes = levels
        handles, labels = _size_legend_entries(
            visual_sizes,
            label_values=levels if scaled else None,
            labels=labels,
            color=color,
            marker=marker,
            area=area,
            scale=scale,
            minsize=minsize,
            fmt=fmt,
            alpha=alpha,
            markeredgecolor=markeredgecolor,
            markeredgewidth=markeredgewidth,
            markerfacecolor=markerfacecolor,
            **styles,
        )
        if not add:
            return handles, labels
        self._validate_semantic_kwargs("sizelegend", kwargs)
        return self.axes.legend(handles, labels, **kwargs)

    def numlegend(
        self,
        levels=None,
        *,
        vmin=None,
        vmax=None,
        n: Optional[int] = None,
        cmap=None,
        norm=None,
        fmt=None,
        facecolor=None,
        edgecolor=None,
        linewidth: Optional[float] = None,
        linestyle=None,
        alpha=None,
        handle_kw: Optional[dict[str, Any]] = None,
        add: bool = True,
        **kwargs: Any,
    ):
        """
        Build numeric-color legend entries and optionally draw a legend.
        Public docs live on :meth:`Axes.numlegend`.
        """
        styles = {}
        if handle_kw:
            styles.update(_pop_num_props(handle_kw))
        styles.update(_pop_num_props(kwargs))

        color = styles.pop("color", None)
        n = _not_none(n, rc["legend.num.n"])
        cmap = _not_none(cmap, rc["legend.num.cmap"])
        facecolor = _not_none(facecolor, styles.pop("facecolor", None), color)
        edgecolor = _not_none(
            edgecolor, styles.pop("edgecolor", None), rc["legend.num.edgecolor"]
        )
        linewidth = _not_none(
            linewidth, styles.pop("linewidth", None), rc["legend.num.linewidth"]
        )
        linestyle = _not_none(linestyle, styles.pop("linestyle", None))
        alpha = _not_none(alpha, styles.pop("alpha", None), rc["legend.num.alpha"])
        fmt = _not_none(fmt, rc["legend.num.format"])

        # Remaining styles (e.g. hatch, joinstyle, capstyle, fill) pass through.
        handles, labels = _num_legend_entries(
            levels=levels,
            vmin=vmin,
            vmax=vmax,
            n=n,
            cmap=cmap,
            norm=norm,
            fmt=fmt,
            facecolor=facecolor,
            edgecolor=edgecolor,
            linewidth=linewidth,
            linestyle=linestyle,
            alpha=alpha,
            **styles,
        )

        if not add:
            return handles, labels
        self._validate_semantic_kwargs("numlegend", kwargs)
        return self.axes.legend(handles, labels, **kwargs)

    def geolegend(
        self,
        entries: Iterable[Any] | dict[Any, Any],
        labels: Optional[Iterable[Any]] = None,
        *,
        country_reso: Optional[str] = None,
        country_territories: Optional[bool] = None,
        country_proj: Any = None,
        handlesize: Optional[float] = None,
        facecolor: Any = None,
        edgecolor: Any = None,
        linewidth: Optional[float] = None,
        alpha: Optional[float] = None,
        fill: Optional[bool] = None,
        handle_kw: Optional[dict[str, Any]] = None,
        add: bool = True,
        **kwargs: Any,
    ):
        """
        Build geometry legend entries and optionally draw a legend.
        Public docs live on :meth:`Axes.geolegend`.
        """
        styles = {}
        if handle_kw:
            styles.update(_pop_num_props(handle_kw))
        styles.update(_pop_num_props(kwargs))

        facecolor = _not_none(
            facecolor, styles.pop("facecolor", None), rc["legend.geo.facecolor"]
        )
        edgecolor = _not_none(
            edgecolor, styles.pop("edgecolor", None), rc["legend.geo.edgecolor"]
        )
        linewidth = _not_none(
            linewidth, styles.pop("linewidth", None), rc["legend.geo.linewidth"]
        )
        alpha = _not_none(alpha, styles.pop("alpha", None), rc["legend.geo.alpha"])
        fill = _not_none(fill, styles.pop("fill", None), rc["legend.geo.fill"])

        # Carry remaining styles (hatch, linestyle, joinstyle, …) through
        # to per-entry resolution in ``_geo_legend_entries``.
        patch_kw = {
            "facecolor": facecolor,
            "edgecolor": edgecolor,
            "linewidth": linewidth,
            "alpha": alpha,
            "fill": fill,
        }
        patch_kw.update(styles)

        country_reso = _not_none(country_reso, rc["legend.geo.country_reso"])
        country_territories = _not_none(
            country_territories, rc["legend.geo.country_territories"]
        )
        country_proj = _not_none(country_proj, rc["legend.geo.country_proj"])
        handlesize = _not_none(handlesize, rc["legend.geo.handlesize"])

        handles, labels = _geo_legend_entries(
            entries,
            labels=labels,
            country_reso=country_reso,
            country_territories=country_territories,
            country_proj=country_proj,
            patch_kw=patch_kw,
        )
        if not add:
            return handles, labels
        self._validate_semantic_kwargs("geolegend", kwargs)
        if handlesize is not None:
            handlesize = float(handlesize)
            if handlesize <= 0:
                raise ValueError("geolegend handlesize must be positive.")
            if "handlelength" not in kwargs:
                kwargs["handlelength"] = rc["legend.handlelength"] * handlesize
            if "handleheight" not in kwargs:
                kwargs["handleheight"] = rc["legend.handleheight"] * handlesize
        return self.axes.legend(handles, labels, **kwargs)

    @staticmethod
    def _align_map() -> dict[Optional[str], dict[str, str]]:
        """
        Mapping between panel side + align and matplotlib legend loc strings.
        """
        return ALIGN_OPTS

    @_alias_kwargs("legend")
    def _resolve_inputs(
        self,
        handles=None,
        labels=None,
        *,
        loc=None,
        align=None,
        width=None,
        pad=None,
        space=None,
        frameon=None,
        ncols=None,
        alphabetize=False,
        center=None,
        order=None,
        label=None,
        title=None,
        fontsize=None,
        fontweight=None,
        fontcolor=None,
        titlefontsize=None,
        titlefontweight=None,
        titlefontcolor=None,
        handle_kw=None,
        handler_map=None,
        span: Optional[Union[int, Tuple[int, int]]] = None,
        row: Optional[int] = None,
        col: Optional[int] = None,
        rows: Optional[Union[int, Tuple[int, int]]] = None,
        cols: Optional[Union[int, Tuple[int, int]]] = None,
        **kwargs: Any,
    ):
        """
        Normalize inputs, apply rc defaults, and convert units.
        """
        ncol = ncols
        order = _not_none(order, "C")
        frameon = _not_none(frameon, default=rc["legend.frameon"])
        fontsize = _not_none(fontsize, rc["legend.fontsize"])
        titlefontsize = _not_none(
            title_fontsize=kwargs.pop("title_fontsize", None),
            titlefontsize=titlefontsize,
            default=rc["legend.title_fontsize"],
        )
        fontsize = _fontsize_to_pt(fontsize)
        titlefontsize = _fontsize_to_pt(titlefontsize)
        if order not in ("F", "C"):
            raise ValueError(
                f"Invalid order {order!r}. Please choose from "
                "'C' (row-major, default) or 'F' (column-major)."
            )

        # Convert relevant keys to em-widths
        kwargs = _normalize_em_kwargs(kwargs, fontsize=fontsize)
        return _LegendInputs(
            handles=handles,
            labels=labels,
            loc=loc,
            align=align,
            width=width,
            pad=pad,
            space=space,
            frameon=frameon,
            ncol=ncol,
            order=order,
            label=label,
            title=title,
            fontsize=fontsize,
            fontweight=fontweight,
            fontcolor=fontcolor,
            titlefontsize=titlefontsize,
            titlefontweight=titlefontweight,
            titlefontcolor=titlefontcolor,
            handle_kw=handle_kw,
            handler_map=handler_map,
            span=span,
            row=row,
            col=col,
            rows=rows,
            cols=cols,
            kwargs=kwargs,
        )

    def _resolve_axes_layout(self, inputs: _LegendInputs):
        """
        Determine the legend axes and layout-related kwargs.
        """
        ax = self.axes
        if inputs.loc in ("fill", "left", "right", "top", "bottom"):
            lax = ax._add_guide_panel(
                inputs.loc,
                inputs.align,
                width=inputs.width,
                space=inputs.space,
                pad=inputs.pad,
                span=inputs.span,
                row=inputs.row,
                col=inputs.col,
                rows=inputs.rows,
                cols=inputs.cols,
            )
            kwargs = dict(inputs.kwargs)
            kwargs.setdefault("borderaxespad", 0)
            if not inputs.frameon:
                kwargs.setdefault("borderpad", 0)
            try:
                kwargs["loc"] = self._align_map()[lax._panel_side][inputs.align]
            except KeyError as exc:
                raise ValueError(
                    f"Invalid align={inputs.align!r} for legend loc={inputs.loc!r}."
                ) from exc
        else:
            lax = ax
            kwargs = dict(inputs.kwargs)
            pad = kwargs.pop("borderaxespad", inputs.pad)
            kwargs["loc"] = inputs.loc  # simply pass to legend
            kwargs["borderaxespad"] = units(pad, "em", fontsize=inputs.fontsize)
        return lax, kwargs

    def _resolve_style_kwargs(
        self,
        *,
        lax,
        fontcolor,
        fontweight,
        handle_kw,
        kwargs,
    ):
        """
        Parse frame settings and build per-element style kwargs.
        """
        kw_frame, kwargs = lax._parse_frame("legend", **kwargs)
        kw_text = {}
        if fontcolor is not None:
            kw_text["color"] = fontcolor
        if fontweight is not None:
            kw_text["weight"] = fontweight
        kw_handle = _pop_props(kwargs, "line")
        kw_handle.setdefault("solid_capstyle", "butt")
        kw_handle.update(handle_kw or {})
        return kw_frame, kw_text, kw_handle, kwargs

    def _build_legends(
        self,
        *,
        lax,
        inputs: _LegendInputs,
        center,
        alphabetize,
        kw_frame,
        kwargs,
    ):
        pairs, multi = lax._parse_legend_handles(
            inputs.handles,
            inputs.labels,
            ncol=inputs.ncol,
            order=inputs.order,
            center=center,
            alphabetize=alphabetize,
            handler_map=inputs.handler_map,
        )
        title = _not_none(label=inputs.label, title=inputs.title)
        kwargs.update(
            {
                "title": title,
                "frameon": inputs.frameon,
                "fontsize": inputs.fontsize,
                "handler_map": inputs.handler_map,
                "title_fontsize": inputs.titlefontsize,
            }
        )
        if multi:
            objs = lax._parse_legend_centered(pairs, kw_frame=kw_frame, **kwargs)
        else:
            kwargs.update({key: kw_frame.pop(key) for key in ("shadow", "fancybox")})
            objs = [
                lax._parse_legend_aligned(
                    pairs, ncol=inputs.ncol, order=inputs.order, **kwargs
                )
            ]
            objs[0].legendPatch.update(kw_frame)
        return objs

    def _apply_handle_styles(self, objs, *, kw_text, kw_handle):
        """
        Apply per-handle styling overrides to legend artists.
        """
        for obj in objs:
            obj.set_clip_on(False)
            box = getattr(obj, "_legend_handle_box", None)
            for child in guides._iter_children(box):
                if isinstance(child, mtext.Text):
                    kw = kw_text
                else:
                    kw = {
                        key: val
                        for key, val in kw_handle.items()
                        if hasattr(child, "set_" + key)
                    }
                    if hasattr(child, "set_sizes") and "markersize" in kw_handle:
                        kw["sizes"] = np.atleast_1d(kw_handle["markersize"])
                child.update(kw)

    def _finalize(
        self,
        objs,
        *,
        lax,
        loc,
        align,
        replace_legend=None,
        from_seaborn=False,
        seaborn_ax_handles=None,
    ):
        """
        Register legend for guide tracking, attach it to ``lax``, and return
        the public legend object.
        """
        ax = self.axes
        if isinstance(objs[0], mpatches.FancyBboxPatch):
            objs = objs[1:]
        obj = objs[0] if len(objs) == 1 else tuple(objs)
        ax._register_guide("legend", obj, (loc, align))
        if replace_legend is not None and replace_legend is not obj:
            rep_ax = getattr(replace_legend, "axes", None)
            still_attached = (
                (
                    rep_ax is not None
                    and getattr(rep_ax, "legend_", None) is replace_legend
                )
                or (
                    rep_ax is not None
                    and replace_legend in getattr(rep_ax, "_children", ())
                )
                or any(
                    value is replace_legend
                    for value in getattr(ax, "_legend_dict", {}).values()
                )
            )
            if still_attached:
                replace_legend.remove()
        for leg in objs:
            if hasattr(lax, "legend_") and lax.legend_ is None:
                lax.legend_ = leg
                if hasattr(lax, "_remove_legend"):
                    leg._remove_method = lax._remove_legend
            else:
                lax.add_artist(leg)
            if from_seaborn or replace_legend is not None:
                leg._ultraplot_seaborn = True
                if seaborn_ax_handles is not None:
                    leg._ultraplot_seaborn_ax_handles = seaborn_ax_handles
        return obj

    @_alias_kwargs("legend")
    def add(
        self,
        handles=None,
        labels=None,
        *,
        loc=None,
        align=None,
        width=None,
        pad=None,
        space=None,
        frameon=None,
        ncols=None,
        alphabetize=False,
        center=None,
        order=None,
        label=None,
        title=None,
        fontsize=None,
        fontweight=None,
        fontcolor=None,
        titlefontsize=None,
        titlefontweight=None,
        titlefontcolor=None,
        handle_kw=None,
        handler_map=None,
        span: Optional[Union[int, Tuple[int, int]]] = None,
        row: Optional[int] = None,
        col: Optional[int] = None,
        rows: Optional[Union[int, Tuple[int, int]]] = None,
        cols: Optional[Union[int, Tuple[int, int]]] = None,
        **kwargs,
    ):
        """
        The driver function for adding axes legends.
        """
        from_seaborn = context._called_from_seaborn()
        replace_legend = None
        seaborn_ax_handles = None

        # Unwrap positional Axes / SubplotGrid passed as handles (e.g. fig.legend(axs[0])).
        source_axes = _as_axes_sequence(handles)
        if source_axes is not None:
            collected_handles, collected_labels = _collect_axes_legend_entries(
                self.axes, source_axes, handler_map=handler_map
            )
            handles = collected_handles
            if labels is None:
                labels = collected_labels
            if (
                len(source_axes) == 1
                and title is None
                and label is None
                and getattr(
                    getattr(source_axes[0], "legend_", None),
                    "_ultraplot_seaborn",
                    False,
                )
            ):
                old_title = source_axes[0].legend_.get_title().get_text()
                if old_title:
                    title = old_title

        # When a user calls ax.legend() or ax.legend(loc="r") without explicit
        # handles on an axes holding an auto-generated seaborn legend, reuse its
        # logical entries (plus any newly added labeled artists) and replace the
        # inner seaborn legend so no duplicate legend is left behind.
        if not from_seaborn and handles is None and labels is None:
            prev_sns = getattr(self.axes, "legend_", None)
            if isinstance(prev_sns, mlegend.Legend) and getattr(
                prev_sns, "_ultraplot_seaborn", False
            ):
                handles, labels = _extract_seaborn_legend_entries(
                    self.axes, prev_sns, handler_map=handler_map
                )
                if title is None and label is None:
                    old_title = prev_sns.get_title().get_text()
                    if old_title:
                        title = old_title
                if ncols is None:
                    ncols = 1
                if order is None:
                    order = "F"
                replace_legend = prev_sns

        # Preserve Matplotlib/seaborn column layout and logical entry order when
        # called by seaborn.
        if from_seaborn:
            if ncols is None:
                ncols = 1
            if order is None:
                order = "F"

        if (from_seaborn or replace_legend is not None) and hasattr(
            self.axes, "_get_legend_handles"
        ):
            seaborn_ax_handles = frozenset(
                id(h) for h in self.axes._get_legend_handles(handler_map)
            )

        inputs = self._resolve_inputs(
            handles,
            labels,
            loc=loc,
            align=align,
            width=width,
            pad=pad,
            space=space,
            frameon=frameon,
            ncols=ncols,
            alphabetize=alphabetize,
            center=center,
            order=order,
            label=label,
            title=title,
            fontsize=fontsize,
            fontweight=fontweight,
            fontcolor=fontcolor,
            titlefontsize=titlefontsize,
            titlefontweight=titlefontweight,
            titlefontcolor=titlefontcolor,
            handle_kw=handle_kw,
            handler_map=handler_map,
            span=span,
            row=row,
            col=col,
            rows=rows,
            cols=cols,
            **kwargs,
        )

        lax, kwargs = self._resolve_axes_layout(inputs)

        kw_frame, kw_text, kw_handle, kwargs = self._resolve_style_kwargs(
            lax=lax,
            fontcolor=inputs.fontcolor,
            fontweight=inputs.fontweight,
            handle_kw=inputs.handle_kw,
            kwargs=kwargs,
        )

        objs = self._build_legends(
            lax=lax,
            inputs=inputs,
            center=center,
            alphabetize=alphabetize,
            kw_frame=kw_frame,
            kwargs=kwargs,
        )

        self._apply_handle_styles(objs, kw_text=kw_text, kw_handle=kw_handle)
        return self._finalize(
            objs,
            lax=lax,
            loc=inputs.loc,
            align=inputs.align,
            replace_legend=replace_legend,
            from_seaborn=from_seaborn,
            seaborn_ax_handles=seaborn_ax_handles,
        )
