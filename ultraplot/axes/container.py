#!/usr/bin/env python3
"""
Container class for external axes (e.g., mpltern, cartopy custom axes).

This module provides the ExternalAxesContainer class which acts as a wrapper
around external axes classes, allowing them to be used within ultraplot's
figure system while maintaining their native functionality.
"""

import inspect
from types import MethodType

import matplotlib as mpl
import matplotlib.axes as maxes
import matplotlib.colors as mcolors
import matplotlib.ticker as mticker
import matplotlib.transforms as mtransforms
import numpy as np
from matplotlib import cbook, container

from .. import constructor
from .._config import rc
from ..internals import _not_none, _pop_rc, _version_mpl, labels, warnings
from . import shared
from .cartesian import CartesianAxes

__all__ = ["ExternalAxesContainer"]

_ABOVE_AXES_TITLE_LOCS = {"left", "center", "right"}

# Mapping from ternary axis key ('t', 'l', 'r') to the spine holding its ticks.
_TERNARY_AXIS_SPINE = {
    "t": "lside",
    "l": "rside",
    "r": "tside",
}

_TERNARY_TEXT_STYLE_KEYS = (
    "border",
    "bordercolor",
    "borderwidth",
    "borderinvert",
    "borderstyle",
    "bboxcolor",
    "bboxstyle",
    "bboxalpha",
    "bboxpad",
)

_TERNARY_FORMAT_PARAMS = (
    # Axis labels and placement
    "tlabel",
    "llabel",
    "rlabel",
    "labelpad",
    "tlabelpad",
    "llabelpad",
    "rlabelpad",
    "label_kw",
    "tlabel_kw",
    "llabel_kw",
    "rlabel_kw",
    "labelposition",
    "tlabelposition",
    "llabelposition",
    "rlabelposition",
    "labelrotationmode",
    "tlabelrotationmode",
    "llabelrotationmode",
    "rlabelrotationmode",
    "labelsize",
    "tlabelsize",
    "llabelsize",
    "rlabelsize",
    "labelweight",
    "tlabelweight",
    "llabelweight",
    "rlabelweight",
    "labelcolor",
    "tlabelcolor",
    "llabelcolor",
    "rlabelcolor",
    "tcolor",
    "lcolor",
    "rcolor",
    # Limits and zoom
    "ternary_fit",
    "ternary_lim",
    "ternary_min",
    "ternary_max",
    "tlim",
    "llim",
    "rlim",
    # Locators, formatters, ticks
    "locator",
    "tlocator",
    "llocator",
    "rlocator",
    "minorlocator",
    "tminorlocator",
    "lminorlocator",
    "rminorlocator",
    "formatter",
    "tformatter",
    "lformatter",
    "rformatter",
    "tticks",
    "lticks",
    "rticks",
    "tticklabels",
    "lticklabels",
    "rticklabels",
    "tickloc",
    "ttickloc",
    "ltickloc",
    "rtickloc",
    "tickdir",
    "ttickdir",
    "ltickdir",
    "rtickdir",
    "ticklen",
    "tticklen",
    "lticklen",
    "rticklen",
    "tickwidth",
    "ttickwidth",
    "ltickwidth",
    "rtickwidth",
    "tickpad",
    "ttickpad",
    "ltickpad",
    "rtickpad",
    "ticklabelsize",
    "tticklabelsize",
    "lticklabelsize",
    "rticklabelsize",
    "ticklabelcolor",
    "tticklabelcolor",
    "lticklabelcolor",
    "rticklabelcolor",
    "tickrotation",
    "ttickrotation",
    "ltickrotation",
    "rtickrotation",
    "tickrotationmode",
    "ttickrotationmode",
    "ltickrotationmode",
    "rtickrotationmode",
    # Grids
    "tgrid",
    "lgrid",
    "rgrid",
    "tgridminor",
    "lgridminor",
    "rgridminor",
    "gridcolor",
    "tgridcolor",
    "lgridcolor",
    "rgridcolor",
    "gridalpha",
    "gridlinestyle",
    "gridls",
    "gridlinewidth",
    "gridlw",
    "gridminorcolor",
    "gridminoralpha",
    "gridminorlinestyle",
    "gridminorls",
    "gridminorlinewidth",
    "gridminorlw",
    # Appearance & cycle
    "facecolor",
    "fc",
    "edgecolor",
    "color",
    "linewidth",
    "lw",
    "cycle",
)

# Projection-specific parameters registered on Axes._format_signatures for
# ExternalAxesContainer. Exclude universal patch, rc, and GENERIC_AXIS_FORMAT_KEYS
# parameters so Figure.format() never steals them from Cartesian/Polar/Geo axes.
_EXTERNAL_FORMAT_SIGNATURE_PARAMS = (
    "external_shrink_factor",
    "external_padding",
    "ternary_fit",
    "ternary_lim",
    "ternary_min",
    "ternary_max",
    # Shared with PolarAxes / GeoAxes / TaylorAxes signatures
    "labelpad",
    # Ternary axis labels and placement
    "tlabel",
    "llabel",
    "rlabel",
    "tlabelpad",
    "llabelpad",
    "rlabelpad",
    "tlabel_kw",
    "llabel_kw",
    "rlabel_kw",
    "labelposition",
    "tlabelposition",
    "llabelposition",
    "rlabelposition",
    "labelrotationmode",
    "tlabelrotationmode",
    "llabelrotationmode",
    "rlabelrotationmode",
    "tlabelsize",
    "llabelsize",
    "rlabelsize",
    "tlabelweight",
    "llabelweight",
    "rlabelweight",
    "tlabelcolor",
    "llabelcolor",
    "rlabelcolor",
    "tcolor",
    "lcolor",
    "rcolor",
    # Limits
    "tlim",
    "llim",
    "rlim",
    # Locators, formatters, ticks
    "locator",
    "tlocator",
    "llocator",
    "rlocator",
    "minorlocator",
    "tminorlocator",
    "lminorlocator",
    "rminorlocator",
    "formatter",
    "tformatter",
    "lformatter",
    "rformatter",
    "tticks",
    "lticks",
    "rticks",
    "tticklabels",
    "lticklabels",
    "rticklabels",
    "tickloc",
    "ttickloc",
    "ltickloc",
    "rtickloc",
    "ttickdir",
    "ltickdir",
    "rtickdir",
    "tticklen",
    "lticklen",
    "rticklen",
    "ttickwidth",
    "ltickwidth",
    "rtickwidth",
    "ttickpad",
    "ltickpad",
    "rtickpad",
    "tticklabelsize",
    "lticklabelsize",
    "rticklabelsize",
    "tticklabelcolor",
    "lticklabelcolor",
    "rticklabelcolor",
    "tickrotation",
    "ttickrotation",
    "ltickrotation",
    "rtickrotation",
    "tickrotationmode",
    "ttickrotationmode",
    "ltickrotationmode",
    "rtickrotationmode",
    # Per-axis grids and shorthand grid aliases
    "tgrid",
    "lgrid",
    "rgrid",
    "tgridminor",
    "lgridminor",
    "rgridminor",
    "tgridcolor",
    "lgridcolor",
    "rgridcolor",
    "gridls",
    "gridlw",
    "gridminorls",
    "gridminorlw",
)


def _ternary_ticklabel_points(axis, renderer):
    """Adapt mpltern's tick-label bounds to Matplotlib 3.11 text layouts.

    Bound only to the container's axes; do not patch mpltern globally.
    """
    axes = axis.axes
    points = []
    for sibling in (axes.taxis, axes.laxis, axes.raxis):
        for tick in sibling._update_ticks():
            for label in (tick.label1, tick.label2):
                if not label.get_visible():
                    continue
                position = label.get_transform().transform(label.get_position())
                if not label.get_text():
                    points.append(position)
                    continue
                # This is the same text-aligned box used by Text's bbox patch.
                _, _, (corner, (width, height)) = label._get_layout(renderer)
                transform = (
                    mtransforms.Affine2D()
                    .rotate_deg(label.get_rotation())
                    .translate(*(position + corner))
                )
                points.extend(
                    transform.transform(
                        [(0, 0), (width, 0), (width, height), (0, height)]
                    )
                )
    vertices = axes._get_hexagonal_vertices()
    points.extend(axes._ternary2display_transform.transform(vertices))
    return np.asarray(points)


class ExternalAxesContainer(CartesianAxes):
    """
    Container axes that wraps an external axes instance.

    This class inherits from ultraplot's CartesianAxes and creates/manages an external
    axes as a child. It provides ultraplot's interface while delegating
    drawing and interaction to the wrapped external axes.

    Parameters
    ----------
    *args
        Positional arguments passed to Axes.__init__
    external_axes_class : type
        The external axes class to instantiate (e.g., mpltern.TernaryAxes)
    external_axes_kwargs : dict, optional
        Keyword arguments to pass to the external axes constructor
    external_shrink_factor : float, optional, default: :rc:`external.shrink`
        The factor by which to shrink the external axes within the container
        to leave room for labels. For ternary plots, labels extend significantly
        beyond the plot area, so a value of 0.90 (10% padding) helps prevent
        overlap with adjacent subplots while keeping the axes large.
    external_padding : float, optional, default: 5.0
        Padding in points to add around the external axes tight bbox. This creates
        space between the external axes and adjacent subplots, preventing overlap
        with tick labels or other elements. Set to 0 to disable padding.
    **kwargs
        Keyword arguments passed to Axes.__init__

    Notes
    -----
    When using external axes containers with multiple subplots, the external axes
    (e.g., ternary plots) are automatically shrunk to prevent label overlap with
    adjacent subplots. If you still experience overlap, you can:

    1. Increase spacing with ``wspace`` or ``hspace`` in subplots()
    2. Decrease ``external_shrink_factor`` (more aggressive shrinking)
    3. Use tight_layout or constrained_layout for automatic spacing

    Example: ``uplt.subplots(ncols=2, projection=('ternary', None), wspace=5)``

    To reduce padding between external axes and adjacent subplots, use:
    ``external_padding=2`` or ``external_padding=0`` to disable padding entirely.
    """

    _EXTERNAL_DELEGATE_BLOCKLIST = {
        # Keep UltraPlot formatting/guide behaviors on the container.
        "format",
        "colorbar",
        "legend",
        "set_title",
    }

    def __init__(
        self, *args, external_axes_class=None, external_axes_kwargs=None, **kwargs
    ):
        """Initialize the container and create the external axes child."""
        # Initialize instance variables
        self._syncing_position = False
        self._formatting_container = False
        self._external_axes = None
        self._last_external_position = None
        self._position_synced = False
        self._external_stale = True  # Track if external axes needs redrawing

        # Store external axes class and kwargs
        self._external_axes_class = external_axes_class
        self._external_axes_kwargs = external_axes_kwargs or {}

        # Store shrink factor for external axes (to fit labels)
        # Can be customized per-axes or set globally
        shrink = kwargs.pop("external_shrink_factor", None)
        if shrink is None and external_axes_class is not None:
            if external_axes_class.__module__.startswith("mpltern"):
                shrink = 0.68
        if shrink is None:
            shrink = rc["external.shrink"]
        self._external_shrink_factor = shrink

        # Store padding for tight bbox (prevents overlap with adjacent subplot elements)
        # Default 5 points (~7 pixels at 96 dpi)
        self._external_padding = kwargs.pop("external_padding", 5.0)

        # Pop the projection kwarg if it exists (matplotlib will add it)
        # We don't want to pass it to parent since we're using cartesian for container
        kwargs.pop("projection", None)

        # Pop format kwargs before passing to parent
        rc_kw, rc_mode = _pop_rc(kwargs)
        rc_kw = dict(rc_kw)
        format_kwargs = {}

        # Extract common format parameters
        # Include both general format params and GeoAxes-specific params
        # to handle cases where GeoAxes might be incorrectly wrapped
        format_params = [
            "title",
            "ltitle",
            "ctitle",
            "rtitle",
            "ultitle",
            "uctitle",
            "urtitle",
            "lltitle",
            "lctitle",
            "lrtitle",
            "abc",
            "abcloc",
            "abcstyle",
            "abcformat",
            "xlabel",
            "ylabel",
            "xlim",
            "ylim",
            "aspect",
            "grid",
            "gridminor",
            # GeoAxes-specific parameters
            "extent",
            "map_projection",
            "lonlim",
            "latlim",
            "land",
            "ocean",
            "coast",
            "rivers",
            "borders",
            "innerborders",
            "lakes",
            "labels",
            "latlines",
            "lonlines",
            "latlabels",
            "lonlabels",
            "lonlocator",
            "latlocator",
            "lonformatter",
            "latformatter",
            "lonticklen",
            "latticklen",
            "gridminor",
            "round",
            "boundinglat",
            *_TERNARY_FORMAT_PARAMS,
        ]
        for param in format_params:
            if param in kwargs:
                format_kwargs[param] = kwargs.pop(param)

        # Initialize parent ultraplot Axes
        # Don't set projection here - the class itself is already the right projection
        # and matplotlib has already resolved it before instantiation
        # Note: _subplot_spec is handled by parent Axes.__init__, no need to pop/restore it

        # Disable autoshare for external axes containers since they manage
        # external axes that don't participate in ultraplot's sharing system
        kwargs.setdefault("autoshare", False)

        super().__init__(*args, **kwargs)

        # Make the container axes invisible (it's just a holder)
        # But keep it functional for layout purposes
        self.patch.set_visible(False)
        self.patch.set_facecolor("none")

        # Hide spines
        for spine in self.spines.values():
            spine.set_visible(False)

        # Hide axes
        self.xaxis.set_visible(False)
        self.yaxis.set_visible(False)

        # Hide axis labels explicitly
        self.set_xlabel("")
        self.set_ylabel("")
        self.xaxis.label.set_visible(False)
        self.yaxis.label.set_visible(False)

        # Hide tick labels
        self.tick_params(
            axis="both",
            which="both",
            labelbottom=False,
            labeltop=False,
            labelleft=False,
            labelright=False,
            bottom=False,
            top=False,
            left=False,
            right=False,
        )

        # Ensure container participates in layout
        self.set_frame_on(False)

        # Create the external axes as a child
        if external_axes_class is not None:
            self._create_external_axes()

            # Debug: verify external axes was created
            if self._external_axes is None:
                warnings._warn_ultraplot(
                    f"Failed to create external axes of type {external_axes_class.__name__}"
                )

        # Apply any format kwargs or rc overrides passed at construction time
        if format_kwargs or rc_kw:
            self.format(rc_kw=rc_kw, rc_mode=rc_mode, skip_figure=True, **format_kwargs)

    def _create_external_axes(self):
        """Create the external axes instance as a child of this container."""
        if self._external_axes_class is None:
            return

        # Get the figure
        fig = self.get_figure()
        if fig is None:
            warnings._warn_ultraplot("Cannot create external axes without a figure")
            return

        # Prepare kwargs for external axes
        external_kwargs = self._external_axes_kwargs.copy()

        # Get projection name
        projection_name = external_kwargs.pop("projection", None)

        # Get the subplot spec from the container
        subplotspec = self.get_subplotspec()

        # Direct instantiation of the external axes class
        try:
            # Most external axes expect (fig, *args, projection=name, **kwargs)
            # or use SubplotBase initialization with subplotspec
            if subplotspec is not None:
                # Try with subplotspec (standard matplotlib way)
                try:
                    # Don't pass projection= since the class is already the right projection
                    self._external_axes = self._external_axes_class(
                        fig, subplotspec, **external_kwargs
                    )
                except TypeError as e:
                    # Some axes might not accept subplotspec this way
                    # Try with rect instead
                    rect = self.get_position()
                    # Don't pass projection= since the class is already the right projection
                    self._external_axes = self._external_axes_class(
                        fig,
                        [rect.x0, rect.y0, rect.width, rect.height],
                        **external_kwargs,
                    )
            else:
                # No subplotspec, use position rect
                rect = self.get_position()
                # Don't pass projection= since the class is already the right projection
                self._external_axes = self._external_axes_class(
                    fig,
                    [rect.x0, rect.y0, rect.width, rect.height],
                    **external_kwargs,
                )

            if (
                _version_mpl >= "3.11"
                and any(
                    base.__module__.startswith("mpltern.")
                    for base in self._external_axes_class.__mro__
                )
                and all(
                    hasattr(
                        getattr(self._external_axes, name, None),
                        "_get_points_surrounding_hexagon",
                    )
                    for name in ("taxis", "laxis", "raxis")
                )
            ):
                for axis in (
                    self._external_axes.taxis,
                    self._external_axes.laxis,
                    self._external_axes.raxis,
                ):
                    axis._get_points_surrounding_hexagon = MethodType(
                        _ternary_ticklabel_points, axis
                    )

            # Note: Most axes classes automatically register themselves with the figure
            # during __init__. We need to REMOVE them from fig.axes so that ultraplot
            # doesn't try to call ultraplot-specific methods on them.
            # The container will handle all the rendering.
            if self._external_axes in fig.axes:
                fig.axes.remove(self._external_axes)

            # Ensure external axes is visible and has higher zorder than container
            if hasattr(self._external_axes, "set_visible"):
                self._external_axes.set_visible(True)
            if hasattr(self._external_axes, "set_zorder"):
                # Set higher zorder so external axes draws on top of container
                container_zorder = self.get_zorder()
                self._external_axes.set_zorder(container_zorder + 1)
            if hasattr(self._external_axes.patch, "set_visible"):
                self._external_axes.patch.set_visible(True)

            # Ensure the external axes patch uses UltraPlot's configured facecolor
            if hasattr(self._external_axes.patch, "set_facecolor"):
                self._external_axes.patch.set_facecolor(rc["axes.facecolor"])

            # Ensure all spines are visible
            if hasattr(self._external_axes, "spines"):
                for spine in self._external_axes.spines.values():
                    if hasattr(spine, "set_visible"):
                        spine.set_visible(True)

            # Ensure axes frame is on
            if hasattr(self._external_axes, "set_frame_on"):
                self._external_axes.set_frame_on(True)

            # Set subplotspec on the external axes if it has the method
            if subplotspec is not None and hasattr(
                self._external_axes, "set_subplotspec"
            ):
                self._external_axes.set_subplotspec(subplotspec)

            # Set up position synchronization
            self._sync_position_to_external()

            # Mark external axes as stale (needs drawing)
            self._external_stale = True

            # Note: Do NOT add external axes as a child artist to the container.
            # The container's draw() method explicitly handles drawing the external axes
            # (line ~514), and adding it as a child would cause matplotlib to draw it
            # twice - once via our explicit call and once via the parent's child iteration.
            # This double-draw is especially visible in REPL environments where figures
            # are displayed multiple times.

            # After creation, ensure external axes fits within container by measuring
            # This is done lazily on first draw to ensure renderer is available

        except Exception as e:
            warnings._warn_ultraplot(
                f"Failed to create external axes {self._external_axes_class.__name__}: {e}"
            )
            self._external_axes = None

    def _shrink_external_for_labels(self, base_pos=None):
        """
        Shrink the external axes to leave room for labels that extend beyond the plot area.

        This is particularly important for ternary plots where axis labels can extend
        significantly beyond the triangular plot region.
        """
        if self._external_axes is None:
            return

        # Get the base position to shrink from
        pos = base_pos if base_pos is not None else self._external_axes.get_position()

        # Shrink to leave room for labels that extend beyond the plot area
        # For ternary axes, labels typically need about 10% padding (0.90 shrink factor)
        # This prevents label overlap with adjacent subplots
        # Use the configured shrink factor
        shrink_factor = getattr(self, "_external_shrink_factor", rc["external.shrink"])

        # Center the external axes within the container to add uniform margins.
        new_width = pos.width * shrink_factor
        new_height = pos.height * shrink_factor
        new_x0 = pos.x0 + (pos.width - new_width) / 2
        new_y0 = pos.y0 + (pos.height - new_height) / 2

        # Set the new position
        from matplotlib.transforms import Bbox

        new_pos = Bbox.from_bounds(new_x0, new_y0, new_width, new_height)

        if hasattr(self._external_axes, "set_position"):
            self._external_axes.set_position(new_pos)

        # Also adjust aspect if the external axes has aspect control
        # This helps ternary axes maintain their triangular shape
        if hasattr(self._external_axes, "set_aspect"):
            try:
                self._external_axes.set_aspect("equal", adjustable="box")
            except Exception:
                pass  # Some axes types don't support aspect adjustment

    def _ensure_external_fits_within_container(self, renderer):
        """
        Iteratively shrink external axes until it fits completely within container bounds.

        This ensures that external axes labels don't extend beyond the container's
        allocated space and overlap with adjacent subplots.
        """
        if self._external_axes is None:
            return

        if (
            self._external_axes.__class__.__module__.startswith("mpltern")
            and self._external_shrink_factor < 1
        ):
            return

        if not hasattr(self._external_axes, "get_tightbbox"):
            return

        # Get container bounds in display coordinates
        container_pos = self.get_position()
        container_bbox = container_pos.transformed(self.figure.transFigure)
        # Reserve vertical space for titles/abc labels.
        title_pad_px = 0.0
        for loc, obj in self._title_dict.items():
            if not self._title_reserves_external_space(loc):
                continue
            if not obj.get_visible():
                continue
            if not obj.get_text():
                continue
            try:
                bbox = obj.get_window_extent(renderer)
            except Exception:
                continue
            if bbox.height > title_pad_px:
                title_pad_px = bbox.height
        if title_pad_px > 0 and title_pad_px < container_bbox.height:
            from matplotlib.transforms import Bbox

            container_bbox = Bbox.from_bounds(
                container_bbox.x0,
                container_bbox.y0,
                container_bbox.width,
                container_bbox.height - title_pad_px,
            )
        padding = getattr(self, "_external_padding", 0.0) or 0.0
        ptp = getattr(renderer, "points_to_pixels", None)
        if padding > 0 and callable(ptp):
            try:
                pad_px = ptp(padding)
                if not isinstance(pad_px, (int, float)):
                    raise TypeError("points_to_pixels returned non-numeric value")
                if (
                    pad_px * 2 < container_bbox.width
                    and pad_px * 2 < container_bbox.height
                ):
                    from matplotlib.transforms import Bbox

                    container_bbox = Bbox.from_bounds(
                        container_bbox.x0 + pad_px,
                        container_bbox.y0 + pad_px,
                        container_bbox.width - 2 * pad_px,
                        container_bbox.height - 2 * pad_px,
                    )
            except Exception:
                # If renderer can't convert points to pixels, skip padding.
                pass

        # Try up to 10 iterations to fit the external axes within container
        max_iterations = 10
        tolerance = 1.0  # 1 pixel tolerance

        for iteration in range(max_iterations):
            # Get external axes tight bbox (includes labels)
            ext_tight = self._external_axes.get_tightbbox(renderer)

            if ext_tight is None:
                break

            # Check if external axes extends beyond container
            extends_left = ext_tight.x0 < container_bbox.x0 - tolerance
            extends_right = ext_tight.x1 > container_bbox.x1 + tolerance
            extends_bottom = ext_tight.y0 < container_bbox.y0 - tolerance
            extends_top = ext_tight.y1 > container_bbox.y1 + tolerance

            if not (extends_left or extends_right or extends_bottom or extends_top):
                # Fits within container, we're done
                break

            # Calculate how much we need to shrink
            current_pos = self._external_axes.get_position()

            # Calculate shrink factors needed in each direction
            shrink_x = 1.0
            shrink_y = 1.0

            if extends_left or extends_right:
                # Need to shrink horizontally
                available_width = container_bbox.width
                needed_width = ext_tight.width
                if needed_width > 0:
                    shrink_x = min(0.95, available_width / needed_width * 0.95)

            if extends_bottom or extends_top:
                # Need to shrink vertically
                available_height = container_bbox.height
                needed_height = ext_tight.height
                if needed_height > 0:
                    shrink_y = min(0.95, available_height / needed_height * 0.95)

            # Use the more aggressive shrink factor
            shrink_factor = min(shrink_x, shrink_y)

            # Apply shrinking with top-aligned, left-offset positioning
            center_x = current_pos.x0 + current_pos.width / 2
            new_width = current_pos.width * shrink_factor
            new_height = current_pos.height * shrink_factor
            # Move 5% to the left from center
            new_x0 = center_x - new_width / 2 - current_pos.width * 0.05
            left_bound = current_pos.x0
            right_bound = current_pos.x0 + current_pos.width - new_width
            if right_bound >= left_bound:
                new_x0 = min(max(new_x0, left_bound), right_bound)
            new_y0 = current_pos.y0 + current_pos.height - new_height

            from matplotlib.transforms import Bbox

            new_pos = Bbox.from_bounds(new_x0, new_y0, new_width, new_height)
            self._external_axes.set_position(new_pos)

            # Mark as stale to ensure it redraws with new position
            if hasattr(self._external_axes, "stale"):
                self._external_axes.stale = True

    def _sync_position_to_external(self):
        """Synchronize the container position to the external axes."""
        if self._external_axes is None:
            return

        # Copy position from container to external axes and apply shrink
        pos = self.get_position()
        if hasattr(self._external_axes, "set_position"):
            self._external_axes.set_position(pos)
            self._shrink_external_for_labels(base_pos=pos)

    def set_position(self, pos, which="both"):
        """Override to sync position changes to external axes."""
        super().set_position(pos, which=which)
        if not getattr(self, "_syncing_position", False):
            self._sync_position_to_external()
            self._last_external_position = None
            self._position_synced = False
            self._external_stale = True

    def _reposition_subplot(self):
        super()._reposition_subplot()
        if not getattr(self, "_syncing_position", False):
            self._sync_position_to_external()
            self._last_external_position = None
            self._position_synced = False
            self._external_stale = True

    def _update_title_position(self, renderer):
        super()._update_title_position(renderer)
        if self._external_axes is None:
            return
        if not self._external_axes.__class__.__module__.startswith("mpltern"):
            return
        fig = self.figure
        if fig is None:
            return
        container_bbox = self.get_position().transformed(fig.transFigure)
        if container_bbox.height <= 0:
            return
        for loc, obj in self._title_dict.items():
            if not self._title_reserves_external_space(loc):
                continue
            bbox = obj.get_window_extent(renderer)
            overflow = bbox.y1 - container_bbox.y1
            if overflow > 0:
                x, y = obj.get_position()
                y -= overflow / container_bbox.height
                obj.set_position((x, y))

    def _title_reserves_external_space(self, loc):
        """
        Return whether a title-like artist needs room above an external axes.
        """
        if loc == "abc":
            loc = self._abc_loc
        return loc in _ABOVE_AXES_TITLE_LOCS

    def _iter_axes(self, hidden=True, children=True, panels=True):
        """
        Override to only yield the container itself, not the external axes.

        The external axes is a rendering child, not a logical ultraplot child,
        so we don't want ultraplot's iteration to find it and call ultraplot
        methods on it.
        """
        # Only yield self (the container), never the external axes
        yield self

    def _is_mpltern(self):
        """Return whether the wrapped external axes comes from ``mpltern``."""
        ext = getattr(self, "_external_axes", None)
        if ext is not None:
            return ext.__class__.__module__.startswith("mpltern")
        cls = getattr(self, "_external_axes_class", None)
        return cls is not None and cls.__module__.startswith("mpltern")

    def _resolve_external_transform(self, transform):
        """Translate UltraPlot string transform names for external axes."""
        ext = self._external_axes
        if ext is None or transform is None or not isinstance(transform, str):
            return transform
        key = transform.lower()
        if key == "data":
            return ext.transData
        if key == "axes":
            return ext.transAxes
        if key in ("ternary", "ternary_axes") and hasattr(ext, "transTernaryAxes"):
            return ext.transTernaryAxes
        if key == "figure":
            return self.figure.transFigure
        if key == "subfigure":
            return self.figure.transSubfigure
        return transform

    def _apply_external_text_style(self, obj, style_kw):
        """Apply UltraPlot border/bbox conveniences to an external Text artist."""
        if not style_kw:
            return obj
        props = dict(style_kw)
        props.setdefault("borderstyle", rc["text.borderstyle"])
        obj.update = labels._update_label.__get__(obj)
        obj.update(props)
        return obj

    def _convert_ternary_point(self, coords, coord_system):
        """Convert a 3-element barycentric coordinate ``(t, l, r)`` to ``(x, y)``."""
        ext = self._external_axes
        if (
            ext is None
            or not self._is_mpltern()
            or coords is None
            or isinstance(coords, (str, dict))
        ):
            return coords, coord_system
        try:
            arr = np.asarray(coords, dtype=float)
        except (TypeError, ValueError):
            return coords, coord_system
        if arr.ndim != 1 or arr.size != 3:
            return coords, coord_system

        use_axes_proj = coord_system in ("ternary", "ternary_axes") or (
            hasattr(ext, "transTernaryAxes") and coord_system is ext.transTernaryAxes
        )
        if use_axes_proj and hasattr(ext, "transAxesProjection"):
            xy = tuple(ext.transAxesProjection.transform(arr).tolist())
            return xy, getattr(ext, "transOuterAxes", "data")
        if (
            coord_system in (None, "data") or coord_system is ext.transData
        ) and hasattr(ext, "transProjection"):
            xy = tuple(ext.transProjection.transform(arr).tolist())
            return xy, "data"
        return coords, coord_system

    def _delegate_plot(self, method_name, *args, **kwargs):
        """Delegate a plotting method to the external axes with UltraPlot guide hooks."""
        ext = self._external_axes
        if ext is None or not hasattr(ext, method_name):
            return getattr(super(), method_name)(*args, **kwargs)

        colorbar = kwargs.pop("colorbar", None)
        colorbar_kw = kwargs.pop("colorbar_kw", None)
        legend = kwargs.pop("legend", None)
        legend_kw = kwargs.pop("legend_kw", None)
        cmap_kw = kwargs.pop("cmap_kw", None)
        norm_kw = kwargs.pop("norm_kw", None)

        if "cmap" in kwargs or cmap_kw:
            cmap = kwargs.get("cmap", None)
            if cmap_kw:
                kwargs["cmap"] = constructor.Colormap(cmap, **cmap_kw)
            elif cmap is not None and not isinstance(cmap, mcolors.Colormap):
                if not (isinstance(cmap, str) and cmap in mpl.colormaps):
                    kwargs["cmap"] = constructor.Colormap(cmap)

        if "norm" in kwargs or norm_kw:
            norm = kwargs.get("norm", None)
            if norm_kw or (
                norm is not None and not isinstance(norm, mcolors.Normalize)
            ):
                kwargs["norm"] = constructor.Norm(norm, **(norm_kw or {}))

        self._external_stale = True
        result = getattr(ext, method_name)(*args, **kwargs)

        if colorbar or legend or colorbar_kw or legend_kw:
            self._update_guide(
                result,
                legend=legend,
                legend_kw=legend_kw,
                colorbar=colorbar,
                colorbar_kw=colorbar_kw,
            )
        return result

    # Plotting method delegation
    # Override plotting and annotation methods to delegate to external axes
    def plot(self, *args, **kwargs):
        """Delegate plot to external axes."""
        return self._delegate_plot("plot", *args, **kwargs)

    def scatter(self, *args, **kwargs):
        """Delegate scatter to external axes."""
        return self._delegate_plot("scatter", *args, **kwargs)

    def fill(self, *args, **kwargs):
        """Delegate fill to external axes."""
        return self._delegate_plot("fill", *args, **kwargs)

    def contour(self, *args, **kwargs):
        """Delegate contour to external axes."""
        return self._delegate_plot("contour", *args, **kwargs)

    def contourf(self, *args, **kwargs):
        """Delegate contourf to external axes."""
        return self._delegate_plot("contourf", *args, **kwargs)

    def pcolormesh(self, *args, **kwargs):
        """Delegate pcolormesh to external axes."""
        return self._delegate_plot("pcolormesh", *args, **kwargs)

    def tripcolor(self, *args, **kwargs):
        """Delegate tripcolor to external axes."""
        return self._delegate_plot("tripcolor", *args, **kwargs)

    def tricontour(self, *args, **kwargs):
        """Delegate tricontour to external axes."""
        return self._delegate_plot("tricontour", *args, **kwargs)

    def tricontourf(self, *args, **kwargs):
        """Delegate tricontourf to external axes."""
        return self._delegate_plot("tricontourf", *args, **kwargs)

    def triplot(self, *args, **kwargs):
        """Delegate triplot to external axes."""
        return self._delegate_plot("triplot", *args, **kwargs)

    def tribin(self, *args, **kwargs):
        """Delegate tribin to external axes."""
        return self._delegate_plot("tribin", *args, **kwargs)

    def imshow(self, *args, **kwargs):
        """Delegate imshow to external axes."""
        return self._delegate_plot("imshow", *args, **kwargs)

    def hexbin(self, *args, **kwargs):
        """Delegate hexbin to external axes."""
        return self._delegate_plot("hexbin", *args, **kwargs)

    def hist2d(self, *args, **kwargs):
        """Delegate hist2d to external axes."""
        return self._delegate_plot("hist2d", *args, **kwargs)

    def quiver(self, *args, **kwargs):
        """Delegate quiver to external axes."""
        return self._delegate_plot("quiver", *args, **kwargs)

    def barbs(self, *args, **kwargs):
        """Delegate barbs to external axes."""
        return self._delegate_plot("barbs", *args, **kwargs)

    def arrow(self, *args, **kwargs):
        """Delegate arrow to external axes."""
        return self._delegate_plot("arrow", *args, **kwargs)

    def axline(self, *args, **kwargs):
        """Delegate axline to external axes."""
        return self._delegate_plot("axline", *args, **kwargs)

    def axtline(self, *args, **kwargs):
        """Delegate equi-t line to external ternary axes."""
        return self._delegate_plot("axtline", *args, **kwargs)

    def axlline(self, *args, **kwargs):
        """Delegate equi-l line to external ternary axes."""
        return self._delegate_plot("axlline", *args, **kwargs)

    def axrline(self, *args, **kwargs):
        """Delegate equi-r line to external ternary axes."""
        return self._delegate_plot("axrline", *args, **kwargs)

    def axtspan(self, *args, **kwargs):
        """Delegate equi-t span to external ternary axes."""
        return self._delegate_plot("axtspan", *args, **kwargs)

    def axlspan(self, *args, **kwargs):
        """Delegate equi-l span to external ternary axes."""
        return self._delegate_plot("axlspan", *args, **kwargs)

    def axrspan(self, *args, **kwargs):
        """Delegate equi-r span to external ternary axes."""
        return self._delegate_plot("axrspan", *args, **kwargs)

    def clabel(self, *args, **kwargs):
        """Delegate contour labeling to external axes."""
        return self._delegate_plot("clabel", *args, **kwargs)

    def errorbar(self, *args, **kwargs):
        """Delegate errorbar to external axes."""
        return self._delegate_plot("errorbar", *args, **kwargs)

    def text(self, *args, **kwargs):
        """
        Delegate text to the wrapped external axes when available.

        Supports native external coordinate signatures (such as
        ``ax.text(t, l, r, s)`` on ``mpltern`` ternary axes), UltraPlot
        string transform shortcuts (``'data'``, ``'axes'``, ``'ternary'``,
        ``'figure'``), and UltraPlot ``border``/``bbox`` styling options.
        """
        ext = self._external_axes
        if ext is None or not hasattr(ext, "text"):
            return super().text(*args, **kwargs)

        kwargs.pop("avoid_overlap", None)
        style_kw = {}
        for key in _TERNARY_TEXT_STYLE_KEYS:
            if key in kwargs:
                style_kw[key] = kwargs.pop(key)
        if "bbox" in kwargs and isinstance(kwargs["bbox"], bool):
            style_kw["bbox"] = kwargs.pop("bbox")
        if "transform" in kwargs:
            kwargs["transform"] = self._resolve_external_transform(kwargs["transform"])

        self._external_stale = True
        obj = ext.text(*args, **kwargs)
        return self._apply_external_text_style(obj, style_kw)

    def annotate(
        self,
        text,
        xy,
        xytext=None,
        xycoords="data",
        textcoords=None,
        arrowprops=None,
        annotation_clip=None,
        **kwargs,
    ):
        """
        Delegate annotate to the wrapped external axes when available.

        For ``mpltern`` ternary axes, 3-element barycentric coordinates
        ``(t, l, r)`` are accepted directly for ``xy`` and ``xytext``.
        """
        ext = self._external_axes
        if ext is None or not hasattr(ext, "annotate"):
            return super().annotate(
                text,
                xy=xy,
                xytext=xytext,
                xycoords=xycoords,
                textcoords=textcoords,
                arrowprops=arrowprops,
                annotation_clip=annotation_clip,
                **kwargs,
            )

        kwargs.pop("avoid_overlap", None)
        style_kw = {}
        for key in _TERNARY_TEXT_STYLE_KEYS:
            if key in kwargs:
                style_kw[key] = kwargs.pop(key)
        if "bbox" in kwargs and isinstance(kwargs["bbox"], bool):
            style_kw["bbox"] = kwargs.pop("bbox")

        xy, xycoords = self._convert_ternary_point(xy, xycoords)
        if isinstance(xycoords, str) and xycoords.lower() in (
            "axes",
            "figure",
            "subfigure",
        ):
            xycoords = self._resolve_external_transform(xycoords)

        if xytext is not None:
            effective_textcoords = textcoords if textcoords is not None else xycoords
            xytext, resolved_tc = self._convert_ternary_point(
                xytext, effective_textcoords
            )
            if textcoords is not None or resolved_tc != effective_textcoords:
                textcoords = resolved_tc
            if isinstance(textcoords, str) and textcoords.lower() in (
                "axes",
                "figure",
                "subfigure",
            ):
                textcoords = self._resolve_external_transform(textcoords)

        self._external_stale = True
        obj = ext.annotate(
            text,
            xy=xy,
            xytext=xytext,
            xycoords=xycoords,
            textcoords=textcoords,
            arrowprops=arrowprops,
            annotation_clip=annotation_clip,
            **kwargs,
        )
        return self._apply_external_text_style(obj, style_kw)

    def grid(self, visible=None, which="major", axis="both", **kwargs):
        """Delegate grid configuration to external axes when supported."""
        ext = self._external_axes
        if (
            ext is not None
            and not getattr(self, "_formatting_container", False)
            and hasattr(ext, "grid")
            and not (self._is_mpltern() and axis in ("x", "y"))
        ):
            self._external_stale = True
            return ext.grid(visible=visible, which=which, axis=axis, **kwargs)
        return super().grid(visible=visible, which=which, axis=axis, **kwargs)

    def tick_params(self, axis="both", **kwargs):
        """Delegate tick parameter configuration to external axes when supported."""
        ext = self._external_axes
        if (
            ext is not None
            and not getattr(self, "_formatting_container", False)
            and hasattr(ext, "tick_params")
            and not (self._is_mpltern() and axis in ("x", "y"))
        ):
            self._external_stale = True
            return ext.tick_params(axis=axis, **kwargs)
        return super().tick_params(axis=axis, **kwargs)

    def set_prop_cycle(self, *args, **kwargs):
        """Delegate property cycle configuration to external axes when supported."""
        ext = self._external_axes
        if (
            ext is not None
            and not getattr(self, "_formatting_container", False)
            and hasattr(ext, "set_prop_cycle")
        ):
            self._external_stale = True
            ext.set_prop_cycle(*args, **kwargs)
        return super().set_prop_cycle(*args, **kwargs)

    def set_facecolor(self, color):
        """Set background facecolor on the wrapped external axes."""
        ext = self._external_axes
        if (
            ext is not None
            and not getattr(self, "_formatting_container", False)
            and hasattr(ext, "set_facecolor")
        ):
            self._external_stale = True
            return ext.set_facecolor(color)
        return super().set_facecolor(color)

    def get_legend_handles_labels(self, *args, **kwargs):
        """Return legend handles and labels including artists on external axes."""
        handles, labels_out = super().get_legend_handles_labels(*args, **kwargs)
        ext = self._external_axes
        if ext is not None and hasattr(ext, "get_legend_handles_labels"):
            ext_handles, ext_labels = ext.get_legend_handles_labels(*args, **kwargs)
            seen = {id(h) for h in handles}
            for handle, label in zip(ext_handles, ext_labels):
                if id(handle) not in seen:
                    handles.append(handle)
                    labels_out.append(label)
                    seen.add(id(handle))
        return handles, labels_out

    def legend(self, handles=None, labels=None, loc=None, **kwargs):
        """
        Add an inset or outer legend for this external axes container.

        For ``mpltern`` ternary axes, an unspecified or ``'best'`` inset
        location defaults to ``'upper right'`` with ``ncols=1`` so the legend
        sits cleanly beside the triangle apex instead of overlapping plotted
        data inside the empty container bounds.
        """
        if self._is_mpltern():
            if loc is None or loc is True or loc in ("best", "inset", "i", 0):
                loc = "upper right"
                if "ncols" not in kwargs and "ncol" not in kwargs:
                    kwargs["ncols"] = 1
                if "bbox_to_anchor" not in kwargs:
                    has_top_title = any(
                        obj.get_visible() and obj.get_text()
                        for tloc, obj in self._title_dict.items()
                        if self._title_reserves_external_space(tloc)
                    )
                    if has_top_title:
                        kwargs["bbox_to_anchor"] = (1.0, 0.90)
                        kwargs.setdefault("bbox_transform", self.transAxes)
        return super().legend(handles=handles, labels=labels, loc=loc, **kwargs)

    def get_external_axes(self):
        """
        Get the wrapped external axes instance.

        Returns
        -------
        axes
            The external axes instance, or None if not created
        """
        return self._external_axes

    def has_external_child(self):
        """
        Check if this container has an external axes child.

        Returns
        -------
        bool
            True if an external axes instance exists, False otherwise
        """
        return self._external_axes is not None

    def has_external_axes(self):
        """Alias for :meth:`has_external_child`."""
        return self.has_external_child()

    def get_external_child(self):
        """
        Get the external axes child (alias for get_external_axes).

        Returns
        -------
        axes
            The external axes instance, or None if not created
        """
        return self.get_external_axes()

    def get_transform(self, *args, **kwargs):
        """
        Delegate projection-specific transform lookups to the external axes.

        Some external axes classes (for example WCSAxes) accept extra arguments
        like ``frame`` on ``get_transform()``. Without an explicit override here,
        the container inherits ``Artist.get_transform()`` and masks that API.
        """
        if self._external_axes is not None:
            ext_get_transform = getattr(
                type(self._external_axes), "get_transform", None
            )
            base_get_transform = getattr(maxes.Axes, "get_transform", None)
            if args or kwargs or ext_get_transform is not base_get_transform:
                return self._external_axes.get_transform(*args, **kwargs)
        return super().get_transform()

    def clear(self):
        """Clear the container and mark external axes as stale."""
        # Mark external axes as stale before clearing
        self._external_stale = True
        # Clear the container
        super().clear()
        # If we have external axes, clear it too
        if self._external_axes is not None:
            self._external_axes.clear()

    def _format_ternary(self, kwargs):
        """Apply ternary-specific formatting parameters to an ``mpltern`` axes.

        Must be called inside an active ``rc.context(rc_kw, mode=rc_mode)`` block
        so rc-backed settings (``grid``, ``gridminor``, ``cycle``, ``tick*``,
        ``label*``, etc.) resolve uniformly for direct ``ax.format()``,
        ``SubplotGrid.format()``, ``Figure.format()``, and ``uplt.subplots()``.
        """
        ext = self._external_axes
        if ext is None:
            return

        # 1. Limits and zoomed crop regions
        ternary_fit = kwargs.pop("ternary_fit", "rectangle")
        ternary_lim = kwargs.pop("ternary_lim", None)
        ternary_min = kwargs.pop("ternary_min", None)
        ternary_max = kwargs.pop("ternary_max", None)
        tlim = kwargs.pop("tlim", None)
        llim = kwargs.pop("llim", None)
        rlim = kwargs.pop("rlim", None)

        if ternary_lim is not None and hasattr(ext, "set_ternary_lim"):
            ext.set_ternary_lim(*ternary_lim, fit=ternary_fit)
        if ternary_min is not None and hasattr(ext, "set_ternary_min"):
            ext.set_ternary_min(*ternary_min, fit=ternary_fit)
        if ternary_max is not None and hasattr(ext, "set_ternary_max"):
            ext.set_ternary_max(*ternary_max, fit=ternary_fit)

        provided_lims = {
            k: v for k, v in (("t", tlim), ("l", llim), ("r", rlim)) if v is not None
        }
        if len(provided_lims) == 1:
            axis_key, lim = next(iter(provided_lims.items()))
            setter = getattr(ext, f"set_{axis_key}lim", None)
            if callable(setter):
                setter(*lim, fit=ternary_fit)
        elif len(provided_lims) > 1 and hasattr(ext, "set_ternary_lim"):
            tmin, tmax = provided_lims.get("t", ext.get_tlim())
            lmin, lmax = provided_lims.get("l", ext.get_llim())
            rmin, rmax = provided_lims.get("r", ext.get_rlim())
            ext.set_ternary_lim(tmin, tmax, lmin, lmax, rmin, rmax, fit=ternary_fit)

        # 2. Axis labels, positions, rotation modes, and label text properties
        shared_labelpad = _not_none(
            kwargs.pop("labelpad", None), rc.find("label.pad", context=True)
        )
        shared_label_kw = kwargs.pop("label_kw", None) or {}
        shared_labelpos = kwargs.pop("labelposition", None)
        shared_labelrot = kwargs.pop("labelrotationmode", None)
        shared_labelsize = _not_none(
            kwargs.pop("labelsize", None), rc.find("label.size", context=True)
        )
        shared_labelweight = _not_none(
            kwargs.pop("labelweight", None), rc.find("label.weight", context=True)
        )
        shared_labelcolor = _not_none(
            kwargs.pop("labelcolor", None), rc.find("label.color", context=True)
        )

        axis_colors = {}
        for key in ("t", "l", "r"):
            axis = getattr(ext, f"{key}axis", None)
            color_val = kwargs.pop(f"{key}color", None)
            if color_val is not None:
                axis_colors[key] = color_val

            label_text = kwargs.pop(f"{key}label", None)
            label_pad = _not_none(kwargs.pop(f"{key}labelpad", None), shared_labelpad)
            label_kw = {**shared_label_kw, **(kwargs.pop(f"{key}label_kw", None) or {})}
            lsize = _not_none(kwargs.pop(f"{key}labelsize", None), shared_labelsize)
            lweight = _not_none(
                kwargs.pop(f"{key}labelweight", None), shared_labelweight
            )
            lcolor = _not_none(
                kwargs.pop(f"{key}labelcolor", None), color_val, shared_labelcolor
            )
            if lsize is not None:
                label_kw.setdefault("fontsize", lsize)
            if lweight is not None:
                label_kw.setdefault("fontweight", lweight)
            if lcolor is not None:
                label_kw.setdefault("color", lcolor)

            if label_text is not None:
                setter = getattr(ext, f"set_{key}label", None)
                if callable(setter):
                    if label_pad is not None:
                        setter(label_text, labelpad=label_pad, **label_kw)
                    else:
                        setter(label_text, **label_kw)
            elif axis is not None:
                if label_pad is not None:
                    axis.labelpad = label_pad
                if label_kw:
                    axis.label.update(label_kw)

            lpos = _not_none(kwargs.pop(f"{key}labelposition", None), shared_labelpos)
            if (
                lpos is not None
                and axis is not None
                and hasattr(axis, "set_label_position")
            ):
                axis.set_label_position(lpos)

            lrot = _not_none(
                kwargs.pop(f"{key}labelrotationmode", None), shared_labelrot
            )
            if (
                lrot is not None
                and axis is not None
                and hasattr(axis, "set_label_rotation_mode")
            ):
                axis.set_label_rotation_mode(lrot)

        # 3. Locators, formatters, explicit ticks & ticklabels
        shared_locator = kwargs.pop("locator", None)
        shared_minorlocator = kwargs.pop("minorlocator", None)
        shared_formatter = kwargs.pop("formatter", None)

        for key in ("t", "l", "r"):
            axis = getattr(ext, f"{key}axis", None)
            loc = _not_none(kwargs.pop(f"{key}locator", None), shared_locator)
            mloc = _not_none(
                kwargs.pop(f"{key}minorlocator", None), shared_minorlocator
            )
            fmt = _not_none(kwargs.pop(f"{key}formatter", None), shared_formatter)
            ticks = kwargs.pop(f"{key}ticks", None)
            ticklabels = kwargs.pop(f"{key}ticklabels", None)

            if axis is None:
                continue
            if loc is not None:
                axis.set_major_locator(constructor.Locator(loc))
            if mloc is not None:
                axis.set_minor_locator(constructor.Locator(mloc))
            if fmt is not None:
                axis.set_major_formatter(constructor.Formatter(fmt))
            if ticks is not None:
                axis.set_ticks(ticks)
            if ticklabels is not None:
                axis.set_ticklabels(ticklabels)

        # 4. Tick positions & styling
        shared_tickloc = kwargs.pop("tickloc", None)
        shared_tickdir = _not_none(
            kwargs.pop("tickdir", None), rc.find("tick.dir", context=True)
        )
        shared_ticklen = _not_none(
            kwargs.pop("ticklen", None), rc.find("tick.len", context=True)
        )
        shared_tickwidth = _not_none(
            kwargs.pop("tickwidth", None), rc.find("tick.width", context=True)
        )
        shared_tickpad = _not_none(
            kwargs.pop("tickpad", None), rc.find("tick.pad", context=True)
        )
        shared_ticklabelsize = _not_none(
            kwargs.pop("ticklabelsize", None), rc.find("tick.labelsize", context=True)
        )
        shared_ticklabelcolor = _not_none(
            kwargs.pop("ticklabelcolor", None), rc.find("tick.labelcolor", context=True)
        )
        shared_tickrot = kwargs.pop("tickrotation", None)
        shared_tickrotmode = kwargs.pop("tickrotationmode", None)

        for key in ("t", "l", "r"):
            axis = getattr(ext, f"{key}axis", None)
            tloc = _not_none(kwargs.pop(f"{key}tickloc", None), shared_tickloc)
            if (
                tloc is not None
                and axis is not None
                and hasattr(axis, "set_ticks_position")
            ):
                axis.set_ticks_position(tloc)

            tp_kw = {}
            tdir = _not_none(kwargs.pop(f"{key}tickdir", None), shared_tickdir)
            tlen = _not_none(kwargs.pop(f"{key}ticklen", None), shared_ticklen)
            twidth = _not_none(kwargs.pop(f"{key}tickwidth", None), shared_tickwidth)
            tpad = _not_none(kwargs.pop(f"{key}tickpad", None), shared_tickpad)
            tlsize = _not_none(
                kwargs.pop(f"{key}ticklabelsize", None), shared_ticklabelsize
            )
            tlcolor = _not_none(
                kwargs.pop(f"{key}ticklabelcolor", None), shared_ticklabelcolor
            )
            trot = _not_none(kwargs.pop(f"{key}tickrotation", None), shared_tickrot)
            trotmode = _not_none(
                kwargs.pop(f"{key}tickrotationmode", None), shared_tickrotmode
            )

            if tdir is not None:
                tp_kw["direction"] = tdir
            if tlen is not None:
                tp_kw["length"] = tlen
            if twidth is not None:
                tp_kw["width"] = twidth
            if tpad is not None:
                tp_kw["pad"] = tpad
            if tlsize is not None:
                tp_kw["labelsize"] = tlsize
            if key in axis_colors:
                tp_kw["colors"] = axis_colors[key]
            if tlcolor is not None:
                tp_kw["labelcolor"] = tlcolor
            if trot is not None:
                tp_kw["labelrotation"] = trot
            if trotmode is not None:
                tp_kw["labelrotation_mode"] = trotmode

            if tp_kw and hasattr(ext, "tick_params"):
                ext.tick_params(axis=key, which="both", **tp_kw)

            # Color the corresponding ternary spine when tcolor/lcolor/rcolor is given
            if key in axis_colors and hasattr(ext, "spines"):
                spine_name = _TERNARY_AXIS_SPINE.get(key)
                if spine_name in ext.spines:
                    ext.spines[spine_name].set_edgecolor(axis_colors[key])

        # 5. Gridlines (major & minor, global & per-axis)
        grid_global = _not_none(kwargs.pop("grid", None), rc.find("grid", context=True))
        gridminor_global = _not_none(
            kwargs.pop("gridminor", None), rc.find("gridminor", context=True)
        )
        major_style = {}
        grid_color = _not_none(
            kwargs.pop("gridcolor", None), rc.find("grid.color", context=True)
        )
        grid_alpha = _not_none(
            kwargs.pop("gridalpha", None), rc.find("grid.alpha", context=True)
        )
        grid_ls = _not_none(
            kwargs.pop("gridlinestyle", None),
            kwargs.pop("gridls", None),
            rc.find("grid.linestyle", context=True),
        )
        grid_lw = _not_none(
            kwargs.pop("gridlinewidth", None),
            kwargs.pop("gridlw", None),
            rc.find("grid.linewidth", context=True),
        )
        if grid_color is not None:
            major_style["color"] = grid_color
        if grid_alpha is not None:
            major_style["alpha"] = grid_alpha
        if grid_ls is not None:
            major_style["linestyle"] = grid_ls
        if grid_lw is not None:
            major_style["linewidth"] = grid_lw

        minor_style = {}
        gmc = _not_none(
            kwargs.pop("gridminorcolor", None),
            rc.find("grid.minor.color", context=True),
        )
        gma = _not_none(
            kwargs.pop("gridminoralpha", None),
            rc.find("grid.minor.alpha", context=True),
        )
        gmls = _not_none(
            kwargs.pop("gridminorlinestyle", None),
            kwargs.pop("gridminorls", None),
            rc.find("grid.minor.linestyle", context=True),
        )
        gmlw = _not_none(
            kwargs.pop("gridminorlinewidth", None),
            kwargs.pop("gridminorlw", None),
            rc.find("grid.minor.linewidth", context=True),
        )
        if gmc is not None:
            minor_style["color"] = gmc
        if gma is not None:
            minor_style["alpha"] = gma
        if gmls is not None:
            minor_style["linestyle"] = gmls
        if gmlw is not None:
            minor_style["linewidth"] = gmlw

        for key in ("t", "l", "r"):
            axis = getattr(ext, f"{key}axis", None)
            g_major = _not_none(kwargs.pop(f"{key}grid", None), grid_global)
            g_minor = _not_none(kwargs.pop(f"{key}gridminor", None), gridminor_global)
            axis_gcolor = kwargs.pop(f"{key}gridcolor", None)

            if (
                g_major is not None
                or axis_gcolor is not None
                or (major_style and g_major is not False)
            ):
                if axis is not None:
                    kw = dict(major_style)
                    if axis_gcolor is not None:
                        kw["color"] = axis_gcolor
                    if isinstance(g_major, dict):
                        kw.update(g_major)
                        axis.grid(True, which="major", **kw)
                    elif g_major is False:
                        axis.grid(False, which="major")
                    elif g_major is True or kw:
                        axis.grid(True, which="major", **kw)

            if g_minor is not None or (minor_style and g_minor is not False):
                if axis is not None:
                    kw = dict(minor_style)
                    if axis_gcolor is not None and "color" not in kw:
                        kw["color"] = axis_gcolor
                    if isinstance(g_minor, dict):
                        kw.update(g_minor)
                        g_minor = True
                    if g_minor is False:
                        axis.grid(False, which="minor")
                    elif g_minor is True or kw:
                        if isinstance(axis.get_minor_locator(), mticker.NullLocator):
                            axis.set_minor_locator(mticker.AutoMinorLocator())
                        axis.grid(True, which="minor", **kw)

        # 6. Facecolor, spines, and color/property cycle
        facecolor = _not_none(
            kwargs.pop("facecolor", None),
            kwargs.pop("fc", None),
            rc.find("axes.facecolor", context=True),
        )
        if facecolor is not None and hasattr(ext.patch, "set_facecolor"):
            ext.patch.set_facecolor(facecolor)

        edgecolor = _not_none(
            kwargs.pop("edgecolor", None), rc.find("axes.edgecolor", context=True)
        )
        all_color = kwargs.pop("color", None)
        linewidth = _not_none(
            kwargs.pop("linewidth", None),
            kwargs.pop("lw", None),
            rc.find("axes.linewidth", context=True),
        )
        spine_color = _not_none(edgecolor, all_color)
        if hasattr(ext, "spines"):
            for spine in ext.spines.values():
                if spine_color is not None and hasattr(spine, "set_edgecolor"):
                    spine.set_edgecolor(spine_color)
                if linewidth is not None and hasattr(spine, "set_linewidth"):
                    spine.set_linewidth(linewidth)
        if all_color is not None and hasattr(ext, "tick_params"):
            ext.tick_params(axis="both", which="both", colors=all_color)
            for key in ("t", "l", "r"):
                axis = getattr(ext, f"{key}axis", None)
                if axis is not None and key not in axis_colors:
                    axis.label.set_color(all_color)

        cycle = _not_none(
            kwargs.pop("cycle", None),
            rc.find("cycle", context=True),
            rc.find("axes.prop_cycle", context=True),
        )
        if cycle is not None:
            self.set_prop_cycle(constructor.Cycle(cycle))

        self._external_stale = True

    @shared._format_wrapper
    def format(self, **kwargs):
        """
        Format the container and delegate to external axes where appropriate.

        Handles UltraPlot formatting on the container (such as ``title``,
        ``abc``, and outer guides), rich ternary formatting on ``mpltern``
        axes (``tlabel``/``llabel``/``rlabel``, ``tlim``/``llim``/``rlim``,
        ``ternary_lim``/``ternary_min``/``ternary_max``, locators, formatters,
        per-axis colors, major/minor grids, ticks, ``facecolor``, and
        ``cycle``), and common Matplotlib setters on other external axes.

        Parameters
        ----------
        **kwargs
            Formatting parameters.
        """
        if self.figure is not None and getattr(self, "_format_layout_required", True):
            invalidate = getattr(self.figure, "_invalidate_layout", None)
            if invalidate is None:
                self.figure._layout_dirty = True
            else:
                invalidate()

        rc_kw, rc_mode = _pop_rc(kwargs)
        rc_kw = dict(rc_kw)
        has_rc_context = bool(rc_kw) or bool(getattr(rc, "_context", None))

        # Separate kwargs into container and external
        external_kwargs = {}
        container_kwargs = {}
        shrink = kwargs.pop("external_shrink_factor", None)
        if shrink is not None:
            self._external_shrink_factor = shrink
            self._sync_position_to_external()

        padding = kwargs.pop("external_padding", None)
        if padding is not None:
            self._external_padding = padding
            self._external_stale = True

        # Parameters that can be delegated to external axes
        delegatable = ["title", "xlabel", "ylabel", "xlim", "ylim"]
        is_mpltern = self._is_mpltern()

        with rc.context(rc_kw, mode=rc_mode):
            if is_mpltern and self._external_axes is not None:
                self._format_ternary(kwargs)
            elif self._external_axes is not None:
                facecolor = _not_none(
                    kwargs.pop("facecolor", None),
                    kwargs.pop("fc", None),
                    rc.find("axes.facecolor", context=True),
                )
                if facecolor is not None and hasattr(
                    self._external_axes.patch, "set_facecolor"
                ):
                    self._external_axes.patch.set_facecolor(facecolor)
                    self._external_stale = True
                cycle = _not_none(
                    kwargs.pop("cycle", None),
                    rc.find("cycle", context=True),
                    rc.find("axes.prop_cycle", context=True),
                )
                if cycle is not None:
                    self.set_prop_cycle(constructor.Cycle(cycle))

            for key, value in kwargs.items():
                if key in delegatable and self._external_axes is not None:
                    if key == "title" and is_mpltern:
                        container_kwargs[key] = value
                        continue
                    # Check if external axes has the method
                    method_name = f"set_{key}"
                    if hasattr(self._external_axes, method_name):
                        external_kwargs[key] = value
                    else:
                        container_kwargs[key] = value
                else:
                    container_kwargs[key] = value

            # Apply container formatting (for ultraplot-specific features)
            if container_kwargs or has_rc_context:
                prev_formatting = getattr(self, "_formatting_container", False)
                self._formatting_container = True
                try:
                    super().format(rc_mode=rc_mode, **container_kwargs)
                finally:
                    self._formatting_container = prev_formatting

            # Apply external axes formatting
            if external_kwargs and self._external_axes is not None:
                self._external_axes.set(**external_kwargs)
                self._external_stale = True

    def draw(self, renderer):
        """Override draw to render container (with abc/titles) and external axes."""
        # Draw external axes first - it may adjust its own position for labels
        if self._external_axes is not None:
            # Check if external axes is stale (needs redrawing)
            # This avoids redundant draws on external axes that haven't changed
            external_stale = getattr(self._external_axes, "stale", True)
            is_mpltern = self._external_axes.__class__.__module__.startswith("mpltern")

            # Only draw if external axes is stale or we haven't synced positions yet
            if external_stale or not self._position_synced or self._external_stale:
                # First, ensure external axes fits within container bounds
                # This prevents labels from overlapping with adjacent subplots
                self._ensure_external_fits_within_container(renderer)

                self._external_axes.draw(renderer)
                self._external_stale = False

                # Sync container position to external axes if needed
                # This ensures abc labels and titles are positioned correctly
                ext_pos = self._external_axes.get_position()

                # Quick check if position changed since last draw
                position_changed = False
                if self._last_external_position is None:
                    position_changed = True
                else:
                    last_pos = self._last_external_position
                    # Use a slightly larger tolerance to avoid excessive sync calls
                    if (
                        abs(ext_pos.x0 - last_pos.x0) > 0.001
                        or abs(ext_pos.y0 - last_pos.y0) > 0.001
                        or abs(ext_pos.width - last_pos.width) > 0.001
                        or abs(ext_pos.height - last_pos.height) > 0.001
                    ):
                        position_changed = True

                # Only update if position actually changed
                if position_changed:
                    if is_mpltern:
                        # Keep container position for mpltern to avoid shifting titles/abc.
                        self._last_external_position = ext_pos
                        self._position_synced = True
                    else:
                        container_pos = self.get_position()

                        # Check if container needs updating
                        if (
                            abs(container_pos.x0 - ext_pos.x0) > 0.001
                            or abs(container_pos.y0 - ext_pos.y0) > 0.001
                            or abs(container_pos.width - ext_pos.width) > 0.001
                            or abs(container_pos.height - ext_pos.height) > 0.001
                        ):
                            # Temporarily disable position sync to avoid recursion
                            self._syncing_position = True
                            self.set_position(ext_pos)
                            self._syncing_position = False

                        # Cache the current external position
                        self._last_external_position = ext_pos
                        self._position_synced = True

        # Draw the container (with abc labels, titles, etc.)
        super().draw(renderer)

    def stale_callback(self, *args, **kwargs):
        """Mark external axes as stale when container is marked stale."""
        # When container is marked stale, mark external axes as stale too
        if self._external_axes is not None:
            self._external_stale = True
        # Call parent stale callback if it exists
        if hasattr(super(), "stale_callback"):
            super().stale_callback(*args, **kwargs)

    def get_tightbbox(self, renderer, *args, **kwargs):
        """
        Override to return the container bbox for consistent layout positioning.

        By returning the container's bbox, we ensure the layout engine positions
        the container properly within the subplot grid, and we rely on our
        iterative shrinking to ensure the external axes fits within the container.
        """
        # Simply return the container's position bbox
        # This gives the layout engine a symmetric, predictable bbox to work with
        container_pos = self.get_position()
        container_bbox = container_pos.transformed(self.figure.transFigure)
        self._tight_bbox = container_bbox
        return container_bbox

    def __getattr__(self, name):
        """
        Delegate missing attributes to the external axes unless blocked.
        """
        if name in self._EXTERNAL_DELEGATE_BLOCKLIST:
            raise AttributeError(
                f"'{type(self).__name__}' object has no attribute '{name}'"
            )
        if self._external_axes is not None:
            return getattr(self._external_axes, name)
        raise AttributeError(
            f"'{type(self).__name__}' object has no attribute '{name}'"
        )

    def __dir__(self):
        """Include external axes attributes in dir() output."""
        attrs = set(super().__dir__())
        if self._external_axes is not None:
            attrs.update(dir(self._external_axes))
        return sorted(attrs)


def create_external_axes_container(external_axes_class, projection_name=None):
    """
    Factory function to create a container class for a specific external axes type.

    Parameters
    ----------
    external_axes_class : type
        The external axes class to wrap
    projection_name : str, optional
        The projection name to register with matplotlib

    Returns
    -------
    type
        A subclass of ExternalAxesContainer configured for the external axes class
    """

    class SpecificContainer(ExternalAxesContainer):
        """Container for {external_axes_class.__name__}"""

        def __init__(self, *args, **kwargs):
            # Pop external_axes_class and external_axes_kwargs if passed in kwargs
            # (they're passed from Figure._add_subplot)
            ext_class = kwargs.pop("external_axes_class", None)
            ext_kwargs = kwargs.pop("external_axes_kwargs", None)

            # Pop projection - it's already been handled and shouldn't be passed to parent
            kwargs.pop("projection", None)

            # Use the provided class or fall back to the factory default
            if ext_class is None:
                ext_class = external_axes_class
            if ext_kwargs is None:
                ext_kwargs = {}

            # Inject the external axes class
            kwargs["external_axes_class"] = ext_class
            kwargs["external_axes_kwargs"] = ext_kwargs
            super().__init__(*args, **kwargs)

    # Set proper name and module
    SpecificContainer.__name__ = f"{external_axes_class.__name__}Container"
    SpecificContainer.__qualname__ = f"{external_axes_class.__name__}Container"
    if projection_name:
        SpecificContainer.name = projection_name

    return SpecificContainer


# Register ExternalAxesContainer format parameters so Figure.format(),
# SubplotGrid.format(), uplt.subplot(), and uplt.subplots() route shared
# projection keys (such as rlabel, rlim, rlocator, rformatter, rgrid) cleanly
# to ternary/external containers instead of treating them as PolarAxes-only.
CartesianAxes._format_signatures[ExternalAxesContainer] = inspect.Signature(
    [
        inspect.Parameter(name, inspect.Parameter.KEYWORD_ONLY, default=None)
        for name in _EXTERNAL_FORMAT_SIGNATURE_PARAMS
    ]
)
