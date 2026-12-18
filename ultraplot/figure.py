#!/usr/bin/env python3
"""
The figure class used for all ultraplot figures.
"""

import copy
import functools
import inspect
import os
from contextlib import ExitStack
from typing import Callable, TypeVar, cast

try:
    from typing import Any, Iterable, List, Optional, Tuple, Union
except ImportError:
    from typing_extensions import Any, Iterable, List, Optional, Tuple, Union

import matplotlib.axes as maxes
import matplotlib.axis as maxis
import matplotlib.figure as mfigure
import matplotlib.layout_engine as mlayout_engine
import matplotlib.text as mtext
import matplotlib.transforms as mtransforms
import numpy as np

try:
    from typing import override
except:
    from typing_extensions import override

from . import axes as paxes
from .axes._formatting import (
    GENERIC_AXIS_FORMAT_KEYS,
    axis_format_requires_layout,
    pop_axis_format_kwargs,
)
from . import _sharing as psharing
from . import constructor
from . import gridspec as pgridspec
from . import legend as plegend
from ._config import _sync_external_rc, rc, rc_matplotlib
from .internals.projections import finalize_projection_kwargs
from .internals import (
    _alias_kwargs,
    _canonicalize_kwargs,
    _not_none,
    _pop_params,
    _pop_rc,
    _translate_loc,
    context,
    docstring,
    ic,  # noqa: F401
    labels,
    warnings,
)
from ._layout import _LayoutTransaction
from ._subplots import SubplotManager
from .utils import _Crawler, units

__all__ = [
    "Figure",
]

_F = TypeVar("_F", bound=Callable[..., Any])


def _any_not_none(*values):
    """Return whether at least one value is not ``None``."""
    return any(value is not None for value in values)


# Preset figure widths or sizes based on academic journal recommendations
# NOTE: Please feel free to add to this!
JOURNAL_SIZES = {
    "aaas1": "5.5cm",
    "aaas2": "12cm",
    "agu1": ("95mm", "115mm"),
    "agu2": ("190mm", "115mm"),
    "agu3": ("95mm", "230mm"),
    "agu4": ("190mm", "230mm"),
    "ams1": 3.2,
    "ams2": 4.5,
    "ams3": 5.5,
    "ams4": 6.5,
    "cop1": "8.3cm",
    "cop2": "12cm",
    "nat1": "89mm",
    "nat2": "183mm",
    "pnas1": "8.7cm",
    "pnas2": "11.4cm",
    "pnas3": "17.8cm",
}


# Figure docstring
_figure_docstring = """
refnum : int, optional
    The reference subplot number. The `refwidth`, `refheight`, and `refaspect`
    keyword args are applied to this subplot, and the aspect ratio is conserved
    for this subplot in the `~Figure.auto_layout`. The default is the first
    subplot created in the figure.
refaspect : float or 2-tuple of float, optional
    The reference subplot aspect ratio. If scalar, this indicates the width
    divided by height. If 2-tuple, this indicates the (width, height). Ignored
    if both `figwidth` *and* `figheight` or both `refwidth` *and* `refheight` were
    passed. The default value is ``1`` or the "data aspect ratio" if the latter
    is explicitly fixed (as with `~ultraplot.axes.PlotAxes.imshow` plots and
    `~ultraplot.axes.Axes.GeoAxes` projections; see :func:`~matplotlib.axes.Axes.set_aspect`).
refwidth, refheight : unit-spec, default: :rc:`subplots.refwidth`
    The width, height of the reference subplot.
    %(units.in)s
    Ignored if `figwidth`, `figheight`, or `figsize` was passed. If you
    specify just one, `refaspect` will be respected.
figwidth, figheight : unit-spec, optional
    The figure width and height. Default behavior is to use `refwidth`.
    %(units.in)s
    If you specify just one, `refaspect` will be respected.
figsize : 2-tuple, optional
    Tuple specifying the figure ``(width, height)``.
sharex, sharey, share \
: {0, False, 1, 'labels', 'labs', 2, 'limits', 'lims', 3, True, 4, 'all', 'auto'}, \
default: :rc:`subplots.share`
    The axis sharing "level" for the *x* axis, *y* axis, or both
    axes. Options are as follows:

    * ``0`` or ``False``: No axis sharing. This also sets the default `spanx`
      and `spany` values to ``False``.
    * ``1`` or ``'labels'`` or ``'labs'``: Only draw axis labels on the bottommost
      row or leftmost column of subplots. Tick labels still appear on every subplot.
    * ``2`` or ``'limits'`` or ``'lims'``: As above but force the axis limits, scales,
      and tick locations to be identical. Tick labels still appear on every subplot.
    * ``3`` or ``True``: As above but only show the tick labels on the bottommost
      row and leftmost column of subplots.
    * ``4`` or ``'all'``: As above but also share the axis limits, scales, and
      tick locations between subplots not in the same row or column.
    * ``'auto'``: Start from level ``3`` and only share axes that are compatible
      (for example, mixed cartesian and polar axes are kept unshared).

    Explicit sharing levels (``0`` to ``4`` and aliases) still force sharing
    attempts and can emit warnings for incompatible axes.
sharexlabels, shareylabels : bool, optional
    Override whether the x or y axis-title text (``xlabel`` or ``ylabel``) is
    shared. By default this is enabled by sharing levels 1 and above.
sharexlimits, shareylimits : bool, optional
    Override whether limits, scales, tick locations, and formatters are shared.
    By default this is enabled by sharing levels 2 and above.
sharexticklabels, shareyticklabels : bool, optional
    Override whether tick labels are suppressed on interior axes. By default
    this is enabled by sharing levels 3 and above.

spanx, spany, span : bool or {0, 1}, default: :rc:`subplots.span`
    Whether to use "spanning" axis labels for the *x* axis, *y* axis, or both
    axes. Default is ``False`` if `sharex`, `sharey`, or `share` are ``0`` or
    ``False``. When ``True``, a single, centered axis label is used for all axes
    with bottom and left edges in the same row or column. This can considerably
    redundancy in your figure. "Spanning" labels integrate with "shared" axes. For
    example, for a 3-row, 3-column figure, with ``sharey > 1`` and ``spany == True``,
    your figure will have 1 y axis label instead of 9 y axis labels.
alignx, aligny, align : bool or {0, 1}, default: :rc:`subplots.align`
    Whether to `"align" axis labels \
<https://matplotlib.org/stable/gallery/subplots_axes_and_figures/align_labels_demo.html>`__
    for the *x* axis, *y* axis, or both axes. Aligned labels always appear in the same
    row or column. This is ignored if `spanx`, `spany`, or `span` are ``True``.
%(gridspec.shared)s
%(gridspec.scalar)s
tight : bool, default: :rc`subplots.tight`
    Whether automatic calls to `~Figure.auto_layout` should include
    :ref:`tight layout adjustments <ug_tight>`. If you manually specified a spacing
    in the call to `~ultraplot.ui.subplots`, it will be used to override the tight
    layout spacing. For example, with ``left=1``, the left margin is set to 1
    em-width, while the remaining margin widths are calculated automatically.
%(gridspec.tight)s
journal : str, optional
    Select a journal preset for `figwidth` and, in some cases, `figheight`.
    The links below lead to publisher resources and manuscript templates.
    Check the journal's current figure requirements before submitting.

    .. _journal_table:

    ===========  ====================  \
===============================================================================
    Key          Size description      Organization
    ===========  ====================  \
===============================================================================
    ``'aaas1'``  1-column              \
`American Association for the Advancement of Science <aaas_>`_ (e.g. *Science*)
    ``'aaas2'``  2-column              ”
    ``'agu1'``   1-column              `American Geophysical Union <agu_>`_
    ``'agu2'``   2-column              ”
    ``'agu3'``   full height 1-column  ”
    ``'agu4'``   full height 2-column  ”
    ``'ams1'``   1-column              `American Meteorological Society <ams_>`_
    ``'ams2'``   small 2-column        ”
    ``'ams3'``   medium 2-column       ”
    ``'ams4'``   full 2-column         ”
    ``'cop1'``   1-column              \
`Copernicus Publications <cop_>`_ (e.g. *The Cryosphere*, *Geoscientific Model Development*)
    ``'cop2'``   2-column              ”
    ``'nat1'``   1-column              `Nature Research <nat_>`_
    ``'nat2'``   2-column              ”
    ``'pnas1'``  1-column              \
`Proceedings of the National Academy of Sciences <pnas_>`_
    ``'pnas2'``  2-column              ”
    ``'pnas3'``  landscape page        ”
    ===========  ====================  \
===============================================================================

    .. _aaas: \
https://www.overleaf.com/latex/templates/latex-template-for-science-family-journals/kjytmmfyxthd
    .. _agu: \
https://www.agu.org/-/media/Files/Publications/Author_Image_Guidance_Final.pdf
    .. _ams: \
https://www.ametsoc.org/ams/publications/author-information/figure-information-for-authors/figure-sizing/
    .. _cop: \
https://publications.copernicus.org/for_authors/manuscript_preparation.html#figurestables
    .. _nat: \
https://www.nature.com/nature/for-authors/formatting-guide
    .. _pnas: \
https://www.overleaf.com/latex/templates/template-for-preparing-your-research-report-submission-to-pnas-using-overleaf-2025/whbdryzwztnd
"""
docstring._snippet_manager["figure.figure"] = _figure_docstring


# Multiple subplots
_subplots_params_docstring = """
array : `ultraplot.gridspec.GridSpec` or array-like of int, optional
    The subplot grid specifier. If a :class:`~ultraplot.gridspec.GridSpec`, one subplot is
    drawn for each unique :class:`~ultraplot.gridspec.GridSpec` slot. If a 2D array of integers,
    one subplot is drawn for each unique integer in the array. Think of this array as
    a "picture" of the subplot grid -- for example, the array ``[[1, 1], [2, 3]]``
    creates one long subplot in the top row, two smaller subplots in the bottom row.
    Integers must range from 1 to the number of plots, and ``0`` indicates an
    empty space -- for example, ``[[1, 1, 1], [2, 0, 3]]`` creates one long subplot
    in the top row with two subplots in the bottom row separated by a space.
nrows, ncols : int, default: 1
    The number of rows and columns in the subplot grid. Ignored
    if `array` was passed. Use these arguments for simple subplot grids.
order : {'C', 'F'}, default: 'C'
    Whether subplots are numbered in row-major (``'C'``) or column-major (``'F'``)
    order. Analogous to `numpy.array` ordering. This controls the order that
    subplots appear in the `SubplotGrid` returned by this function, and the order
    of subplot a-b-c labels (see `~ultraplot.axes.Axes.format`).
%(axes.proj)s

    To use different projections for different subplots, you have
    two options:

    * Pass a *list* of projection specifications, one for each subplot.
      For example, ``uplt.subplots(ncols=2, projection=('cart', 'robin'))``.
    * Pass a *dictionary* of projection specifications, where the
      keys are integers or tuples of integers that indicate the projection
      to use for the corresponding subplot number(s). If a key is not
      provided, the default projection ``'cartesian'`` is used. For example,
      ``uplt.subplots(ncols=4, projection={2: 'cyl', (3, 4): 'stere'})`` creates
      a figure with a default Cartesian axes for the first subplot, a Mercator
      projection for the second subplot, and a Stereographic projection
      for the third and fourth subplots.

%(axes.proj_kw)s
    If dictionary of properties, applies globally. If list or dictionary of
    dictionaries, applies to specific subplots, as with `projection`. For example,
    ``uplt.subplots(ncols=2, projection='cyl', projection_kw=({'lon0': 0}, {'lon0': 180})``
    centers the projection in the left subplot on the prime meridian and in the
    right subplot on the international dateline.
%(axes.backend)s
    If string, applies to all subplots. If list or dict, applies to specific
    subplots, as with `projection`.
%(gridspec.shared)s
%(gridspec.vector)s
%(gridspec.tight)s
"""
docstring._snippet_manager["figure.subplots_params"] = _subplots_params_docstring


# Extra args docstring
_axes_params_docstring = """
**kwargs
    Passed to the ultraplot class `ultraplot.axes.CartesianAxes`, `ultraplot.axes.PolarAxes`,
    `ultraplot.axes.GeoAxes`, or `ultraplot.axes.ThreeAxes`. This can include keyword
    arguments for projection-specific ``format`` commands.
"""
docstring._snippet_manager["figure.axes_params"] = _axes_params_docstring


# Multiple subplots docstring
_subplots_docstring = """
Add an arbitrary grid of subplots to the figure.

Parameters
----------
%(figure.subplots_params)s

Other parameters
----------------
%(figure.figure)s
%(figure.axes_params)s

Returns
-------
axs : SubplotGrid
    The axes instances stored in a `SubplotGrid`.

See also
--------
ultraplot.ui.figure
ultraplot.ui.subplots
ultraplot.figure.Figure.subplot
ultraplot.figure.Figure.add_subplot
ultraplot.gridspec.SubplotGrid
ultraplot.axes.Axes
"""
docstring._snippet_manager["figure.subplots"] = _subplots_docstring


# Single subplot docstring
_subplot_docstring = """
Add a subplot axes to the figure.

Parameters
----------
*args : int, tuple, or `~matplotlib.gridspec.SubplotSpec`, optional
    The subplot location specifier. Your options are:

    * A single 3-digit integer argument specifying the number of rows,
      number of columns, and gridspec number (using row-major indexing).
    * Three positional arguments specifying the number of rows, number of
      columns, and gridspec number (int) or number range (2-tuple of int).
    * A `~matplotlib.gridspec.SubplotSpec` instance generated by indexing
      a ultraplot :class:`~ultraplot.gridspec.GridSpec`.

    For integer input, the implied geometry must be compatible with the implied
    geometry from previous calls -- for example, ``fig.add_subplot(331)`` followed
    by ``fig.add_subplot(132)`` is valid because the 1 row of the second input can
    be tiled into the 3 rows of the the first input, but ``fig.add_subplot(232)``
    will raise an error because 2 rows cannot be tiled into 3 rows. For
    `~matplotlib.gridspec.SubplotSpec` input, the `~matplotlig.gridspec.SubplotSpec`
    must be derived from the :class:`~ultraplot.gridspec.GridSpec` used in previous calls.

    These restrictions arise because we allocate a single,
    unique `~Figure.gridspec` for each figure.
number : int, optional
    The axes number used for a-b-c labeling. See `~ultraplot.axes.Axes.format` for
    details. By default this is incremented automatically based on the other subplots
    in the figure. Use e.g. ``number=None`` or ``number=False`` to ensure the subplot
    has no a-b-c label. Note the number corresponding to `a` is ``1``, not ``0``.
autoshare : bool, default: True
    Whether to automatically share the *x* and *y* axes with subplots spanning the
    same rows and columns based on the figure-wide `sharex` and `sharey` settings.
    This has no effect if :rcraw:`subplots.share` is ``False`` or if ``sharex=False``
    or ``sharey=False`` were passed to the figure.
%(axes.proj)s
%(axes.proj_kw)s
%(axes.backend)s

Other parameters
----------------
%(figure.axes_params)s

See also
--------
ultraplot.figure.Figure.add_axes
ultraplot.figure.Figure.subplots
ultraplot.figure.Figure.add_subplots
"""
docstring._snippet_manager["figure.subplot"] = _subplot_docstring


# Single axes
_axes_docstring = """
Add a non-subplot axes to the figure.

Parameters
----------
rect : 4-tuple of float
    The (left, bottom, width, height) dimensions of the axes in
    figure-relative coordinates.
%(axes.proj)s
%(axes.proj_kw)s
%(axes.backend)s

Other parameters
----------------
%(figure.axes_params)s

See also
--------
ultraplot.figure.Figure.subplot
ultraplot.figure.Figure.add_subplot
ultraplot.figure.Figure.subplots
ultraplot.figure.Figure.add_subplots
"""
docstring._snippet_manager["figure.axes"] = _axes_docstring


# Colorbar or legend panel docstring
_space_docstring = """
loc : str, optional
    The {name} location. Valid location keys are as follows.

%(axes.panel_loc)s

space : float or str, default: None
    The fixed space between the {name} and the subplot grid edge.
    %(units.em)s
    When the :ref:`tight layout algorithm <ug_tight>` is active for the figure,
    `space` is computed automatically (see `pad`). Otherwise, `space` is set to
    a suitable default.
pad : float or str, default: :rc:`subplots.innerpad` or :rc:`subplots.panelpad`
    The :ref:`tight layout padding <ug_tight>` between the {name} and the
    subplot grid. Default is :rcraw:`subplots.innerpad` for the first {name}
    and :rcraw:`subplots.panelpad` for subsequently "stacked" {name}s.
    %(units.em)s
row, rows
    Aliases for `span` for {name}s on the left or right side.
col, cols
    Aliases for `span` for {name}s on the top or bottom side.
span : int or 2-tuple of int, default: None
    Integer(s) indicating the span of the {name} across rows and columns of
    subplots. For example, ``fig.{name}(loc='b', col=1)`` draws a {name} beneath
    the leftmost column of subplots, and ``fig.{name}(loc='b', cols=(1, 2))``
    draws a {name} beneath the left two columns of subplots. By default
    the {name} will span every subplot row and column.
align : {{'center', 'top', 't', 'bottom', 'b', 'left', 'l', 'right', 'r'}}, optional
    For outer {name}s only. How to align the {name} against the
    subplot edge. The values ``'top'`` and ``'bottom'`` are valid for left and
    right {name}s and ``'left'`` and ``'right'`` are valid for top and bottom
    {name}s. The default is always ``'center'``.
"""
docstring._snippet_manager["figure.legend_space"] = _space_docstring.format(
    name="legend"
)  # noqa: E501
docstring._snippet_manager["figure.colorbar_space"] = _space_docstring.format(
    name="colorbar"
)  # noqa: E501


# Figure semantic legend helpers
_figure_semantic_legend_common_docstring = """
**legend_kwargs
    Placement and legend styling keywords forwarded to
    `~ultraplot.figure.Figure.legend` when ``add=True``. This includes figure legend
    placement keywords like ``loc=``, ``ref=``, ``ax=``, ``rows=``, ``cols=``, and
    ``span=``. Pass ``add=False`` to return ``(handles, labels)`` without drawing.
"""
docstring._snippet_manager["figure.semantic_legend_common"] = (
    _figure_semantic_legend_common_docstring
)

_figure_entrylegend_docstring = """
Build generic semantic legend entries and optionally add a figure legend.

Parameters
----------
entries
    Entry specifications as handles, style dictionaries, or ``(label, spec)``
    pairs.

Other parameters
----------------
%(figure.semantic_legend_common)s

Notes
-----
Handle generation currently reuses the semantic legend builder used by
`~ultraplot.axes.Axes.entrylegend`, then routes the final draw step through
`~ultraplot.figure.Figure.legend`.
"""
docstring._snippet_manager["figure.entrylegend"] = _figure_entrylegend_docstring

_figure_catlegend_docstring = """
Build categorical legend entries and optionally add a figure legend.

Parameters
----------
categories
    Category labels used to generate legend handles.

Other parameters
----------------
%(figure.semantic_legend_common)s

Notes
-----
Handle generation currently reuses the semantic legend builder used by
`~ultraplot.axes.Axes.catlegend`, then routes the final draw step through
`~ultraplot.figure.Figure.legend`.
"""
docstring._snippet_manager["figure.catlegend"] = _figure_catlegend_docstring

_figure_sizelegend_docstring = """
Build size legend entries and optionally add a figure legend.

Parameters
----------
levels
    Numeric levels used to generate marker-size entries.
values, vmin, vmax, smin, smax, area_size, absolute_size
    Optional scatter-style size scaling controls forwarded to
    `~ultraplot.axes.Axes.sizelegend`. When omitted, a compatible UltraPlot
    scatter artist can be used to infer the size scale automatically.

Other parameters
----------------
%(figure.semantic_legend_common)s

Notes
-----
Handle generation currently reuses the semantic legend builder used by
`~ultraplot.axes.Axes.sizelegend`, then routes the final draw step through
`~ultraplot.figure.Figure.legend`.

Pass ``labels=[...]`` or ``labels={level: label}`` to override the generated labels.
"""
docstring._snippet_manager["figure.sizelegend"] = _figure_sizelegend_docstring

_figure_numlegend_docstring = """
Build numeric-color legend entries and optionally add a figure legend.

Parameters
----------
levels
    Numeric levels or number of levels.

Other parameters
----------------
%(figure.semantic_legend_common)s

Notes
-----
Handle generation currently reuses the semantic legend builder used by
`~ultraplot.axes.Axes.numlegend`, then routes the final draw step through
`~ultraplot.figure.Figure.legend`.
"""
docstring._snippet_manager["figure.numlegend"] = _figure_numlegend_docstring

_figure_geolegend_docstring = """
Build geometry legend entries and optionally add a figure legend.

Parameters
----------
entries
    Geometry entries (mapping, ``(label, geometry)`` pairs, or geometries).
labels
    Optional labels for geometry sequences.

Other parameters
----------------
%(figure.semantic_legend_common)s

Notes
-----
Handle generation currently reuses the semantic legend builder used by
`~ultraplot.axes.Axes.geolegend`, then routes the final draw step through
`~ultraplot.figure.Figure.legend`.
"""
docstring._snippet_manager["figure.geolegend"] = _figure_geolegend_docstring


# Save docstring
_save_docstring = """
Save the figure.

Parameters
----------
path : path-like, optional
    The file path. User paths are expanded with `os.path.expanduser`.
**kwargs
    Passed to `~matplotlib.figure.Figure.savefig`

See also
--------
Figure.save
Figure.savefig
matplotlib.figure.Figure.savefig
"""
docstring._snippet_manager["figure.save"] = _save_docstring


def _get_journal_size(preset):
    """
    Return the width and height corresponding to the given preset.
    """
    value = JOURNAL_SIZES.get(preset, None)
    if value is None:
        raise ValueError(
            f"Unknown preset figure size specifier {preset!r}. "
            "Current options are: " + ", ".join(map(repr, JOURNAL_SIZES.keys()))
        )
    figwidth = figheight = None
    try:
        figwidth, figheight = value
    except (TypeError, ValueError):
        figwidth = value
    return figwidth, figheight


def _add_canvas_preprocessor(canvas, method, cache=False):
    """
    Return a pre-processer that can be used to override instance-level
    canvas draw() and print_figure() methods. This applies tight layout
    and aspect ratio-conserving adjustments and aligns labels. Required
    so canvas methods instantiate renderers with the correct dimensions.
    """

    # NOTE: Renderer must be (1) initialized with the correct figure size or
    # (2) changed inplace during draw, but vector graphic renderers *cannot*
    # be changed inplace. So options include (1) monkey patch
    # canvas.get_width_height, overriding figure.get_size_inches, and exploit
    # the FigureCanvasAgg.get_renderer() implementation (because FigureCanvasAgg
    # queries the bbox directly rather than using get_width_height() so requires
    # workaround), (2) override bbox and bbox_inches as *properties* (but these
    # are really complicated, dangerous, and result in unnecessary extra draws),
    # or (3) simply override canvas draw methods. Our choice is #3.
    def _needs_post_tight_layout(fig):
        """
        Return True if the figure should run a second tight-layout pass after draw.
        """
        if not getattr(fig, "_tight_active", False):
            return False
        for ax in fig._iter_axes(hidden=True, children=False):
            name = getattr(ax, "_name", None) or getattr(ax, "name", None)
            if name in ("polar",):
                return True
        return False

    def _canvas_preprocess(self, *args, **kwargs):
        fig = self.figure  # update even if not stale! needed after saves
        func = getattr(type(self), method)  # the original method

        # Bail out if we are already adjusting layout
        # NOTE: The _is_adjusting check necessary when inserting new
        # gridspec rows or columns with the qt backend.
        # NOTE: Return value for macosx _draw is the renderer, for qt draw is
        # nothing, and for print_figure is some figure object, but this block
        # has never been invoked when calling print_figure.
        if fig._is_adjusting:
            if method == "_draw":  # macosx backend
                return fig._get_renderer()
            else:
                return

        skip_autolayout = getattr(fig, "_skip_autolayout", False)
        layout_dirty = getattr(fig, "_layout_dirty", False)
        saving_frame_count = getattr(fig, "_saving_frame_count", 0)
        lock_tight_during_save = (
            getattr(self, "_is_saving", False)
            and saving_frame_count > 0
            and getattr(fig, "_tight_active", False)
        )
        if (
            method == "print_figure"
            and fig.stale
            and getattr(fig, "_layout_initialized", False)
            and not layout_dirty
            and not skip_autolayout
            and not lock_tight_during_save
        ):
            layout_dirty = True
        needs_layout = not getattr(fig, "_layout_initialized", False) or layout_dirty
        if (
            skip_autolayout
            and getattr(fig, "_layout_initialized", False)
            and not layout_dirty
        ):
            fig._skip_autolayout = False
            return func(self, *args, **kwargs)
        fig._skip_autolayout = False

        # Adjust layout
        # NOTE: The authorized_context is needed because some backends disable
        # constrained layout or tight layout before printing the figure.
        ctx1 = fig._context_adjusting(cache=cache)
        ctx2 = fig._context_authorized()  # skip backend set_constrained_layout()
        ctx3 = rc.context(fig._render_context)  # draw with figure-specific setting
        ctx4 = (
            _LayoutTransaction(
                fig,
                cache_ticks=not getattr(fig, "_disable_axis_tick_cache", False),
                cache_extents=not getattr(fig, "_disable_layout_extent_cache", False),
            )
            if needs_layout
            else context._empty_context()
        )
        with ctx1, ctx2, ctx3, ctx4:
            needs_post_layout = False
            if not fig._layout_initialized or layout_dirty:
                fig.auto_layout(tight=False if lock_tight_during_save else None)
                fig._layout_initialized = True
                fig._layout_dirty = False
                needs_post_layout = (
                    not lock_tight_during_save and _needs_post_tight_layout(fig)
                )
            selective = getattr(fig, "_selective_draw_manager", None)
            if (
                method != "print_figure"
                and selective is not None
                and not needs_layout
                and selective.draw_if_possible()
            ):
                return None

            def _draw_context():
                if method != "print_figure" and selective is not None:
                    return selective.full_draw_context()
                return context._empty_context()

            with _draw_context():
                result = func(self, *args, **kwargs)
            if needs_post_layout:
                fig.auto_layout()
                with _draw_context():
                    result = func(self, *args, **kwargs)
            if method == "print_figure" and getattr(self, "_is_saving", False):
                fig._saving_frame_count = saving_frame_count + 1
            elif not getattr(self, "_is_saving", False):
                fig._saving_frame_count = 0
            return result

    # Add preprocessor
    setattr(canvas, method, _canvas_preprocess.__get__(canvas))
    return canvas


def _clear_border_cache(func: _F) -> _F:
    """
    Decorator that clears the border cache after function execution.
    """

    @functools.wraps(func)
    def wrapper(self, *args, **kwargs):
        result = func(self, *args, **kwargs)
        if hasattr(self, "_cached_border_axes"):
            delattr(self, "_cached_border_axes")
        return result

    return cast(_F, wrapper)


class Figure(mfigure.Figure):
    """
    The `~matplotlib.figure.Figure` subclass used by ultraplot.
    """

    # Shared error and warning messages
    _share_message = (
        "Axis sharing level can be 0 or False (share nothing), "
        "1 or 'labels' or 'labs' (share axis labels), "
        "2 or 'limits' or 'lims' (share axis limits and axis labels), "
        "3 or True (share axis limits, axis labels, and tick labels), "
        "4 or 'all' (share axis labels and tick labels in the same gridspec "
        "rows and columns and share axis limits across all subplots), "
        "or 'auto' (start unshared and share only compatible axes)."
    )
    _space_message = (
        "To set the left, right, bottom, top, wspace, or hspace gridspec values, "
        "pass them as keyword arguments to uplt.figure() or uplt.subplots(). Please "
        "note they are now specified in physical units, with strings interpreted by "
        "uplt.units() and floats interpreted as font size-widths."
    )
    _tight_message = (
        "ultraplot uses its own tight layout algorithm that is activated by default. "
        "To disable it, set uplt.rc['subplots.tight'] to False or pass tight=False "
        "to uplt.subplots(). For details, see fig.auto_layout()."
    )
    _warn_interactive = True  # disabled after first warning

    def __repr__(self):
        opts = {}
        for attr in ("refaspect", "refwidth", "refheight", "figwidth", "figheight"):
            value = getattr(self, "_" + attr)
            if value is not None:
                opts[attr] = np.round(value, 2)
        geom = ""
        if self.gridspec:
            nrows, ncols = self.gridspec.get_geometry()
            geom = f"nrows={nrows}, ncols={ncols}, "
        opts = ", ".join(f"{key}={value!r}" for key, value in opts.items())
        return f"Figure({geom}{opts})"

    @docstring._obfuscate_kwargs
    @docstring._snippet_manager
    @_alias_kwargs("figure.init")
    def __init__(
        self,
        *,
        refnum=None,
        refaspect=None,
        refwidth=None,
        refheight=None,
        figwidth=None,
        figheight=None,
        journal=None,
        sharex=None,
        sharey=None,
        share=None,  # used for default spaces
        sharexlabels=None,
        shareylabels=None,
        sharexlimits=None,
        shareylimits=None,
        sharexticklabels=None,
        shareyticklabels=None,
        spanx=None,
        spany=None,
        span=None,
        alignx=None,
        aligny=None,
        align=None,
        left=None,
        right=None,
        top=None,
        bottom=None,
        wspace=None,
        hspace=None,
        space=None,
        tight=None,
        outerpad=None,
        innerpad=None,
        panelpad=None,
        wpad=None,
        hpad=None,
        pad=None,
        wequal=None,
        hequal=None,
        equal=None,
        wgroup=None,
        hgroup=None,
        group=None,
        **kwargs,
    ):
        """
        Parameters
        ----------
        %(figure.figure)s

        Other parameters
        ----------------
        %(figure.format)s
        **kwargs
            Passed to `matplotlib.figure.Figure`.

        See also
        --------
        Figure.format
        ultraplot.ui.figure
        ultraplot.ui.subplots
        matplotlib.figure.Figure
        """
        # NOTE: Keyword aliases (ref, aspect, axwidth, axheight, width, height) are
        # folded into their canonical names by the @_alias_kwargs decorator. Only
        # refnum keeps an explicit default, so an omitted or None value maps to 1.
        _sync_external_rc()
        refnum = _not_none(refnum, default=1)

        # Initialize sections
        figwidth, figheight = self._init_figure_size(
            refnum, refaspect, refwidth, refheight, figwidth, figheight, journal
        )
        self._init_gridspec_params(
            left=left,
            right=right,
            top=top,
            bottom=bottom,
            wspace=wspace,
            hspace=hspace,
            space=space,
            wequal=wequal,
            hequal=hequal,
            equal=equal,
            wgroup=wgroup,
            hgroup=hgroup,
            group=group,
            wpad=wpad,
            hpad=hpad,
            pad=pad,
            outerpad=outerpad,
            innerpad=innerpad,
            panelpad=panelpad,
        )
        self._init_tight_layout(tight, kwargs)
        self._init_sharing(
            sharex=sharex,
            sharey=sharey,
            share=share,
            sharexlabels=sharexlabels,
            shareylabels=shareylabels,
            sharexlimits=sharexlimits,
            shareylimits=shareylimits,
            sharexticklabels=sharexticklabels,
            shareyticklabels=shareyticklabels,
            spanx=spanx,
            spany=spany,
            span=span,
            alignx=alignx,
            aligny=aligny,
            align=align,
        )
        self._init_figure_state(figwidth, figheight, kwargs)

    def _init_figure_size(
        self, refnum, refaspect, refwidth, refheight, figwidth, figheight, journal
    ):
        """
        Resolve figure sizing from reference dimensions, journal presets,
        and explicit figure dimensions. Sets sizing attributes on self and
        returns the resolved (figwidth, figheight).
        """
        # NOTE: We cannot capture user-input 'figsize' here because it gets
        # automatically filled by the figure manager. See ui.figure().
        # NOTE: The figure size is adjusted according to these arguments by the
        # canvas preprocessor. Although in special case where both 'figwidth' and
        # 'figheight' were passed we update 'figsize' to limit side effects.
        messages = []
        if journal is not None:
            jwidth, jheight = _get_journal_size(journal)
            if jwidth is not None and figwidth is not None:
                messages.append(("journal", journal, "figwidth", figwidth))
            if jheight is not None and figheight is not None:
                messages.append(("journal", journal, "figheight", figheight))
            figwidth = _not_none(jwidth, figwidth)
            figheight = _not_none(jheight, figheight)
        if figwidth is not None and refwidth is not None:
            messages.append(("figwidth", figwidth, "refwidth", refwidth))
            refwidth = None
        if figheight is not None and refheight is not None:
            messages.append(("figheight", figheight, "refheight", refheight))
            refheight = None
        if (
            figwidth is None
            and figheight is None
            and refwidth is None
            and refheight is None
        ):
            refwidth = rc["subplots.refwidth"]  # always inches
        if np.iterable(refaspect):
            refaspect = refaspect[0] / refaspect[1]
        for key1, val1, key2, val2 in messages:
            warnings._warn_ultraplot(
                f"Got conflicting figure size arguments {key1}={val1!r} and "
                f"{key2}={val2!r}. Ignoring {key2!r}."
            )
        self._refnum = refnum
        self._refaspect = refaspect
        self._refaspect_default = 1  # updated for imshow and geographic plots
        self._refwidth = units(refwidth, "in")
        self._refheight = units(refheight, "in")
        self._figwidth = figwidth = units(figwidth, "in")
        self._figheight = figheight = units(figheight, "in")

        # Handle interactive backends
        backend = _not_none(rc.backend, "")
        backend = backend.lower()
        interactive = "nbagg" in backend or "ipympl" in backend
        if not interactive:
            pass
        elif figwidth is None or figheight is None:
            figsize = rc["figure.figsize"]  # modified by ultraplot
            self._figwidth = figwidth = _not_none(figwidth, figsize[0])
            self._figheight = figheight = _not_none(figheight, figsize[1])
            self._refwidth = self._refheight = None  # critical!
            if self._warn_interactive:
                Figure._warn_interactive = False  # set class attribute
                warnings._warn_ultraplot(
                    "Auto-sized ultraplot figures are not compatible with interactive "
                    "backends like '%matplotlib widget' and '%matplotlib notebook'. "
                    f"Reverting to the figure size ({figwidth}, {figheight}). To make "
                    "auto-sized figures, please consider using the non-interactive "
                    "(default) backend. This warning message is shown the first time "
                    "you create a figure without explicitly specifying the size."
                )
        return figwidth, figheight

    def _init_gridspec_params(self, **params):
        """
        Validate and store gridspec spacing parameters.
        """
        self._gridspec_params = params
        for key, value in tuple(params.items()):
            if not isinstance(value, str) and np.iterable(value) and len(value) > 1:
                raise ValueError(
                    f"Invalid gridspec parameter {key}={value!r}. Space parameters "
                    "passed to Figure() must be scalar. For vector spaces use "
                    "GridSpec() or pass space parameters to subplots()."
                )

    def _init_tight_layout(self, tight, kwargs):
        """
        Configure tight layout, suppressing native matplotlib layout engines.
        """
        pars = kwargs.pop("subplotpars", None)
        if pars is not None:
            warnings._warn_ultraplot(
                f"Ignoring subplotpars={pars!r}. " + self._space_message
            )
        if kwargs.pop("tight_layout", None):
            warnings._warn_ultraplot(
                "Ignoring tight_layout=True. " + self._tight_message
            )
        if kwargs.pop("constrained_layout", None):
            warnings._warn_ultraplot(
                "Ignoring constrained_layout=True. " + self._tight_message
            )
        if rc_matplotlib.get("figure.autolayout", False):
            warnings._warn_ultraplot(
                "Setting rc['figure.autolayout'] to False. " + self._tight_message
            )
        if rc_matplotlib.get("figure.constrained_layout.use", False):
            warnings._warn_ultraplot(
                "Setting rc['figure.constrained_layout.use'] to False. "
                + self._tight_message
            )
        try:
            rc_matplotlib["figure.autolayout"] = False
        except KeyError:
            pass
        try:
            rc_matplotlib["figure.constrained_layout.use"] = False
        except KeyError:
            pass
        self._tight_active = _not_none(tight, rc["subplots.tight"])

    @staticmethod
    def _normalize_share(value):
        """
        Normalize a share setting to an integer level and auto flag.
        """
        translate = {"labels": 1, "labs": 1, "limits": 2, "lims": 2, "all": 4}
        auto = isinstance(value, str) and value.lower() == "auto"
        if auto:
            return 3, True
        value = 3 if value is True else translate.get(value, value)
        if value not in range(5):
            raise ValueError(
                f"Invalid sharing value {value!r}. " + Figure._share_message
            )
        return int(value), False

    def _init_sharing(
        self,
        *,
        sharex,
        sharey,
        share,
        sharexlabels,
        shareylabels,
        sharexlimits,
        shareylimits,
        sharexticklabels,
        shareyticklabels,
        spanx,
        spany,
        span,
        alignx,
        aligny,
        align,
    ):
        """
        Resolve share, span, and align settings.
        """
        sharex = _not_none(sharex, share, rc["subplots.share"])
        sharey = _not_none(sharey, share, rc["subplots.share"])
        sharex, sharex_auto = self._normalize_share(sharex)
        sharey, sharey_auto = self._normalize_share(sharey)
        self._sharex = int(sharex)
        self._sharey = int(sharey)
        self._sharex_labels = bool(sharex > 0 if sharexlabels is None else sharexlabels)
        self._sharey_labels = bool(sharey > 0 if shareylabels is None else shareylabels)
        self._sharex_limits = bool(sharex > 1 if sharexlimits is None else sharexlimits)
        self._sharey_limits = bool(sharey > 1 if shareylimits is None else shareylimits)
        self._sharex_ticklabels = bool(
            sharex > 2 if sharexticklabels is None else sharexticklabels
        )
        self._sharey_ticklabels = bool(
            sharey > 2 if shareyticklabels is None else shareyticklabels
        )
        self._sync_axis_sharing_level("x")
        self._sync_axis_sharing_level("y")
        self._sharex_auto = bool(sharex_auto)
        self._sharey_auto = bool(sharey_auto)
        self._share_incompat_warned = False

        # Span and align settings
        spanx = _not_none(
            spanx,
            span,
            False if not self._sharex_labels else None,
            rc["subplots.span"],
        )
        spany = _not_none(
            spany,
            span,
            False if not self._sharey_labels else None,
            rc["subplots.span"],
        )
        if spanx and (alignx or align):
            warnings._warn_ultraplot('"alignx" has no effect when spanx=True.')
        if spany and (aligny or align):
            warnings._warn_ultraplot('"aligny" has no effect when spany=True.')
        self._spanx = bool(spanx)
        self._spany = bool(spany)
        alignx = _not_none(alignx, align, rc["subplots.align"])
        aligny = _not_none(aligny, align, rc["subplots.align"])
        self._alignx = bool(alignx)
        self._aligny = bool(aligny)

    def _init_figure_state(self, figwidth, figheight, kwargs):
        """
        Initialize internal state, call matplotlib's Figure.__init__,
        set up super labels, and apply initial formatting.
        """
        self._subplots = SubplotManager(self)
        self._panel_dict = {"left": [], "right": [], "bottom": [], "top": []}
        self._is_adjusting = False
        self._is_authorized = False
        self._layout_initialized = False
        self._layout_dirty = True
        self._skip_autolayout = False
        self._includepanels = None
        self._render_context = {}
        kwargs = _canonicalize_kwargs("figure.format", kwargs)
        rc_kw, rc_mode = _pop_rc(kwargs)
        kw_format = _pop_params(kwargs, self._format_signature)
        if figwidth is not None and figheight is not None:
            kwargs["figsize"] = (figwidth, figheight)
        with self._context_authorized():
            super().__init__(**kwargs)

        self._init_super_labels()

        # Apply initial formatting (ignores user-input rc_mode)
        self.format(rc_kw=rc_kw, rc_mode=1, skip_axes=True, **kw_format)

    def _init_super_labels(self):
        """
        Create the figure-level label artists and their style state.

        NOTE: Also called by `clear`, which discards every artist on the figure and
        sets ``_suptitle`` to None. The labels must be rebuilt there or the next
        ``format(suptitle=...)`` raises on the missing artist.
        """
        self._suptitle = self.text(0.5, 0.95, "", ha="center", va="bottom")
        self._supxlabel_dict = {}
        self._supylabel_dict = {}
        self._suplabel_dict = {"left": {}, "right": {}, "bottom": {}, "top": {}}
        self._share_label_groups = {"x": {}, "y": {}}
        self._subset_title_dict = {}
        self._suptitle_pad = rc["suptitle.pad"]
        d = self._suplabel_props = {}
        d["left"] = {"va": "center", "ha": "right"}
        d["right"] = {"va": "center", "ha": "left"}
        d["bottom"] = {"va": "top", "ha": "center"}
        d["top"] = {"va": "bottom", "ha": "center"}
        d = self._suplabel_pad = {}
        d["left"] = rc["leftlabel.pad"]
        d["right"] = rc["rightlabel.pad"]
        d["bottom"] = rc["bottomlabel.pad"]
        d["top"] = rc["toplabel.pad"]
        d = self._suplabel_shared_pad = {}
        d["left"] = rc["leftlabel.sharedpad"]
        d["right"] = rc["rightlabel.sharedpad"]
        d["bottom"] = rc["bottomlabel.sharedpad"]
        d["top"] = rc["toplabel.sharedpad"]

    def _invalidate_layout(self, *, reset=False):
        """Mark automatic layout stale, optionally discarding persistent state."""
        self._layout_dirty = True
        if reset:
            self._layout_initialized = False
            self.__dict__.pop("_layout_extent_store", None)

    @_clear_border_cache
    def clear(self, keep_observers=False):
        """
        Clear the figure, discarding all subplots, panels, and figure-level labels.

        Parameters
        ----------
        keep_observers : bool, default: False
            Whether to retain the figure's observers, e.g. a GUI widget tracking
            the axes.

        See also
        --------
        matplotlib.figure.Figure.clear
        """
        # Matplotlib removes every axes and artist, so the ultraplot state that
        # points at them is now dangling. Rebuild it rather than leaving the figure
        # handing out axes it no longer owns.
        super().clear(keep_observers=keep_observers)
        self._subplots.reset()
        self._panel_dict = {"left": [], "right": [], "bottom": [], "top": []}
        self._invalidate_layout(reset=True)
        self._init_super_labels()

    def _detach_shared_axes(
        self, ax, *, reset_tickers=False, restore_labels=False, uninvert=False
    ):
        """
        Detach an axes from shared-axis groups and clear dangling ``_sharex`` /
        ``_sharey`` links referencing it.
        """
        for which in ("x", "y"):
            shared_axes = getattr(ax, "_shared_axes", None)
            siblings = []
            if shared_axes is not None and which in shared_axes:
                grouper = shared_axes[which]
                siblings = [s for s in grouper.get_siblings(ax) if s is not ax]
                if siblings:
                    grouper.remove(ax)
                    ax_axis = getattr(ax, f"{which}axis", None)
                    surv_axis = getattr(siblings[0], f"{which}axis", None)
                    if ax_axis is not None and surv_axis is not None:
                        for name in ("major", "minor"):
                            ticker = getattr(surv_axis, name, None)
                            if ticker is not None:
                                if getattr(ticker.locator, "axis", None) is ax_axis:
                                    ticker.locator.set_axis(surv_axis)
                                if getattr(ticker.formatter, "axis", None) is ax_axis:
                                    ticker.formatter.set_axis(surv_axis)
                    if reset_tickers and ax_axis is not None:
                        for name in ("major", "minor"):
                            ticker = getattr(ax_axis, name, None)
                            new_ticker = maxis.Ticker()
                            if ticker is not None:
                                new_ticker.locator = copy.copy(ticker.locator)
                                new_ticker.formatter = copy.copy(ticker.formatter)
                                new_ticker.locator.set_axis(ax_axis)
                                new_ticker.formatter.set_axis(ax_axis)
                            setattr(ax_axis, name, new_ticker)
                    if uninvert:
                        is_inv = getattr(ax, f"{which}axis_inverted", None)
                        inv = getattr(ax, f"invert_{which}axis", None)
                        if (
                            callable(is_inv)
                            and callable(inv)
                            and is_inv()
                            and any(
                                callable(getattr(s, f"{which}axis_inverted", None))
                                and getattr(s, f"{which}axis_inverted")()
                                for s in siblings
                            )
                        ):
                            inv()
            replacement = siblings[0] if len(siblings) > 1 else None
            for other in list(self.axes):
                if other is ax:
                    continue
                if getattr(other, f"_share{which}", None) is ax:
                    setattr(
                        other,
                        f"_share{which}",
                        None if other is replacement else replacement,
                    )
                    if restore_labels:
                        if which == "x" and getattr(other, "xaxis", None) is not None:
                            other.xaxis.set_tick_params(which="both", labelbottom=True)
                        elif which == "y" and getattr(other, "yaxis", None) is not None:
                            other.yaxis.set_tick_params(which="both", labelleft=True)
            if hasattr(ax, f"_share{which}"):
                setattr(ax, f"_share{which}", None)

    @_clear_border_cache
    def delaxes(self, ax):
        """
        Remove an axes from the figure and clean up UltraPlot subplot/panel/sharing state.
        """
        # Drop from SubplotManager bookkeeping
        removed_keys = [
            num for num, item in self._subplots.subplot_dict.items() if item is ax
        ]
        for num in removed_keys:
            self._subplots.subplot_dict.pop(num, None)
        if self._refnum in removed_keys and self._subplots.subplot_dict:
            self._refnum = min(self._subplots.subplot_dict)

        # Drop from figure and parent panel lists
        for side_list in self._panel_dict.values():
            if ax in side_list:
                side_list.remove(ax)
        parent = getattr(ax, "_panel_parent", None)
        if parent is not None:
            for side_list in getattr(parent, "_panel_dict", {}).values():
                if ax in side_list:
                    side_list.remove(ax)

        self._detach_shared_axes(ax, restore_labels=True)
        result = super().delaxes(ax)
        self._invalidate_layout()
        return result

    def set_layout_engine(self, layout=None, **kwargs):
        """
        Delegate Matplotlib layout engine selection (e.g., ``'constrained'``,
        ``'tight'``, ``'none'``) and mark UltraPlot layout state dirty.
        """
        result = super().set_layout_engine(layout=layout, **kwargs)
        if not self._is_authorized:
            self._invalidate_layout()
        return result

    def _has_external_layout_engine(self):
        """Return whether an active Matplotlib layout engine is managing this figure."""
        engine = self.get_layout_engine()
        if engine is None:
            return False
        return not isinstance(engine, mlayout_engine.PlaceHolderLayoutEngine)

    def _apply_subplotpars_to_gridspec(self):
        """Sync Matplotlib ``subplotpars`` margins into UltraPlot's GridSpec."""
        gs = self.gridspec
        if gs is None or not isinstance(gs, pgridspec.GridSpec):
            return
        width, height = self.get_size_inches()
        if width <= 0 or height <= 0:
            return
        pars = self.subplotpars
        gs._left_default = max(0.0, pars.left * width)
        gs._right_default = max(0.0, (1.0 - pars.right) * width)
        gs._bottom_default = max(0.0, pars.bottom * height)
        gs._top_default = max(0.0, (1.0 - pars.top) * height)
        gs._left = None
        gs._right = None
        gs._bottom = None
        gs._top = None
        gs.update()

    def subplots_adjust(self, *args, **kwargs):
        result = super().subplots_adjust(*args, **kwargs)
        self._apply_subplotpars_to_gridspec()
        return result

    @override
    def draw(self, renderer):
        self._snap_axes_to_pixel_grid(renderer)
        # implement the tick sharing here
        # should be shareable --> either all cartesian or all geographic
        # but no mixing (panels can be mixed)
        # check which ticks are on for x or y and push the labels to the
        # outer most on a given column or row.
        # we can use get_border_axes for the outermost plots and then collect their outermost panels that are not colorbars
        self._share_ticklabels(axis="x")
        self._share_ticklabels(axis="y")
        self._apply_share_label_groups()
        super().draw(renderer)

    @override
    def draw_without_rendering(self):
        """
        Draw without output while preserving figure dpi state.
        """
        dpi = self.dpi
        try:
            return super().draw_without_rendering()
        finally:
            if self.dpi != dpi:
                mfigure.Figure.set_dpi(self, dpi)

    def _blit_manager(self, *artists, bbox=None):
        """
        Return a manager for efficient updates of changing artists.

        Parameters
        ----------
        *artists : `~matplotlib.artist.Artist`
            Artists that will change between updates.
        bbox : `~matplotlib.transforms.Bbox` or object with a ``bbox`` attribute, optional
            Region to cache and blit. By default, the union of the artists'
            axes bounding boxes is used.

        Returns
        -------
        `~ultraplot._animation._BlitManager`
            Manager that restores the cached static background and redraws only
            the supplied artists.
        """
        from ._animation import _BlitManager

        return _BlitManager(self.canvas, artists, bbox=bbox)

    def _is_auto_share_mode(self, which: str) -> bool:
        """Return whether a given axis uses auto-share mode."""
        if which not in ("x", "y"):
            return False
        return bool(getattr(self, f"_share{which}_auto", False))

    def _axis_unit_signature(self, ax, which: str):
        """Return a lightweight signature for axis unit/converter compatibility."""
        axis_obj = getattr(ax, f"{which}axis", None)
        if axis_obj is None:
            return None
        if hasattr(axis_obj, "get_converter"):
            converter = axis_obj.get_converter()
        else:
            converter = getattr(axis_obj, "converter", None)
        units = getattr(axis_obj, "units", None)
        if hasattr(axis_obj, "get_units"):
            units = axis_obj.get_units()
        if converter is None and units is None:
            return None
        if isinstance(units, (str, bytes)):
            unit_tag = units
        elif units is not None:
            unit_tag = type(units).__name__
        else:
            unit_tag = None
        converter_tag = type(converter).__name__ if converter is not None else None
        return (converter_tag, unit_tag)

    def _share_axes_compatible(self, ref, other, which: str):
        """Check whether two axes are compatible for sharing along one axis."""
        if ref is None or other is None:
            return False, "missing reference axis"
        if ref is other:
            return True, None
        if which not in ("x", "y"):
            return True, None

        # External container axes should only share with the same external class.
        ref_external = hasattr(ref, "has_external_axes") and ref.has_external_axes()
        other_external = (
            hasattr(other, "has_external_axes") and other.has_external_axes()
        )
        if ref_external or other_external:
            if not (ref_external and other_external):
                return False, "external and non-external axes cannot be shared"
            ref_ext = ref.get_external_axes()
            other_ext = other.get_external_axes()
            if type(ref_ext) is not type(other_ext):
                return False, "different external projection classes"

        # GeoAxes are only share-compatible with same rectilinear projection family.
        ref_geo = isinstance(ref, paxes.GeoAxes)
        other_geo = isinstance(other, paxes.GeoAxes)
        if ref_geo or other_geo:
            if not (ref_geo and other_geo):
                return False, "geo and non-geo axes cannot be shared"
            if not ref._is_rectilinear() or not other._is_rectilinear():
                return False, "non-rectilinear GeoAxes cannot be shared"
            if type(getattr(ref, "projection", None)) is not type(
                getattr(other, "projection", None)
            ):
                return False, "different Geo projection classes"

        astro_cls = paxes.get_astro_axes_class()
        ref_astro = astro_cls is not None and isinstance(ref, astro_cls)
        other_astro = astro_cls is not None and isinstance(other, astro_cls)
        if ref_astro or other_astro:
            if not (ref_astro and other_astro):
                return False, "astro and non-astro axes cannot be shared"
            if ref._share_coord_signature(which) != other._share_coord_signature(which):
                return False, "different Astro coordinate families"

        # Polar and non-polar should not share.
        ref_polar = isinstance(ref, paxes.PolarAxes)
        other_polar = isinstance(other, paxes.PolarAxes)
        if ref_polar != other_polar:
            return False, "polar and non-polar axes cannot be shared"

        # Non-geo external axes are generally Cartesian-like in UltraPlot.
        if (
            not ref_geo
            and not other_geo
            and not (ref_external or other_external)
            and not (ref_astro or other_astro)
        ):
            if not (
                isinstance(ref, paxes.CartesianAxes)
                and isinstance(other, paxes.CartesianAxes)
            ):
                return False, "different axis families"

        # Scale compatibility along the active axis.
        get_scale_ref = getattr(ref, f"get_{which}scale", None)
        get_scale_other = getattr(other, f"get_{which}scale", None)
        if callable(get_scale_ref) and callable(get_scale_other):
            if get_scale_ref() != get_scale_other():
                return False, "different axis scales"

        # Units/converters must match if both are established.
        uref = self._axis_unit_signature(ref, which)
        uother = self._axis_unit_signature(other, which)
        if uref != uother and (uref is not None or uother is not None):
            return False, "different axis unit domains"

        return True, None

    def _warn_incompatible_share(self, which: str, ref, other, reason: str) -> None:
        """Warn once per figure for explicit incompatible sharing."""
        if self._is_auto_share_mode(which):
            return
        if bool(self._share_incompat_warned):
            return
        self._share_incompat_warned = True
        warnings._warn_ultraplot(
            f"Skipping incompatible {which}-axis sharing for {type(ref).__name__} and {type(other).__name__}: {reason}."
        )

    def _partition_share_axes(self, axes, which: str):
        """Partition a candidate share list into compatible sub-groups."""
        groups = []
        for ax in axes:
            if ax is None:
                continue
            placed = False
            first_mismatch = None
            for group in groups:
                ok, reason = self._share_axes_compatible(group[0], ax, which)
                if ok:
                    group.append(ax)
                    placed = True
                    break
                if first_mismatch is None:
                    first_mismatch = (group[0], reason)
            if not placed:
                groups.append([ax])
                if first_mismatch is not None:
                    ref, reason = first_mismatch
                    self._warn_incompatible_share(which, ref, ax, reason)
        return groups

    def _iter_shared_groups(self, which: str, *, panels: bool = True):
        """Yield unique shared groups for one axis direction."""
        if which not in ("x", "y"):
            return
        get_grouper = f"get_shared_{which}_axes"
        seen = set()
        for ax in self._iter_axes(hidden=False, children=False, panels=panels):
            get_shared = getattr(ax, get_grouper, None)
            if not callable(get_shared):
                continue
            siblings = list(get_shared().get_siblings(ax))
            if len(siblings) < 2:
                continue
            key = frozenset(map(id, siblings))
            if key in seen:
                continue
            seen.add(key)
            yield siblings

    def _join_shared_group(self, which: str, ref, other) -> None:
        """Join an axis to a shared group and copy the shared axis state."""
        ref._shared_axes[which].join(ref, other)
        axis = getattr(other, f"{which}axis")
        ref_axis = getattr(ref, f"{which}axis")
        setattr(other, f"_share{which}", ref)
        axis.major = ref_axis.major
        axis.minor = ref_axis.minor
        if which == "x":
            lim = ref.get_xlim()
            other.set_xlim(*lim, emit=False, auto=ref.get_autoscalex_on())
        else:
            lim = ref.get_ylim()
            other.set_ylim(*lim, emit=False, auto=ref.get_autoscaley_on())
        axis._scale = ref_axis._scale

    def _refresh_auto_share(self, which: Optional[str] = None) -> None:
        """Recompute auto-sharing groups after local axis-state changes."""
        axes = list(self._iter_axes(hidden=False, children=True, panels=True))
        targets = ("x", "y") if which is None else (which,)
        for target in targets:
            if not self._is_auto_share_mode(target):
                continue
            for ax in axes:
                if hasattr(ax, "_unshare"):
                    ax._unshare(which=target)
            for ax in self._iter_axes(hidden=False, children=False, panels=False):
                if hasattr(ax, "_apply_auto_share"):
                    ax._apply_auto_share()
            self._autoscale_shared_limits(target)

    def _autoscale_shared_limits(self, which: str) -> None:
        """Recompute shared data limits for each compatible shared-axis group."""
        if which not in ("x", "y"):
            return

        if not getattr(self, f"_share{which}_limits"):
            return

        get_auto = f"get_autoscale{which}_on"
        for siblings in self._iter_shared_groups(which, panels=True):
            for sib in siblings:
                relim = getattr(sib, "relim", None)
                if callable(relim):
                    relim()

            ref = siblings[0]
            for sib in siblings:
                auto = getattr(sib, get_auto, None)
                if callable(auto) and auto():
                    ref = sib
                    break

            autoscale_view = getattr(ref, "autoscale_view", None)
            if callable(autoscale_view):
                autoscale_view(scalex=(which == "x"), scaley=(which == "y"))

    def _snap_axes_to_pixel_grid(self, renderer) -> None:
        """
        Snap visible axes bounds to the renderer pixel grid.
        """
        if not rc.find("subplots.pixelsnap", context=True):
            return

        width = getattr(renderer, "width", None)
        height = getattr(renderer, "height", None)
        if not width or not height:
            return

        width = float(width)
        height = float(height)
        if width <= 0 or height <= 0:
            return

        invw = 1.0 / width
        invh = 1.0 / height
        minw = invw
        minh = invh

        # Only snap main subplot axes. Guide/panel axes host legends/colorbars
        # that use their own fractional placement and can be over-constrained.
        for ax in self._iter_axes(hidden=False, children=False, panels=False):
            bbox = ax.get_position(original=False)
            old = np.array([bbox.x0, bbox.y0, bbox.x1, bbox.y1], dtype=float)
            new = np.array(
                [
                    round(old[0] * width) * invw,
                    round(old[1] * height) * invh,
                    round(old[2] * width) * invw,
                    round(old[3] * height) * invh,
                ],
                dtype=float,
            )

            if new[2] <= new[0]:
                new[2] = new[0] + minw
            if new[3] <= new[1]:
                new[3] = new[1] + minh

            if np.allclose(new, old, rtol=0.0, atol=1e-12):
                continue
            ax.set_position(
                [new[0], new[1], new[2] - new[0], new[3] - new[1]],
                which="both",
            )

    def _find_misaligned_spans(
        self, axes: List[paxes.Axes], *, tol: float = 1e-9
    ) -> List[Tuple[str, int, int, mtransforms.Bbox, mtransforms.Bbox, paxes.Axes]]:
        """
        Identify spanning axes whose actual position differs from their
        gridspec slot (e.g. because of an aspect constraint).

        Returns a list of ``(axis, start, stop, slot, pos, ref_ax)`` tuples
        where *axis* is ``'y'`` for row-spanning or ``'x'`` for column-spanning.
        """
        spans = []
        for ax in axes:
            try:
                ax.apply_aspect()
                ss = ax.get_subplotspec().get_topmost_subplotspec()
                row1, row2, col1, col2 = ss._get_rows_columns()
                slot = ss.get_position(self)
                pos = ax.get_position(original=False)
            except (AttributeError, TypeError):
                continue

            if row2 > row1 and (
                abs(pos.y0 - slot.y0) > tol
                or abs((pos.y0 + pos.height) - (slot.y0 + slot.height)) > tol
            ):
                spans.append(("y", row1, row2, slot, pos, ax))
            if col2 > col1 and (
                abs(pos.x0 - slot.x0) > tol
                or abs((pos.x0 + pos.width) - (slot.x0 + slot.width)) > tol
            ):
                spans.append(("x", col1, col2, slot, pos, ax))
        return spans

    def _remap_axes_to_span(
        self,
        axes: List[paxes.Axes],
        spans: List[
            Tuple[str, int, int, mtransforms.Bbox, mtransforms.Bbox, paxes.Axes]
        ],
        *,
        tol: float = 1e-9,
    ) -> None:
        """
        Remap sibling axes so they align with the actual bounds of
        spanning axes described by *spans*.  Siblings with their own
        fixed aspect are skipped since they have independent constraints.
        """
        for axis, start, stop, slot, pos, ref_ax in spans:
            slot0 = slot.y0 if axis == "y" else slot.x0
            slotsize = slot.height if axis == "y" else slot.width
            pos0 = pos.y0 if axis == "y" else pos.x0
            possize = pos.height if axis == "y" else pos.width
            if slotsize <= tol or possize <= tol:
                continue

            for ax in axes:
                if ax is ref_ax:
                    continue
                try:
                    if ax.get_aspect() != "auto":
                        continue
                    ss = ax.get_subplotspec().get_topmost_subplotspec()
                    row1, row2, col1, col2 = ss._get_rows_columns()
                    if axis == "y":
                        if row1 < start or row2 > stop:
                            continue
                    else:
                        if col1 < start or col2 > stop:
                            continue
                    old = ss.get_position(self)
                except (AttributeError, TypeError):
                    continue

                if axis == "y":
                    rel0 = (old.y0 - slot0) / slotsize
                    rel1 = (old.y0 + old.height - slot0) / slotsize
                    new0 = pos0 + rel0 * possize
                    new1 = pos0 + rel1 * possize
                    bounds = [old.x0, new0, old.width, new1 - new0]
                else:
                    rel0 = (old.x0 - slot0) / slotsize
                    rel1 = (old.x0 + old.width - slot0) / slotsize
                    new0 = pos0 + rel0 * possize
                    new1 = pos0 + rel1 * possize
                    bounds = [new0, old.y0, new1 - new0, old.height]
                ax.set_position(bounds, which="both")

    def _align_spanning_axes(self, *, tol: float = 1e-9) -> None:
        """
        Align sibling subplots to spanning axes whose actual position
        differs from their gridspec slot.

        When a subplot spans multiple rows or columns and is shrunk inside
        its slot (e.g. by a fixed aspect ratio), the adjacent subplots keep
        their full extent and visibly stick out.  This method detects the
        mismatch and remaps the sibling positions proportionally.
        """
        axes = list(self._iter_axes(hidden=False, children=False, panels=False))
        if not axes:
            return
        spans = self._find_misaligned_spans(axes, tol=tol)
        self._remap_axes_to_span(axes, spans, tol=tol)

    def _share_ticklabels(self, *, axis: str) -> None:
        """
        Tick label sharing is determined at the figure level. While
        each subplot controls the limits, we are dealing with the ticklabels
        here as the complexity is easier to deal with.
            axis: str 'x' or 'y', row or columns to update
        """
        if not self.stale:
            return

        outer_axes = self._get_border_axes()
        sides = ("top", "bottom") if axis == "x" else ("left", "right")

        # Group axes by row (for x) or column (for y)
        axes = list(self._iter_axes(panels=True, hidden=False))
        groups = self._group_axes_by_axis(axes, axis)

        # Process each group independently
        for _, group_axes in groups.items():
            # Singleton groups can still need border masking reapplied for
            # supported axes (e.g. GeoAxes split by guides), but unsupported
            # singleton groups like a single PolarAxes should not warn.
            main_axes = [
                axi for axi in group_axes if not getattr(axi, "_panel_side", None)
            ]
            supported = (paxes.CartesianAxes, paxes._CartopyAxes, paxes._BasemapAxes)
            astro_cls = paxes.get_astro_axes_class()
            if astro_cls is not None:
                supported = (*supported, astro_cls)
            supported_main_axes = any(isinstance(axi, supported) for axi in main_axes)
            if len(group_axes) < 2 and not supported_main_axes:
                continue
            if all(
                self._effective_share_level(axi, axis, sides) < 3 for axi in group_axes
            ):
                continue

            # Build baseline from MAIN axes only (exclude panels)
            baseline, skip_group = self._compute_baseline_tick_state(group_axes, axis)
            if skip_group:
                continue

            # Apply baseline to all axes in the group (including panels)
            for axi in group_axes:
                # Skip unshared AstroAxes so panels pointing at different sky
                # fields or pixel scales do not lose their coordinate labels.
                if (
                    astro_cls is not None
                    and isinstance(axi, astro_cls)
                    and not getattr(axi, "_panel_side", None)
                ):
                    is_shared = getattr(axi, f"_share{axis}", None) is not None or any(
                        getattr(other, f"_share{axis}", None) is axi
                        for other in axes
                        if other is not axi
                    )
                    if not is_shared:
                        continue

                # Respect figure border sides and panel opposite sides
                masked = self._apply_border_mask(axi, baseline, sides, outer_axes)

                # Determine sharing level for this axes
                if self._effective_share_level(axi, axis, sides) < 3:
                    continue

                # Apply to geo/cartesian appropriately
                axi._set_ticklabel_state(axis, masked)

        self.stale = True

    def _group_axes_by_axis(self, axes, axis: str):
        """
        Group axes by row (x) or column (y). Panels included; invalid subplotspec skipped.
        """
        from collections import defaultdict

        def _group_key(ax):
            ss = ax.get_subplotspec()
            return ss.rowspan.start if axis == "x" else ss.colspan.start

        groups = defaultdict(list)
        for axi in axes:
            try:
                key = _group_key(axi)
            except Exception:
                # If we can't get a subplotspec, skip grouping for this axes
                continue
            groups[key].append(axi)
        return groups

    def _compute_baseline_tick_state(self, group_axes, axis: str):
        """
        Build a baseline ticklabel visibility dict from MAIN axes (panels excluded).
        Returns (baseline_dict, skip_group: bool). Emits warnings when encountering
        unsupported or mixed subplot types.
        """
        baseline = {}
        subplot_types = set()
        unsupported_found = False
        sides = ("top", "bottom") if axis == "x" else ("left", "right")
        main_axes = [axi for axi in group_axes if not getattr(axi, "_panel_side", None)]
        if len(main_axes) < 2:
            supported = (paxes.CartesianAxes, paxes._CartopyAxes, paxes._BasemapAxes)
            astro_cls = paxes.get_astro_axes_class()
            if astro_cls is not None:
                supported = (*supported, astro_cls)
            supported = all(isinstance(axi, supported) for axi in main_axes)
            if not supported:
                return {}, True

        for axi in group_axes:
            # Only main axes "vote"
            if getattr(axi, "_panel_side", None):
                continue

            # Non-rectilinear GeoAxes should keep independent gridliner labels.
            if isinstance(axi, paxes.GeoAxes) and not axi._is_rectilinear():
                return {}, True

            # Supported axes types
            supported = (paxes.CartesianAxes, paxes._CartopyAxes, paxes._BasemapAxes)
            astro_cls = paxes.get_astro_axes_class()
            if astro_cls is not None:
                supported = (*supported, astro_cls)
            if not isinstance(axi, supported):
                warnings._warn_ultraplot(
                    f"Tick label sharing not implemented for {type(axi)} subplots."
                )
                unsupported_found = True
                break

            subplot_types.add(type(axi))

            # Collect label visibility state
            for key, value in axi._get_ticklabel_state(axis).items():
                if value:
                    baseline[key] = value

        if unsupported_found:
            return {}, True

        # We cannot mix types (yet) within a group
        if len(subplot_types) > 1:
            warnings._warn_ultraplot(
                "Tick label sharing not implemented for mixed subplot types."
            )
            return {}, True

        return baseline, False

    def _apply_border_mask(
        self, axi, baseline: dict, sides: tuple[str, str], outer_axes
    ):
        """
        Apply figure-border constraints and panel opposite-side suppression.
        """
        from .axes.cartesian import OPPOSITE_SIDE

        masked = baseline.copy()
        for side in sides:
            label = f"label{side}"

            # Only keep labels on true figure borders
            if axi not in outer_axes[side]:
                masked[label] = False

            # For panels, suppress labels on their opposite side
            if (
                getattr(axi, "_panel_side", None)
                and OPPOSITE_SIDE[axi._panel_side] == side
            ):
                masked[label] = False

        return masked

    def _effective_share_level(self, axi, axis: str, sides: tuple[str, str]) -> int:
        """
        Compute the effective share level for an axes, considering panel groups and
        adjacent panels. Fixes the original variable leak by checking any relevant side.
        """
        level = getattr(self, f"_share{axis}")
        ticklabels = getattr(self, f"_share{axis}_ticklabels")
        # If tick-label suppression is disabled, don't promote due to panels.
        if not ticklabels:
            return min(level, 2)

        # Panel group-level sharing
        if getattr(axi, f"_panel_share{axis}_group", None):
            return 3

        # Panel member sharing
        if getattr(axi, "_panel_side", None) and getattr(axi, f"_share{axis}", None):
            return 3

        # Adjacent panels on any relevant side. Ignore hidden filled panels
        # (e.g. those created for outer legends/colorbars via ``loc='r'``);
        # they do not participate in axis sharing and must not promote the
        # parent axes' tick-label sharing level (see issue #694).
        panel_dict = getattr(axi, "_panel_dict", {})
        for side in sides:
            side_panels = [
                p
                for p in (panel_dict.get(side) or [])
                if not getattr(p, "_panel_hidden", False)
                and getattr(p, "_panel_share", False)
            ]
            if side_panels and getattr(side_panels[0], f"_share{axis}", False):
                return 3

        return level

    def _context_adjusting(self, cache=True):
        """
        Prevent re-running auto layout steps due to draws triggered by figure
        resizes. Otherwise can get infinite loops.
        """
        kw = {"_is_adjusting": True}
        if not cache:
            kw["_cachedRenderer"] = None  # temporarily ignore it
        return context._state_context(self, **kw)

    def _context_authorized(self):
        """
        Prevent warning message when internally calling no-op methods. Otherwise
        emit warnings to help new users.
        """
        return context._state_context(self, _is_authorized=True)

    @staticmethod
    def _parse_backend(backend=None, basemap=None):
        """Delegate to SubplotManager."""
        return SubplotManager.parse_backend(backend, basemap)

    def _parse_proj(self, *args, **kwargs):
        """Delegate to SubplotManager."""
        return self._subplots.parse_proj(*args, **kwargs)

    def _wrap_external_projection(self, **kwargs):
        """Wrap non-ultraplot projection classes in an external container."""
        return finalize_projection_kwargs(self, kwargs)

    def _get_align_axes(self, side):
        """
        Return the main axes along the edge of the figure.

        For 'left'/'right': select one extreme axis per row (leftmost/rightmost).
        For 'top'/'bottom': select one extreme axis per column (topmost/bottommost).
        """
        axs = tuple(self._iter_subplots())
        if not axs:
            return []
        if side not in ("left", "right", "top", "bottom"):
            raise ValueError(f"Invalid side {side!r}.")
        from .utils import _get_subplot_layout

        grid = _get_subplot_layout(
            self.gridspec, list(self._iter_axes(panels=False, hidden=False))
        )[0]
        # From the @side we find the first non-zero
        # entry in each row or column and collect the axes
        if side == "left":
            options = grid
        elif side == "right":
            options = grid[:, ::-1]
        elif side == "top":
            options = grid.T
        else:  # bottom
            options = grid.T[:, ::-1]
        uids = set()
        for option in options:
            idx = np.where(option != None)[0]
            if idx.size > 0:
                first = idx.min()
                number = option[first].number
                uids.add(number)
        axs = []
        # Collect correct axes
        for axi in self._iter_axes():
            if axi.number in uids and axi not in axs:
                axs.append(axi)
        return axs

    def _get_border_axes(
        self, *, same_type=False, force_recalculate=False
    ) -> dict[str, list[paxes.Axes]]:
        """
        Identifies axes located on the outer boundaries of the GridSpec layout.

        Returns a dictionary with keys 'top', 'bottom', 'left', 'right', each
        containing a list of axes on that border.
        """

        if hasattr(self, "_cached_border_axes") and not force_recalculate:
            return self._cached_border_axes

        border_axes = dict(
            left=[],
            right=[],
            top=[],
            bottom=[],
        )
        gs = self.gridspec
        if gs is None:
            return border_axes

        all_axes = []
        for axi in self._iter_axes(panels=True):
            all_axes.append(axi)

        # Handle empty cases
        nrows, ncols = gs.nrows, gs.ncols
        if nrows == 0 or ncols == 0 or not all_axes:
            return border_axes
        # We cannot use the gridspec on the axes as it
        # is modified when a colorbar is added. Use self.gridspec
        # as a reference.
        # Reconstruct the grid based on axis locations. Note that
        # spanning axes will fit into one of the boxes. Check
        # this with unittest to see how empty axes are handles

        gs = self.axes[0].get_gridspec()
        shape = (gs.nrows_total, gs.ncols_total)
        grid = np.zeros(shape, dtype=object)
        grid.fill(None)
        grid_axis_type = np.zeros(shape, dtype=int)
        seen_axis_type = dict()
        ax_type_mapping = dict()
        for axi in self._iter_axes(panels=True, hidden=True):
            gs = axi.get_subplotspec()
            x, y = np.unravel_index(gs.num1, shape)
            span = gs._get_rows_columns()

            xleft, xright, yleft, yright = span
            xspan = xright - xleft + 1
            yspan = yright - yleft + 1
            number = axi.number
            axis_type = getattr(axi, "_ultraplot_axis_type", None)
            if axis_type is None:
                axis_type = type(axi)
                if isinstance(axi, (paxes.GeoAxes)):
                    axis_type = axi.projection
            if axis_type not in seen_axis_type:
                seen_axis_type[axis_type] = len(seen_axis_type)
            type_number = seen_axis_type[axis_type]
            ax_type_mapping[axi] = type_number
            if axi.get_visible():
                grid[x : x + xspan, y : y + yspan] = axi
            grid_axis_type[x : x + xspan, y : y + yspan] = type_number
        # We check for all axes is they are a border or not
        # Note we could also write the crawler in a way where
        # it find the borders by moving around in the grid, without spawning on each axis point. We may change
        # this in the future
        for axi in all_axes:
            axis_type = ax_type_mapping[axi]
            number = axi.number
            if axi.number is None:
                number = -axi._panel_parent.number
            crawler = _Crawler(
                ax=axi,
                grid=grid,
                target=number,
                axis_type=axis_type,
                grid_axis_type=grid_axis_type,
            )
            for direction, is_border in crawler.find_edges():
                if is_border and axi not in border_axes[direction]:
                    border_axes[direction].append(axi)
        self._cached_border_axes = border_axes
        return border_axes

    def _get_align_coord(self, side, axs, align="center", includepanels=False):
        """
        Return the figure coordinate for positioning spanning axis labels or super titles.

        Parameters
        ----------
        side : str
            Side of the figure ('top', 'bottom', 'left', 'right').
        axs : list
            List of axes to align across.
        align : str, default 'center'
            Horizontal alignment for x-axis positioning: 'left', 'center', or 'right'.
            For y-axis positioning, always centers regardless of this parameter.
        includepanels : bool, default False
            Whether to include panel axes in the alignment calculation.
        """
        # Get position in figure relative coordinates
        if not all(isinstance(ax, paxes.Axes) for ax in axs):
            raise RuntimeError("Axes must be ultraplot axes.")
        if not all(isinstance(ax, maxes.SubplotBase) for ax in axs):
            raise RuntimeError("Axes must be subplots.")
        s = "y" if side in ("left", "right") else "x"
        axs = [ax._panel_parent or ax for ax in axs]  # deflect to main axes
        if includepanels:  # include panel short axes?
            axs = [_ for ax in axs for _ in ax._iter_axes(panels=True, children=False)]
        ranges = np.array([ax._range_subplotspec(s) for ax in axs])
        min_, max_ = ranges[:, 0].min(), ranges[:, 1].max()
        ax_lo = axs[np.where(ranges[:, 0] == min_)[0][0]]
        ax_hi = axs[np.where(ranges[:, 1] == max_)[0][0]]
        box_lo = ax_lo.get_subplotspec().get_position(self)
        box_hi = ax_hi.get_subplotspec().get_position(self)
        if s == "x":
            # Calculate horizontal position based on alignment preference
            if align == "left":
                pos = box_lo.x0
            elif align == "right":
                pos = box_hi.x1
            else:  # 'center'
                pos = 0.5 * (box_lo.x0 + box_hi.x1)
        else:
            # For vertical positioning, always center between axes
            pos = 0.5 * (box_lo.y1 + box_hi.y0)  # 'lo' is actually on top of figure
        ax = axs[(np.argmin(ranges[:, 0]) + np.argmax(ranges[:, 1])) // 2]
        ax = ax._panel_parent or ax  # always use main subplot for spanning labels
        return pos, ax

    def _get_offset_coord(
        self,
        side,
        axs,
        renderer,
        *,
        pad=None,
        extra=None,
        include_subset_titles=True,
        exclude_spanning_axis_labels=False,
    ):
        """
        Return the figure coordinate for offsetting super labels and super titles.
        """
        s = "x" if side in ("left", "right") else "y"
        cs = []
        objs = tuple(
            _
            for ax in axs
            for _ in ax._iter_axes(panels=True, children=True, hidden=True)
        )  # noqa: E501
        objs = objs + (extra or ())  # e.g. top super labels
        for obj in objs:
            # Spanning axis labels reserve space with whitespace placeholders.
            # When aligning figure-level side labels, those placeholders must not
            # count as content; otherwise the side labels are incorrectly placed
            # outside the spanning label.
            label = None
            if exclude_spanning_axis_labels and isinstance(obj, paxes.Axes):
                axis = obj.yaxis if side in ("left", "right") else obj.xaxis
                label = axis.label
                visible = label.get_visible()
                if label.get_text() and not label.get_text().strip():
                    label.set_visible(False)
            if isinstance(obj, paxes.Axes):
                bbox = self._get_layout_axes_bbox(
                    obj,
                    renderer,
                    include_subset_titles=include_subset_titles,
                    use_cache=not exclude_spanning_axis_labels,
                )
            else:
                bbox = obj.get_tightbbox(renderer)  # cannot use cached bbox
            if label is not None:
                label.set_visible(visible)
            attr = s + "max" if side in ("top", "right") else s + "min"
            c = getattr(bbox, attr)
            c = (c, 0) if side in ("left", "right") else (0, c)
            c = self.transFigure.inverted().transform(c)
            c = c[0] if side in ("left", "right") else c[1]
            cs.append(c)
        width, height = self.get_size_inches()
        if pad is None:
            pad = self._suplabel_pad[side] / 72
            pad = pad / width if side in ("left", "right") else pad / height
        return min(cs) - pad if side in ("left", "bottom") else max(cs) + pad

    def _get_layout_axes_bbox(
        self,
        axes,
        renderer,
        *,
        include_subset_titles=True,
        use_cache=True,
    ):
        """Return an axes bbox using the active relative-outset store."""
        transaction = getattr(self, "_layout_transaction", None)
        store = transaction.extents if transaction is not None else None
        if store is not None:
            return store.get_tightbbox(
                axes,
                renderer,
                include_subset_titles=include_subset_titles,
                use_cache=use_cache,
            )
        try:
            return axes.get_tightbbox(
                renderer, include_subset_titles=include_subset_titles
            )
        except TypeError:
            return axes.get_tightbbox(renderer)

    def _get_layout_tightbbox(self, renderer):
        """
        Return the figure tight bbox while reusing relative axes outsets.

        This mirrors matplotlib's ``Figure.get_tightbbox`` but routes axes
        measurements through the active relative-outset store.
        """
        artists = [
            artist
            for artist in self.get_children()
            if (
                artist not in self.axes
                and artist.get_visible()
                and artist.get_in_layout()
            )
        ]
        bboxes = []
        fig_bbox = self.bbox
        for artist in artists:
            bbox = artist.get_tightbbox(renderer)
            if bbox is None:
                continue
            # Figure-level legends anchored outside the figure canvas (such as
            # seaborn.objects' transFigure legend at x=0.98) cannot be pulled
            # inside by expanding GridSpec margins; including them only injects
            # dead margin whitespace while leaving the legend clipped.
            if artist in self.legends and (
                bbox.x0 < fig_bbox.x0
                or bbox.x1 > fig_bbox.x1
                or bbox.y0 < fig_bbox.y0
                or bbox.y1 > fig_bbox.y1
            ):
                continue
            bboxes.append(bbox)

        for axes in self.axes:
            if not axes.get_visible():
                continue
            bbox = self._get_layout_axes_bbox(axes, renderer)
            if bbox is not None:
                bboxes.append(bbox)

        bboxes = [
            bbox
            for bbox in bboxes
            if (
                np.isfinite(bbox.width)
                and np.isfinite(bbox.height)
                and (bbox.width != 0 or bbox.height != 0)
            )
        ]
        if not bboxes:
            return self.bbox_inches
        bbox = mtransforms.Bbox.union(bboxes)
        return mtransforms.TransformedBbox(bbox, self.dpi_scale_trans.inverted())

    def _get_renderer(self):
        """
        Get a renderer at all costs. See matplotlib's tight_layout.py.
        """
        if hasattr(self, "_cached_render"):
            renderer = self._cachedRenderer
        else:
            canvas = self.canvas
            if canvas and hasattr(canvas, "get_renderer"):
                renderer = canvas.get_renderer()
            else:
                from matplotlib.backends.backend_agg import FigureCanvasAgg

                canvas = FigureCanvasAgg(self)
                renderer = canvas.get_renderer()
        return renderer

    @_clear_border_cache
    def _add_axes_panel(
        self,
        ax: "paxes.Axes",
        side: Optional[str] = None,
        span: Optional[Union[int, Tuple[int, int]]] = None,
        row: Optional[int] = None,
        col: Optional[int] = None,
        rows: Optional[Union[int, Tuple[int, int]]] = None,
        cols: Optional[Union[int, Tuple[int, int]]] = None,
        **kwargs,
    ) -> "paxes.Axes":
        """
        Add an axes panel.
        """
        # Interpret args
        # NOTE: Axis sharing not implemented for figure panels, 99% of the
        # time this is just used as construct for adding global colorbars and
        # legends, really not worth implementing axis sharing
        ax = ax._altx_parent or ax
        ax = ax._alty_parent or ax
        if not isinstance(ax, paxes.Axes):
            raise RuntimeError("Cannot add panels to non-ultraplot axes.")
        if not isinstance(ax, maxes.SubplotBase):
            raise RuntimeError("Cannot add panels to non-subplot axes.")
        orig = ax._panel_side
        if orig is None:
            pass
        elif side is None or side == orig:
            ax, side = ax._panel_parent, orig
        else:
            raise RuntimeError(f"Cannot add {side!r} panel to existing {orig!r} panel.")
        side = _translate_loc(side, "panel", default=_not_none(orig, "right"))

        # Add and setup the panel accounting for index changes
        # NOTE: Always put tick labels on the 'outside' and permit arbitrary
        # keyword arguments passed from the user.
        gs = self.gridspec
        if not gs:
            raise RuntimeError("The gridspec must be active.")
        kw = _pop_params(kwargs, gs._insert_panel_slot)

        # Validate and determine span override from span/row/col/rows/cols parameters
        span_override = None
        if side in ("left", "right"):
            # Vertical panels: should use rows parameter, not cols
            if _not_none(cols, col) is not None and _not_none(rows, row) is None:
                raise ValueError(
                    f"For {side!r} panels (vertical), use 'rows=' or 'row=' "
                    "to specify span, not 'cols=' or 'col='."
                )
            if span is not None and _not_none(rows, row) is None:
                warnings._warn_ultraplot(
                    f"For {side!r} panels (vertical), prefer 'rows=' over 'span=' "
                    "for clarity. Using 'span' as rows."
                )
            span_override = _not_none(rows, row, span)
        else:
            # Horizontal panels: should use cols parameter, not rows
            if _not_none(rows, row) is not None and _not_none(cols, col, span) is None:
                raise ValueError(
                    f"For {side!r} panels (horizontal), use 'cols=' or 'span=' "
                    "to specify span, not 'rows=' or 'row='."
                )
            span_override = _not_none(cols, col, span)

        # Pass span_override to gridspec if provided
        if span_override is not None:
            kw["span_override"] = span_override

        ss, share = gs._insert_panel_slot(side, ax, **kw)
        # Guard: GeoAxes with non-rectilinear projections cannot share with panels
        if isinstance(ax, paxes.GeoAxes) and not ax._is_rectilinear():
            if share:
                warnings._warn_ultraplot(
                    "Panel sharing disabled for non-rectilinear GeoAxes projections."
                )
            share = False
        kwargs["autoshare"] = False
        kwargs.setdefault("number", False)  # power users might number panels
        pax = self.add_subplot(ss, **kwargs)
        pax._panel_side = side
        pax._panel_share = share
        pax._panel_parent = ax
        ax._panel_dict[side].append(pax)
        ax._apply_auto_share()
        axis = pax.yaxis if side in ("left", "right") else pax.xaxis
        getattr(axis, "tick_" + side)()  # set tick and tick label position
        axis.set_label_position(side)  # set label position
        # Sync limits and formatters with parent when sharing to ensure consistent ticks
        # Copy limits for the shared axis
        # Note: for non-geo axes this is handled by auto sharing
        if share and isinstance(ax, paxes.GeoAxes):
            # Align with backend: for GeoAxes, use lon/lat degree formatters on panels.
            # Otherwise, copy the parent's axis formatters.
            fmt_key = "deglat" if side in ("left", "right") else "deglon"
            axis.set_major_formatter(constructor.Formatter(fmt_key))
            # Update limits
            axis._set_lim(
                *getattr(ax, f"get_{'y' if side in ('left','right') else 'x'}lim")(),
                auto=True,
            )
        filled = kw.get("filled", False)
        shared_state = None
        # Push main axes tick labels to the outside relative to the added panel
        # Skip this for filled panels (colorbars/legends)
        if not filled and share:
            shared_axis = "y" if side in ("left", "right") else "x"
            shared_state = ax._get_ticklabel_state(shared_axis)
            main_state = shared_state.copy()
            main_state[f"label{side}"] = False
            ax._set_ticklabel_state(shared_axis, main_state)

        # Panel labels: for non-sharing panels, keep labels on the outer edges of the
        # full stack. For shared panels, only propagate the panel-side labels where
        # the existing sharing logic expects them (top/right).
        astro_cls = paxes.get_astro_axes_class()
        is_custom_tick_axes = isinstance(ax, paxes.GeoAxes) or (
            astro_cls is not None and isinstance(ax, astro_cls)
        )
        if side == "top":
            if not share and not filled:
                if is_custom_tick_axes:
                    ax._set_ticklabel_state(
                        "x", {"labelbottom": True, "labeltop": False}
                    )
                else:
                    ax.xaxis.tick_bottom()
                    ax.xaxis.set_label_position("bottom")
                pax.xaxis.set_tick_params(
                    **{
                        pax._label_key("labeltop"): True,
                        pax._label_key("labelbottom"): False,
                    }
                )
            else:
                on = shared_state is not None and shared_state.get("labeltop", False)
                pax.xaxis.set_tick_params(
                    **{
                        pax._label_key("labeltop"): on,
                        pax._label_key("labelbottom"): False,
                    }
                )
        elif side == "right":
            if not share and not filled:
                if is_custom_tick_axes:
                    ax._set_ticklabel_state(
                        "y", {"labelleft": True, "labelright": False}
                    )
                else:
                    ax.yaxis.tick_left()
                    ax.yaxis.set_label_position("left")
                pax.yaxis.set_tick_params(
                    **{
                        pax._label_key("labelright"): True,
                        pax._label_key("labelleft"): False,
                    }
                )
            else:
                on = shared_state is not None and shared_state.get("labelright", False)
                pax.yaxis.set_tick_params(
                    **{
                        pax._label_key("labelright"): on,
                        pax._label_key("labelleft"): False,
                    }
                )
        return pax

    @_clear_border_cache
    def _add_figure_panel(
        self,
        side: Optional[str] = None,
        span: Optional[Union[int, Tuple[int, int]]] = None,
        row: Optional[int] = None,
        col: Optional[int] = None,
        rows: Optional[Union[int, Tuple[int, int]]] = None,
        cols: Optional[Union[int, Tuple[int, int]]] = None,
        **kwargs,
    ) -> "paxes.Axes":
        """
        Add a figure panel.
        """
        self._invalidate_layout()
        # Interpret args and enforce sensible keyword args
        side = _translate_loc(side, "panel", default="right")
        if side in ("left", "right"):
            for key, value in (("col", col), ("cols", cols)):
                if value is not None:
                    raise ValueError(f"Invalid keyword {key!r} for {side!r} panel.")
            span = _not_none(span=span, row=row, rows=rows)
        else:
            for key, value in (("row", row), ("rows", rows)):
                if value is not None:
                    raise ValueError(f"Invalid keyword {key!r} for {side!r} panel.")
            span = _not_none(span=span, col=col, cols=cols)

        # Add and setup panel
        # NOTE: This is only called internally by colorbar and legend so
        # do not need to pass aribtrary axes keyword arguments.
        gs = self.gridspec
        if not gs:
            raise RuntimeError("The gridspec must be active.")
        ss, _ = gs._insert_panel_slot(side, span, filled=True, **kwargs)
        pax = self.add_subplot(ss, autoshare=False, number=False)
        plist = self._panel_dict[side]
        plist.append(pax)
        pax._panel_side = side
        pax._panel_share = False
        pax._panel_parent = None
        return pax

    @_clear_border_cache
    def _add_subplot(self, *args, **kwargs):
        """Delegate to SubplotManager."""
        return self._subplots.add_subplot(*args, **kwargs)

    def _add_subplot_mpl(self, *args, **kwargs):
        """Dispatch subplot creation to matplotlib without manager recursion."""
        return super().add_subplot(*args, **kwargs)

    def _unshare_axes(self):

        for which in "xyz":
            self._toggle_axis_sharing(which=which, share=False)
        # Force setting extent
        # This is necessary to ensure that the axes are properly
        # aligned and we don't get weird scaling issues for
        #  geographic axes. This action is expensive for GeoAxes
        for ax in self.axes:
            if isinstance(ax, paxes.GeoAxes) and hasattr(ax, "set_global"):
                ax.set_global()

    def _axis_sharing_enabled(self, which):
        """Return whether any sharing component is enabled for an axis."""
        return any(
            getattr(self, f"_share{which}_{component}")
            for component in ("labels", "limits", "ticklabels")
        )

    @staticmethod
    def _normalize_axis_directions(axis):
        """Normalize a public x/y axis selector."""
        if axis in (None, "both", "xy", "yx"):
            return ("x", "y")
        if axis in ("x", "y"):
            return (axis,)
        raise ValueError(
            f"Invalid axis {axis!r}. Expected 'x', 'y', 'both', 'xy', or 'yx'."
        )

    def get_axis_sharing(self, axis=None):
        """
        Return the active axis-sharing state.

        Parameters
        ----------
        axis : {'x', 'y', 'both', 'xy', 'yx'}, optional
            Axis direction. Passing ``None`` or ``'both'`` returns states for
            both directions.

        Returns
        -------
        dict
            For one direction, a dictionary containing ``level``, ``labels``,
            ``limits``, ``ticklabels``, and ``auto``. For both directions, a
            dictionary mapping ``'x'`` and ``'y'`` to those state dictionaries.

        Notes
        -----
        ``labels`` refers to axis-title text (``xlabel`` and ``ylabel``), while
        ``ticklabels`` controls suppression of tick labels on interior axes.
        The component booleans are authoritative. ``level`` is the highest active
        legacy sharing level and may not fully describe non-cumulative overrides.

        See also
        --------
        Figure.set_axis_sharing
        """

        def _get(which):
            return {
                "level": getattr(self, f"_share{which}"),
                "labels": getattr(self, f"_share{which}_labels"),
                "limits": getattr(self, f"_share{which}_limits"),
                "ticklabels": getattr(self, f"_share{which}_ticklabels"),
                "auto": getattr(self, f"_share{which}_auto"),
            }

        directions = self._normalize_axis_directions(axis)
        states = {which: _get(which) for which in directions}
        return states[directions[0]] if len(directions) == 1 else states

    def set_axis_sharing(
        self,
        axis="both",
        *,
        level=None,
        labels=None,
        limits=None,
        ticklabels=None,
    ):
        """
        Set or restore axis-sharing components after figure creation.

        Parameters
        ----------
        axis : {'x', 'y', 'both', 'xy', 'yx'}, default: 'both'
            Axis direction to update.
        level : {0, False, 1, 'labels', 'labs', 2, 'limits', 'lims', 3, True, 4, 'all', 'auto'}, optional
            Apply a standard sharing preset. Individual component arguments
            override the corresponding part of the preset.
        labels : bool, optional
            Share axis-title text (``xlabel`` or ``ylabel``).
        limits : bool, optional
            Share limits, scales, tick locations, and formatters.
        ticklabels : bool, optional
            Suppress tick labels on interior axes.

        Notes
        -----
        Local or sparse ``format`` calls can reduce sharing in the affected
        direction. Use this method to deliberately restore it, for example
        ``fig.set_axis_sharing('x', level=3)``.

        See also
        --------
        Figure.get_axis_sharing
        Figure.format
        """
        if all(value is None for value in (level, labels, limits, ticklabels)):
            return
        directions = self._normalize_axis_directions(axis)
        normalized = auto = None
        if level is not None:
            normalized, auto = self._normalize_share(level)
        for which in directions:
            old_ticklabels = getattr(self, f"_share{which}_ticklabels")
            if normalized is not None:
                setattr(self, f"_share{which}", normalized)
                setattr(self, f"_share{which}_labels", normalized > 0)
                setattr(self, f"_share{which}_limits", normalized > 1)
                setattr(self, f"_share{which}_ticklabels", normalized > 2)
                setattr(self, f"_share{which}_auto", auto)
            else:
                setattr(self, f"_share{which}_auto", False)
            for component, value in (
                ("labels", labels),
                ("limits", limits),
                ("ticklabels", ticklabels),
            ):
                if value is not None:
                    setattr(self, f"_share{which}_{component}", bool(value))
            if not getattr(self, f"_share{which}_labels"):
                setattr(self, f"_span{which}", False)
                self._clear_share_label_groups(target=which)
            self._sync_axis_sharing_level(which)
            self._rebuild_axis_sharing(which)
            if old_ticklabels and not getattr(self, f"_share{which}_ticklabels"):
                self._restore_axis_ticklabels(which)
        self._invalidate_layout()

    def _sync_axis_sharing_level(self, which):
        """Synchronize the legacy level with the active sharing components."""
        previous = getattr(self, f"_share{which}")
        labels = getattr(self, f"_share{which}_labels")
        limits = getattr(self, f"_share{which}_limits")
        ticklabels = getattr(self, f"_share{which}_ticklabels")
        level = max(1 if labels else 0, 2 if limits else 0, 3 if ticklabels else 0)
        if previous == 4 and limits:
            level = 4
        setattr(self, f"_share{which}", level)

    def _update_axis_sharing_for_format(
        self, which, *, labels=False, limits=False, ticklabels=False
    ):
        """Disable sharing components contradicted by local format values."""
        if labels:
            setattr(self, f"_share{which}_labels", False)
            setattr(self, f"_span{which}", False)
            self._clear_share_label_groups(target=which)
        if limits or ticklabels:
            restore_ticklabels = getattr(self, f"_share{which}_ticklabels")
            setattr(self, f"_share{which}_ticklabels", False)
        if limits:
            setattr(self, f"_share{which}_limits", False)
        if labels or limits or ticklabels:
            self._sync_axis_sharing_level(which)
        if limits:
            self._rebuild_axis_sharing(which)
        if (limits or ticklabels) and restore_ticklabels:
            self._restore_axis_ticklabels(which)

    def _restore_axis_ticklabels(self, which):
        """Restore labels hidden only by subplot tick-label sharing."""
        sides = ("bottom", "top") if which == "x" else ("left", "right")
        astro_cls = paxes.get_astro_axes_class()
        for ax in self._iter_axes(hidden=False, children=False, panels=False):
            is_custom_tick_axes = isinstance(ax, paxes.GeoAxes) or (
                astro_cls is not None and isinstance(ax, astro_cls)
            )
            state_getter = getattr(ax, "_get_axis_style_state", None)
            state = state_getter(which) if state_getter is not None else {}
            loc = state.get("ticklabelloc")
            if is_custom_tick_axes:
                if loc is None:
                    current = ax._get_ticklabel_state(which)
                    visibility = {
                        f"label{side}": bool(
                            current.get(f"label{side}", False) or side == sides[0]
                        )
                        for side in sides
                    }
                else:
                    aliases = {side[0]: side for side in sides}
                    if isinstance(loc, str):
                        loc = loc.lower()
                        if loc in ("none", "neither"):
                            active = ()
                        elif loc == "both":
                            active = sides
                        else:
                            active = (aliases.get(loc, loc),)
                    else:
                        active = tuple(loc)
                    visibility = {f"label{side}": side in active for side in sides}
                ax._set_ticklabel_state(which, visibility)
                continue
            axis = getattr(ax, f"{which}axis", None)
            if axis is None or not hasattr(axis, "get_tick_params"):
                continue
            # Matplotlib <= 3.9 reports x-axis tick parameters using the
            # generic ``left``/``right`` names, while newer versions use
            # ``bottom``/``top``. Use the same compatibility mapping as the
            # sharing code both to inspect the tick side and to restore its
            # corresponding label side.
            labels = tuple(ax._label_key(f"label{side}") for side in sides)
            tick_sides = tuple(label.removeprefix("label") for label in labels)
            params = axis.get_tick_params()
            if loc is None:
                visibility = {
                    label: bool(
                        params.get(label, False) or params.get(tick_side, False)
                    )
                    for tick_side, label in zip(tick_sides, labels)
                }
            else:
                aliases = {side[0]: side for side in sides}
                if isinstance(loc, str):
                    loc = loc.lower()
                    if loc in ("none", "neither"):
                        active = ()
                    elif loc == "both":
                        active = sides
                    else:
                        active = (aliases.get(loc, loc),)
                else:
                    active = tuple(loc)
                visibility = {
                    label: side in active for side, label in zip(sides, labels)
                }
            axis.set_tick_params(which="both", **visibility)

    def _rebuild_axis_sharing(self, which):
        """Rebuild axis relationships from the orthogonal sharing flags."""
        psharing.rebuild_axis_sharing(self, which)

    def _toggle_axis_sharing(
        self,
        *,
        which="y",
        share=True,
        panels=False,
        children=False,
        hidden=False,
    ):
        """
        Share or unshare axes in the figure along a given direction.

        Parameters:
        - which: 'x', 'y', 'z', or 'view'.
        - share: int indicating the levels (see above)
        - panels: Whether to include panel axes.
        - children: Whether to include child axes.
        - hidden: Whether to include hidden axes.
        """
        if which not in ("x", "y", "z", "view"):
            warnings._warn_ultraplot(
                f"Attempting to (un)share {which=}. Options are ('x', 'y', 'z', 'view')"
            )
            return
        axes = list(self._iter_axes(hidden=hidden, children=children, panels=panels))

        if which in ("x", "y"):
            share, _ = self._normalize_share(share)
        if which == "x":
            self._sharex = share
        elif which == "y":
            self._sharey = share
        if which in ("x", "y"):
            setattr(self, f"_share{which}_labels", bool(share > 0))
            setattr(self, f"_share{which}_limits", bool(share > 1))
            setattr(self, f"_share{which}_ticklabels", bool(share > 2))

        # Unshare first if needed
        if share == 0:
            for ax in axes:
                ax._unshare(which=which)
            return

        # Grouping logic based on GridSpec
        def get_key(ax):
            ss = ax.get_subplotspec()
            if which == "x":
                return ss.rowspan.start  # same row
            elif which == "y":
                return ss.colspan.start  # same col

        # Create groups of axes that should share
        groups = {}
        for ax in axes:
            key = get_key(ax)
            groups.setdefault(key, []).append(ax)

        # Re-join axes per compatible subgroup
        for raw_group in groups.values():
            if which in ("x", "y"):
                subgroups = self._partition_share_axes(raw_group, which)
            else:
                subgroups = [raw_group]
            for group in subgroups:
                if not group:
                    continue
                ref = group[0]
                for other in group[1:]:
                    if which in ("x", "y"):
                        self._join_shared_group(which, ref, other)
                    else:
                        ref._shared_axes[which].join(ref, other)

    def _add_subplots(self, *args, **kwargs):
        """Delegate to SubplotManager."""
        return self._subplots.add_subplots(*args, **kwargs)

    def _align_axis_label(self, x):
        """
        Align *x* and *y* axis labels in the perpendicular and parallel directions.
        """
        # NOTE: Always use 'align' if 'span' is True to get correct offset
        # NOTE: Must trigger axis sharing here so that super label alignment
        # with tight=False is valid. Kind of kludgey but oh well.
        seen = set()
        span = getattr(self, "_span" + x)
        align = getattr(self, "_align" + x)
        for ax in self._iter_subplots():
            if getattr(ax, "_colorbar_isolated", False):
                continue
            if isinstance(ax, paxes.CartesianAxes):
                ax._apply_axis_sharing()  # always!
            else:
                continue
            pos = getattr(ax, x + "axis").get_label_position()
            if ax in seen or pos not in ("bottom", "left"):
                continue  # already aligned or cannot align
            axs = ax._get_span_axes(pos, panels=False)  # returns panel or main axes
            if self._has_share_label_groups(x) and any(
                self._is_share_label_group_member(axi, x) for axi in axs
            ):
                continue  # explicit label groups override default spanning
            if any(getattr(ax, "_share" + x) for ax in axs):
                continue  # nothing to align or axes have parents
            seen.update(axs)
            if span or align:
                if hasattr(self, "_align_label_groups"):
                    group = self._align_label_groups[x]
                else:
                    group = getattr(self, "_align_" + x + "label_grp", None)
                if group is not None:  # fail silently to avoid fragile API changes
                    for ax in axs[1:]:
                        group.join(axs[0], ax)  # add to grouper
            if span:
                self._update_axis_label(pos, axs)

        # Apply explicit label-sharing groups for this axis
        self._apply_share_label_groups(axis=x)

    def _register_share_label_group(self, axes, *, target, source=None):
        """
        Register an explicit label-sharing group for a subset of axes.
        """
        if not axes:
            return
        axes = list(axes)
        axes = [ax for ax in axes if ax is not None and ax.figure is self]
        if len(axes) < 2:
            return

        # Preserve order while de-duplicating
        seen = set()
        unique = []
        for ax in axes:
            ax_id = id(ax)
            if ax_id in seen:
                continue
            seen.add(ax_id)
            unique.append(ax)
        axes = unique
        if len(axes) < 2:
            return

        # Split by label side if mixed
        axes_by_side = {}
        if target == "x":
            for ax in axes:
                axes_by_side.setdefault(ax.xaxis.get_label_position(), []).append(ax)
        else:
            for ax in axes:
                axes_by_side.setdefault(ax.yaxis.get_label_position(), []).append(ax)
        if len(axes_by_side) > 1:
            for side, side_axes in axes_by_side.items():
                side_source = source if source in side_axes else None
                self._register_share_label_group_for_side(
                    side_axes, target=target, side=side, source=side_source
                )
            return

        side, side_axes = next(iter(axes_by_side.items()))
        self._register_share_label_group_for_side(
            side_axes, target=target, side=side, source=source
        )

    def _register_share_label_group_for_side(self, axes, *, target, side, source=None):
        """
        Register a single label-sharing group for a given label side.
        """
        if not axes:
            return
        axes = [ax for ax in axes if ax is not None and ax.figure is self]
        if len(axes) < 2:
            return

        # Prefer label text from the source axes if available
        label = None
        if source in axes:
            candidate = getattr(source, f"{target}axis").label
            if candidate.get_text().strip():
                label = candidate
        if label is None:
            for ax in axes:
                candidate = getattr(ax, f"{target}axis").label
                if candidate.get_text().strip():
                    label = candidate
                    break

        text = label.get_text() if label else ""
        props = None
        if label is not None:
            props = {
                "color": label.get_color(),
                "fontproperties": label.get_font_properties(),
                "rotation": label.get_rotation(),
                "rotation_mode": label.get_rotation_mode(),
                "ha": label.get_ha(),
                "va": label.get_va(),
            }

        group_key = tuple(sorted(id(ax) for ax in axes))
        groups = self._share_label_groups[target]
        group = groups.get(group_key)
        if group is None:
            groups[group_key] = {
                "axes": axes,
                "side": side,
                "text": text if text.strip() else "",
                "props": props,
            }
        else:
            group["axes"] = axes
            group["side"] = side
            if text.strip():
                group["text"] = text
                group["props"] = props

    def _is_share_label_group_member(self, ax, axis):
        """
        Return True if the axes belongs to any explicit label-sharing group.
        """
        groups = self._share_label_groups.get(axis, {})
        return any(ax in group["axes"] for group in groups.values())

    def _has_share_label_groups(self, axis):
        """
        Return True if there are any explicit label-sharing groups for an axis.
        """
        return bool(self._share_label_groups.get(axis, {}))

    def _clear_share_label_groups(self, axes=None, *, target=None):
        """
        Clear explicit label-sharing groups, optionally filtered by axes.
        """
        targets = ("x", "y") if target is None else (target,)
        for axis in targets:
            groups = self._share_label_groups.get(axis, {})
            if axes is None:
                groups.clear()
                continue
            axes_set = {ax for ax in axes if ax is not None}
            for key in list(groups):
                if any(ax in axes_set for ax in groups[key]["axes"]):
                    del groups[key]
            # Clear any existing spanning labels tied to these axes
            if axis == "x":
                for ax in axes_set:
                    if ax in self._supxlabel_dict:
                        self._supxlabel_dict[ax].set_text("")
            else:
                for ax in axes_set:
                    if ax in self._supylabel_dict:
                        self._supylabel_dict[ax].set_text("")

    def _apply_share_label_groups(self, axis=None):
        """
        Apply explicit label-sharing groups, overriding default label sharing.
        """

        def _order_axes_for_side(axs, side):
            if side in ("bottom", "top"):
                key = (
                    (lambda ax: ax._range_subplotspec("y")[1])
                    if side == "bottom"
                    else (lambda ax: ax._range_subplotspec("y")[0])
                )
                reverse = side == "bottom"
            else:
                key = (
                    (lambda ax: ax._range_subplotspec("x")[1])
                    if side == "right"
                    else (lambda ax: ax._range_subplotspec("x")[0])
                )
                reverse = side == "right"
            try:
                return sorted(axs, key=key, reverse=reverse)
            except Exception:
                return list(axs)

        axes = (axis,) if axis in ("x", "y") else ("x", "y")
        for target in axes:
            groups = self._share_label_groups.get(target, {})
            for group in groups.values():
                axs = [
                    ax for ax in group["axes"] if ax.figure is self and ax.get_visible()
                ]
                if len(axs) < 2:
                    continue

                side = group["side"]
                ordered_axs = _order_axes_for_side(axs, side)

                # Refresh label text from any axis with non-empty text
                label = None
                for ax in ordered_axs:
                    candidate = getattr(ax, f"{target}axis").label
                    if candidate.get_text().strip():
                        label = candidate
                        break
                text = group["text"]
                props = group["props"]
                if label is not None:
                    text = label.get_text()
                    props = {
                        "color": label.get_color(),
                        "fontproperties": label.get_font_properties(),
                        "rotation": label.get_rotation(),
                        "rotation_mode": label.get_rotation_mode(),
                        "ha": label.get_ha(),
                        "va": label.get_va(),
                    }
                    group["text"] = text
                    group["props"] = props

                if not text:
                    continue

                try:
                    _, ax = self._get_align_coord(
                        side, ordered_axs, includepanels=self._includepanels
                    )
                except Exception:
                    continue
                axlab = getattr(ax, f"{target}axis").label
                axlab.set_text(text)
                if props is not None:
                    axlab.set_color(props["color"])
                    axlab.set_fontproperties(props["fontproperties"])
                    axlab.set_rotation(props["rotation"])
                    axlab.set_rotation_mode(props["rotation_mode"])
                    axlab.set_ha(props["ha"])
                    axlab.set_va(props["va"])
                self._update_axis_label(side, ordered_axs)

    def _align_super_labels(self, side, renderer):
        """
        Adjust the position of super labels.
        """
        # NOTE: Ensure title is offset only here.
        for ax in self._iter_subplots():
            ax._apply_title_above()
        if side not in ("left", "right", "bottom", "top"):
            raise ValueError(f"Invalid side {side!r}.")
        labs = self._suplabel_dict[side]
        axs = tuple(ax for ax, lab in labs.items() if lab.get_text())
        if not axs:
            self._align_spanning_axis_labels(side, renderer, ())
            return
        c = self._get_offset_coord(
            side, axs, renderer, exclude_spanning_axis_labels=True
        )
        for lab in labs.values():
            s = "x" if side in ("left", "right") else "y"
            lab.update({s: c})
        self._align_spanning_axis_labels(side, renderer, tuple(labs.values()))

    def _align_spanning_axis_labels(self, side, renderer, side_labels):
        """
        Place spanning axis labels outside figure-level labels on the same side.

        Figure-level side labels describe individual rows or columns, while a
        spanning axis label describes the whole group. The latter therefore has
        lower visual priority and belongs farther from the axes.
        """
        labels = (
            self._supylabel_dict if side in ("left", "right") else self._supxlabel_dict
        )
        side_labels = tuple(label for label in side_labels if label.get_text())
        if not labels:
            return
        pad = self._suplabel_shared_pad[side]
        for ax, label in labels.items():
            axis = ax.yaxis if side in ("left", "right") else ax.xaxis
            if axis.get_label_position() != side:
                continue
            axis_label = axis.label
            old_offset = getattr(axis_label, "_ultraplot_spanning_offset", 0)
            size = self.bbox.width if side in ("left", "right") else self.bbox.height
            old_offset_px = old_offset * size
            if not side_labels or not label.get_text():
                if old_offset:
                    axis_label._ultraplot_spanning_offset = 0
                    coord = axis_label.get_position()
                    getattr(
                        axis_label, "set_" + ("x" if side in ("left", "right") else "y")
                    )(coord[0 if side in ("left", "right") else 1] - old_offset_px)
                continue
            bbox = label.get_window_extent(renderer)
            if side == "left":
                edge = min(lab.get_window_extent(renderer).xmin for lab in side_labels)
                delta = edge - pad - bbox.xmax
                setter, coord = axis_label.set_x, axis_label.get_position()[0]
            elif side == "right":
                edge = max(lab.get_window_extent(renderer).xmax for lab in side_labels)
                delta = edge + pad - bbox.xmin
                setter, coord = axis_label.set_x, axis_label.get_position()[0]
            elif side == "bottom":
                edge = min(lab.get_window_extent(renderer).ymin for lab in side_labels)
                delta = edge - pad - bbox.ymax
                setter, coord = axis_label.set_y, axis_label.get_position()[1]
            else:
                edge = max(lab.get_window_extent(renderer).ymax for lab in side_labels)
                delta = edge + pad - bbox.ymin
                setter, coord = axis_label.set_y, axis_label.get_position()[1]
            axis_label._ultraplot_spanning_offset = old_offset + delta / size
            setter(coord - old_offset_px)

    def _align_super_title(self, renderer):
        """
        Adjust the position of the super title based on user alignment preferences.

        Respects horizontal and vertical alignment settings from suptitle_kw parameters,
        while applying sensible defaults when no custom alignment is provided.
        """
        if not self._suptitle.get_text():
            return
        axs = self._get_align_axes("top")  # returns outermost panels
        if not axs:
            return
        labs = tuple(t for t in self._suplabel_dict["top"].values() if t.get_text())
        subset_titles = tuple(
            group["artist"]
            for group in self._subset_title_dict.values()
            if group["artist"].get_text()
        )
        labs = labs + subset_titles
        pad = (self._suptitle_pad / 72) / self.get_size_inches()[1]

        # Get current alignment settings from suptitle (may be set via suptitle_kw)
        ha = self._suptitle.get_ha()
        va = self._suptitle.get_va()

        # Use original centering algorithm for horizontal positioning.
        x, _ = self._get_align_coord(
            "top",
            axs,
            includepanels=self._includepanels,
            align=ha,
        )
        y_target = self._get_offset_coord("top", axs, renderer, pad=pad, extra=labs)

        # Place suptitle so its *bbox bottom* sits at the target offset.
        # This preserves spacing for all vertical alignments (e.g. va='top').
        self._suptitle.set_ha(ha)
        self._suptitle.set_va(va)
        self._suptitle.set_position((x, 0))
        bbox = self._suptitle.get_window_extent(renderer)
        y_bbox = self.transFigure.inverted().transform((0, bbox.ymin))[1]
        y = y_target - y_bbox
        self._suptitle.set_position((x, y))

    @staticmethod
    def _deduplicate_axes(axes: Iterable[paxes.Axes]) -> List[paxes.Axes]:
        """
        Resolve panel parents and remove duplicates, preserving order.
        """
        seen = set()
        unique = []
        for ax in axes:
            ax = ax._panel_parent or ax
            ax_id = id(ax)
            if ax_id not in seen:
                seen.add(ax_id)
                unique.append(ax)
        return unique

    @staticmethod
    def _normalize_title_alignment(loc: str) -> str:
        """
        Convert a *loc* string to a horizontal alignment for ``Text.set_ha``.
        """
        align = _translate_loc(loc, "text")
        match align:
            case "left" | "outer left" | "upper left" | "lower left":
                return "left"
            case "center" | "upper center" | "lower center":
                return "center"
            case "right" | "outer right" | "upper right" | "lower right":
                return "right"
            case _:
                raise ValueError(f"Invalid shared subplot title location {loc!r}.")

    @staticmethod
    def _resolve_title_props(
        fontdict: dict[str, Any] | None, kwargs: dict[str, Any]
    ) -> dict[str, Any]:
        """
        Build the property dict for a title from rc defaults, *fontdict*,
        and extra *kwargs*.
        """
        kw = rc.fill(
            {
                "size": "title.size",
                "weight": "title.weight",
                "color": "title.color",
                "family": "font.family",
            },
            context=True,
        )
        if "color" in kw and kw["color"] == "auto":
            del kw["color"]
        if fontdict:
            kw.update(fontdict)
        kw.update(kwargs)
        return kw

    def _update_subset_title(
        self,
        axes: Iterable[paxes.Axes],
        title: str | None,
        *,
        fontdict: dict[str, Any] | None = None,
        loc: str | None = None,
        pad: float | str | None = None,
        y: float | None = None,
        **kwargs: Any,
    ) -> mtext.Text:
        """
        Create or update a title spanning a subset of subplots.
        """
        fontdict = _not_none(fontdict, kwargs.pop("fontdict", None))
        loc = _not_none(
            loc,
            kwargs.pop("loc", None),
            rc.find("title.loc", context=True),
            rc["title.loc"],
        )
        pad = _not_none(
            pad,
            kwargs.pop("pad", None),
            rc.find("title.pad", context=True),
            rc["title.pad"],
        )
        y = _not_none(y, kwargs.pop("y", None))
        axes = [ax for ax in axes if ax is not None and ax.figure is self]
        if not axes:
            raise ValueError("Need at least one axes to create a shared subplot title.")

        axes = self._deduplicate_axes(axes)
        if len(axes) < 2:
            return axes[0].set_title(
                title, fontdict=fontdict, loc=loc, pad=pad, y=y, **kwargs
            )

        key = tuple(sorted(id(ax) for ax in axes))
        group = self._subset_title_dict.get(key)
        kw = self._resolve_title_props(fontdict, kwargs)
        align = self._normalize_title_alignment(loc)

        if group is None:
            artist = self.text(
                0.5,
                0.0,
                "",
                transform=self.transFigure,
                ha=align,
                va="baseline",
                zorder=3.5,
            )
            group = {"axes": axes, "artist": artist, "pad": None, "y": None}
            self._subset_title_dict[key] = group
        else:
            artist = group["artist"]
            group["axes"] = axes
        group["pad"] = pad
        group["y"] = y
        artist.set_ha(align)
        artist.set_va("baseline")
        if title is not None:
            artist.set_text(title)
        if kw:
            artist.update(kw)
        return artist

    def _visible_subset_group_axes(self, group: dict[str, Any]) -> List[paxes.Axes]:
        """
        Return visible axes from a subset-title group that belong to this figure.
        """
        return [
            ax
            for ax in group["axes"]
            if ax is not None and ax.figure is self and ax.get_visible()
        ]

    def _get_subset_title_bbox(
        self, ax: paxes.Axes, renderer
    ) -> mtransforms.Bbox | None:
        """
        Return the union bbox for shared titles covering the given axes.

        Shared subset titles live above the subset's top edge, so they should
        only contribute to the tight bounding boxes for axes that actually touch
        that top boundary. Otherwise, multi-row subsets can incorrectly claim
        the title as extra inter-row spacing.
        """
        ax = ax._panel_parent or ax
        bboxes = []
        for group in self._subset_title_dict.values():
            artist = group["artist"]
            if not artist.get_visible() or not artist.get_text():
                continue
            axs = [a._panel_parent or a for a in self._visible_subset_group_axes(group)]
            if not axs or ax not in axs:
                continue
            top = min(a._range_subplotspec("y")[0] for a in axs)
            if ax._range_subplotspec("y")[0] == top:
                bboxes.append(artist.get_window_extent(renderer))
        return mtransforms.Bbox.union(bboxes) if bboxes else None

    def _align_subset_titles(self, renderer: Any) -> None:
        """
        Update the positions of titles spanning subplot subsets.
        """
        for key in list(self._subset_title_dict):
            group = self._subset_title_dict[key]
            artist = group["artist"]
            axs = self._visible_subset_group_axes(group)
            if not axs:
                artist.remove()
                del self._subset_title_dict[key]
                continue
            if not artist.get_text():
                continue
            align = artist.get_ha()
            x, _ = self._get_align_coord(
                "top",
                axs,
                includepanels=self._includepanels,
                align=align,
            )
            top_labels = tuple(
                lab
                for ax, lab in self._suplabel_dict["top"].items()
                if lab.get_text() and ax in axs
            )
            artist.set_x(x)
            manual_y = group["y"]
            if manual_y is not None:
                artist.set_y(manual_y)
                continue
            pad = group["pad"]
            if pad is not None:
                pad = units(pad, "pt") / (72 * self.get_size_inches()[1])
            y_target = self._get_offset_coord(
                "top",
                axs,
                renderer,
                pad=pad,
                extra=top_labels,
                include_subset_titles=False,
            )
            artist.set_y(y_target)

    def _update_axis_label(self, side, axs):
        """
        Update the aligned axis label for the input axes.
        """
        # Get the central axis and the spanning label (initialize if it does not exist)
        # NOTE: Previously we secretly used matplotlib axis labels for spanning labels,
        # offsetting them between two subplots if necessary. Now we track designated
        # 'super' labels and replace the actual labels with spaces so they still impact
        # the tight bounding box and thus allocate space for the spanning label.
        x, y = "xy" if side in ("bottom", "top") else "yx"
        c, ax = self._get_align_coord(side, axs, includepanels=self._includepanels)
        axlab = getattr(ax, x + "axis").label  # the central label
        suplabs = getattr(self, "_sup" + x + "label_dict")  # dict of spanning labels
        suplab = suplabs.get(ax, None)
        if suplab is None and not axlab.get_text().strip():
            return  # nothing to transfer from the normal label
        if suplab is not None and not suplab.get_text().strip():
            return  # nothing to update on the super label
        if suplab is None:
            props = ("ha", "va", "rotation", "rotation_mode")
            suplab = suplabs[ax] = self.text(0, 0, "")
            suplab.update({prop: getattr(axlab, "get_" + prop)() for prop in props})
        # Spanning labels are positioned manually while regular axis labels are
        # replaced by space placeholders to reserve bbox space. Exclude these
        # figure-level labels from tight layout to avoid double counting.
        suplab.set_in_layout(False)

        # Copy text from the central label to the spanning label
        # NOTE: Must use spaces rather than newlines, otherwise tight layout
        # won't make room. Reason is Text implementation (see Text._get_layout())
        labels._transfer_label(axlab, suplab)  # text, color, and font properties
        count = 1 + suplab.get_text().count("\n")
        space = "\n".join(" " * count)
        for ax in axs:  # includes original 'axis'
            axis = getattr(ax, x + "axis")
            axis.label.set_text(space)

        # Update spanning label position then add simple monkey patch.
        # Axis-label positions are expressed in display pixels, but spanning
        # labels are figure artists. Store their position in figure coordinates
        # so it remains correct when saving at a DPI different from the canvas
        # DPI (e.g. ``savefig(dpi=1000)``).
        cx, cy = axlab.get_position()
        if x == "x":
            coord = (c, self.transFigure.inverted().transform((0, cy))[1])
        else:
            coord = (self.transFigure.inverted().transform((cx, 0))[0], c)
        suplab.set_transform(self.transFigure)
        suplab.set_position(coord)
        setpos = getattr(mtext.Text, "set_" + y)

        def _set_coord(self, *args, **kwargs):  # noqa: E306
            offset = getattr(self, "_ultraplot_spanning_offset", 0)
            size = self.figure.bbox.width if x == "y" else self.figure.bbox.height
            args = (args[0] + offset * size, *args[1:])
            setpos(self, *args, **kwargs)
            coord = self.figure.transFigure.inverted().transform(
                (args[0], 0) if x == "y" else (0, args[0])
            )
            setpos(suplab, coord[0 if x == "y" else 1], *args[1:], **kwargs)

        setattr(axlab, "set_" + y, _set_coord.__get__(axlab))

    def _update_super_labels(self, side, labels, **kwargs):
        """
        Assign the figure super labels and update settings.
        """
        # Update the label parameters
        if side not in ("left", "right", "bottom", "top"):
            raise ValueError(f"Invalid side {side!r}.")
        kw = rc.fill(
            {
                "color": side + "label.color",
                "rotation": side + "label.rotation",
                "size": side + "label.size",
                "weight": side + "label.weight",
                "family": "font.family",
            },
            context=True,
        )
        kw.update(kwargs)  # used when updating *existing* labels
        props = self._suplabel_props[side]
        props.update(kw)  # used when creating *new* labels

        # Get the label axes
        # WARNING: In case users added labels then changed the subplot geometry we
        # have to remove labels whose axes don't match the current 'align' axes.
        axs = self._get_align_axes(side)
        if not axs:
            return  # occurs if called while adding axes
        if not labels:
            labels = [None for _ in axs]  # indicates that text should not be updated
        if not kw and all(_ is None for _ in labels):
            return  # nothing to update
        if len(labels) != len(axs):
            raise ValueError(
                f"Got {len(labels)} {side} labels but found {len(axs)} axes "
                f"along the {side} side of the figure."
            )
        src = self._suplabel_dict[side]
        extra = src.keys() - set(axs)
        for ax in extra:  # e.g. while adding axes
            text = src[ax].get_text()
            if text:
                warnings._warn_ultraplot(
                    f"Removing {side} label with text {text!r} from axes {ax.number}."
                )
            src[ax].remove()  # remove from the figure

        # Update the label text
        tf = self.transFigure
        for ax, label in zip(axs, labels):
            if ax in src:
                obj = src[ax]
            elif side in ("left", "right"):
                trans = mtransforms.blended_transform_factory(tf, ax.transAxes)
                obj = src[ax] = self.text(0, 0.5, "", transform=trans)
                obj.update(props)
            else:
                trans = mtransforms.blended_transform_factory(ax.transAxes, tf)
                obj = src[ax] = self.text(0.5, 0, "", transform=trans)
                obj.update(props)
            if kw:
                obj.update(kw)
            if label is not None:
                obj.set_text(label)

    def _update_super_title(self, title, **kwargs):
        """
        Assign the figure super title and update settings.
        """
        kw = rc.fill(
            {
                "size": "suptitle.size",
                "weight": "suptitle.weight",
                "color": "suptitle.color",
                "family": "font.family",
            },
            context=True,
        )
        kw.update(kwargs)
        if kw:
            self._suptitle.update(kw)
        if title is not None:
            self._suptitle.set_text(title)

    @staticmethod
    def _iter_semantic_legend_axes(candidate):
        """
        Yield axes objects from nested axis containers.
        """
        if candidate is None or isinstance(candidate, str):
            return
        if isinstance(candidate, maxes.Axes):
            yield candidate
            return
        if np.iterable(candidate):
            for item in candidate:
                yield from Figure._iter_semantic_legend_axes(item)

    def _semantic_legend_axes(self, ax=None, ref=None):
        """
        Pick an axes instance for semantic legend handle generation.
        """
        for candidate in (ax, ref, self.axes):
            for axis in self._iter_semantic_legend_axes(candidate):
                return axis
        raise RuntimeError(
            "Figure semantic legend helpers require an existing axes. "
            "Create an axes first or pass ax=... or ref=...."
        )

    @docstring._snippet_manager
    def entrylegend(
        self,
        entries,
        *,
        line=None,
        marker=None,
        color=None,
        linestyle=None,
        linewidth=None,
        markersize=None,
        alpha=None,
        markeredgecolor=None,
        markeredgewidth=None,
        markerfacecolor=None,
        handle_kw=None,
        add=True,
        **legend_kwargs,
    ):
        """
        %(figure.entrylegend)s
        """
        axes = self._semantic_legend_axes(
            ax=legend_kwargs.get("ax"), ref=legend_kwargs.get("ref")
        )
        handles, labels = plegend.UltraLegend(axes).entrylegend(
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
            handle_kw=handle_kw,
            add=False,
        )
        if not add:
            return handles, labels
        return self.legend(handles, labels, **legend_kwargs)

    @docstring._snippet_manager
    def catlegend(
        self,
        categories,
        *,
        colors=None,
        markers=None,
        line=None,
        linestyle=None,
        linewidth=None,
        markersize=None,
        alpha=None,
        markeredgecolor=None,
        markeredgewidth=None,
        markerfacecolor=None,
        handle_kw=None,
        add=True,
        **legend_kwargs,
    ):
        """
        %(figure.catlegend)s
        """
        axes = self._semantic_legend_axes(
            ax=legend_kwargs.get("ax"), ref=legend_kwargs.get("ref")
        )
        handles, labels = plegend.UltraLegend(axes).catlegend(
            categories,
            colors=colors,
            markers=markers,
            line=line,
            linestyle=linestyle,
            linewidth=linewidth,
            markersize=markersize,
            alpha=alpha,
            markeredgecolor=markeredgecolor,
            markeredgewidth=markeredgewidth,
            markerfacecolor=markerfacecolor,
            handle_kw=handle_kw,
            add=False,
        )
        if not add:
            return handles, labels
        return self.legend(handles, labels, **legend_kwargs)

    @docstring._snippet_manager
    def sizelegend(
        self,
        levels,
        *,
        labels=None,
        color=None,
        marker=None,
        area=None,
        values=None,
        vmin=None,
        vmax=None,
        smin=None,
        smax=None,
        area_size=None,
        absolute_size=None,
        scale=None,
        minsize=None,
        fmt=None,
        alpha=None,
        markeredgecolor=None,
        markeredgewidth=None,
        markerfacecolor=None,
        handle_kw=None,
        add=True,
        **legend_kwargs,
    ):
        """
        %(figure.sizelegend)s
        """
        axes = self._semantic_legend_axes(
            ax=legend_kwargs.get("ax"), ref=legend_kwargs.get("ref")
        )
        handles, labels = plegend.UltraLegend(axes).sizelegend(
            levels,
            labels=labels,
            color=color,
            marker=marker,
            area=area,
            values=values,
            vmin=vmin,
            vmax=vmax,
            smin=smin,
            smax=smax,
            area_size=area_size,
            absolute_size=absolute_size,
            scale=scale,
            minsize=minsize,
            fmt=fmt,
            alpha=alpha,
            markeredgecolor=markeredgecolor,
            markeredgewidth=markeredgewidth,
            markerfacecolor=markerfacecolor,
            handle_kw=handle_kw,
            add=False,
        )
        if not add:
            return handles, labels
        return self.legend(handles, labels, **legend_kwargs)

    @docstring._snippet_manager
    def numlegend(
        self,
        levels=None,
        *,
        vmin=None,
        vmax=None,
        n=None,
        cmap=None,
        norm=None,
        fmt=None,
        facecolor=None,
        edgecolor=None,
        linewidth=None,
        linestyle=None,
        alpha=None,
        handle_kw=None,
        add=True,
        **legend_kwargs,
    ):
        """
        %(figure.numlegend)s
        """
        axes = self._semantic_legend_axes(
            ax=legend_kwargs.get("ax"), ref=legend_kwargs.get("ref")
        )
        handles, labels = plegend.UltraLegend(axes).numlegend(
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
            handle_kw=handle_kw,
            add=False,
        )
        if not add:
            return handles, labels
        return self.legend(handles, labels, **legend_kwargs)

    @docstring._snippet_manager
    def geolegend(
        self,
        entries,
        labels=None,
        *,
        country_reso=None,
        country_territories=None,
        country_proj=None,
        handlesize=None,
        facecolor=None,
        edgecolor=None,
        linewidth=None,
        alpha=None,
        fill=None,
        add=True,
        **legend_kwargs,
    ):
        """
        %(figure.geolegend)s
        """
        axes = self._semantic_legend_axes(
            ax=legend_kwargs.get("ax"), ref=legend_kwargs.get("ref")
        )
        handles, labels = plegend.UltraLegend(axes).geolegend(
            entries,
            labels=labels,
            country_reso=country_reso,
            country_territories=country_territories,
            country_proj=country_proj,
            handlesize=handlesize,
            facecolor=facecolor,
            edgecolor=edgecolor,
            linewidth=linewidth,
            alpha=alpha,
            fill=fill,
            add=False,
        )
        if not add:
            return handles, labels
        return self.legend(handles, labels, **legend_kwargs)

    @_clear_border_cache
    @docstring._concatenate_inherited
    @docstring._snippet_manager
    def add_axes(self, rect, **kwargs):
        """
        %(figure.axes)s
        """
        kwargs = self._parse_proj(**kwargs)
        return super().add_axes(rect, **kwargs)

    @docstring._concatenate_inherited
    @docstring._snippet_manager
    def add_subplot(self, *args, **kwargs) -> paxes.Axes:
        """
        %(figure.subplot)s
        """
        return self._add_subplot(*args, **kwargs)

    @docstring._snippet_manager
    def subplot(self, *args, **kwargs) -> paxes.Axes:  # shorthand
        """
        %(figure.subplot)s
        """
        return self._add_subplot(*args, **kwargs)

    @docstring._snippet_manager
    def add_subplots(self, *args, **kwargs) -> pgridspec.SubplotGrid:
        """
        %(figure.subplots)s
        """
        return self._add_subplots(*args, **kwargs)

    @docstring._snippet_manager
    def subplots(self, *args, **kwargs) -> pgridspec.SubplotGrid:
        """
        %(figure.subplots)s
        """
        return self._add_subplots(*args, **kwargs)

    def auto_layout(self, renderer=None, aspect=None, tight=None, resize=None):
        """
        Automatically adjust the figure size and subplot positions. This is
        triggered automatically whenever the figure is drawn.

        Parameters
        ----------
        renderer : `~matplotlib.backend_bases.RendererBase`, optional
            The renderer. If ``None`` a default renderer will be produced.
        aspect : bool, optional
            Whether to update the figure size based on the reference subplot aspect
            ratio. By default, this is ``True``. This only has an effect if the
            aspect ratio is fixed (e.g., due to an image plot or geographic projection).
        tight : bool, optional
            Whether to update the figuer size and subplot positions according to
            a "tight layout". By default, this takes on the value of `tight` passed
            to `Figure`. If nothing was passed, it is :rc:`subplots.tight`.
        resize : bool, optional
            If ``False``, the current figure dimensions are fixed and automatic
            figure resizing is disabled. By default, the figure size may change
            unless both `figwidth` and `figheight` or `figsize` were passed
            to `~Figure.subplots`, `~Figure.set_size_inches` was called manually,
            or the figure was resized manually with an interactive backend.
        """
        # *Impossible* to get notebook backend to work with auto resizing so we
        # just do the tight layout adjustments and skip resizing.
        gs = self.gridspec
        renderer = self._get_renderer()
        if aspect is None:
            aspect = True
        if tight is None:
            tight = self._tight_active
        if resize is False:  # fix the size
            self._figwidth, self._figheight = self.get_size_inches()
            self._refwidth = self._refheight = None  # critical!

        # Helper functions
        # NOTE: Have to draw legends and colorbars early (before reaching axes
        # draw methods) because we have to take them into account for alignment.
        # Also requires another figure resize (which triggers a gridspec update).
        def _draw_content():
            for ax in self._iter_axes(hidden=False, children=True):
                ax._add_queued_guides()  # may trigger resizes if panels are added

        def _align_content():  # noqa: E306
            for axis in "xy":
                self._align_axis_label(axis)
            for side in ("left", "right", "top", "bottom"):
                self._align_super_labels(side, renderer)
            self._align_subset_titles(renderer)
            self._align_super_title(renderer)

        # Update the layout
        # WARNING: Tried to avoid two figure resizes but made
        # subsequent tight layout really weird. Have to resize twice.
        _draw_content()
        transaction = getattr(self, "_layout_transaction", None)
        if transaction is not None:
            transaction.refresh()
        if not gs:
            return
        if aspect and not self._has_external_layout_engine():
            gs._auto_layout_aspect()
            self._align_spanning_axes()
        _align_content()
        if tight and not self._has_external_layout_engine():
            gs._auto_layout_tight(renderer)
            self._align_spanning_axes()
        _align_content()

    @warnings._rename_kwargs(
        "0.10.0", mathtext_fallback="uplt.rc.mathtext_fallback = {}"
    )
    @docstring._snippet_manager
    @_alias_kwargs("figure.format")
    @_alias_kwargs("axes.format")
    @_alias_kwargs("cartesian.format")
    @_alias_kwargs("geo.format")
    @_alias_kwargs("polar.format")
    @_alias_kwargs("taylor.format")
    def format(
        self,
        axs=None,
        *,
        suptitle=None,
        suptitle_kw=None,
        leftlabels=None,
        leftlabels_kw=None,
        rightlabels=None,
        rightlabels_kw=None,
        bottomlabels=None,
        bottomlabels_kw=None,
        toplabels=None,
        toplabels_kw=None,
        includepanels=None,
        **kwargs,
    ):
        """
        Modify figure-wide labels and call ``format`` for the
        input axes. By default the numbered subplots are used.

        Parameters
        ----------
        axs : sequence of `~ultraplot.axes.Axes`, optional
            The axes to format. Default is the numbered subplots.
            Axes-format arguments may be dictionaries mapping one-based positions
            in this sequence to values, for example ``xlabel={1: 'First',
            (2, 3): 'Others'}``. Dictionaries with string keys remain ordinary
            style dictionaries.
        %(figure.format)s

        Important
        ---------
        `leftlabelpad`, `leftlabelsharedpad`, `toplabelpad`,
        `toplabelsharedpad`, `rightlabelpad`, `rightlabelsharedpad`,
        `bottomlabelpad`, and `bottomlabelsharedpad` keywords are actually
        :ref:`configuration settings <ug_config>`.
        We explicitly document these arguments here because it is common to
        change them for specific figures. But many :ref:`other configuration
        settings <ug_format>` can be passed to ``format`` too.

        Notes
        -----
        When formatting fewer than all axes, parameters that require independent
        axis labels, limits, scales, locators, formatters, or tick locations may
        reduce the corresponding sharing component for the entire figure. This
        treats the local values as intentional. Inspect or restore sharing with
        `Figure.get_axis_sharing` and `Figure.set_axis_sharing`.

        Other parameters
        ----------------
        %(axes.format)s
        %(cartesian.format)s
        %(polar.format)s
        %(geo.format)s
        %(rc.format)s

        See also
        --------
        ultraplot.axes.Axes.format
        ultraplot.axes.CartesianAxes.format
        ultraplot.axes.PolarAxes.format
        ultraplot.axes.GeoAxes.format
        ultraplot.gridspec.SubplotGrid.format
        ultraplot.config.Configurator.context
        """
        # Initiate context block
        # A stale figure carries a change we did not classify, such as a
        # set_ylabel() call since the last draw. format() has always flushed
        # those into the layout, so keep doing that.
        # Axes.format() has already applied its paint changes by the time it
        # reaches us, so trust the verdict it took on entry when it supplies one.
        pending_layout = kwargs.pop("_pending_layout", None)
        if pending_layout is None:
            pending_layout = bool(self.stale)

        # Phase 1: normalize and validate every per-axis request.
        axs = list(axs or self._iter_subplots())
        plan = psharing.AxisFormatPlan.build(
            axs,
            kwargs,
            paxes.Axes._format_signatures,
            GENERIC_AXIS_FORMAT_KEYS,
        )
        kwargs = plan.kwargs

        implicit_label_directions = plan.implicit_label_directions(self)
        skip_axes = kwargs.pop("skip_axes", False)  # internal keyword arg
        explicit_format_keys = set(kwargs)
        signature_axis_kwargs, generic_axis_kwargs = pop_axis_format_kwargs(
            kwargs, *paxes.Axes._format_signatures.values()
        )
        explicit_format_keys.update(signature_axis_kwargs)
        explicit_format_keys.update(generic_axis_kwargs)
        rc_kw, rc_mode = _pop_rc(kwargs)

        # Phase 2: update figure-owned layout and label state.
        figure_layout_requested = _any_not_none(
            suptitle,
            suptitle_kw,
            leftlabels,
            leftlabels_kw,
            rightlabels,
            rightlabels_kw,
            bottomlabels,
            bottomlabels_kw,
            toplabels,
            toplabels_kw,
            includepanels,
        )
        if (
            pending_layout
            or figure_layout_requested
            or bool(rc_kw)
            or axis_format_requires_layout(explicit_format_keys)
        ):
            self._invalidate_layout()
        kwargs.update(signature_axis_kwargs)
        with rc.context(rc_kw, mode=rc_mode):
            # Update background patch
            kw = rc.fill({"facecolor": "figure.facecolor"}, context=True)
            self.patch.update(kw)

            # Update super title and label spacing
            pad = rc.find("suptitle.pad", context=True)  # super title
            if pad is not None:
                self._suptitle_pad = pad
            for side in tuple(self._suplabel_pad):  # super labels
                pad = rc.find(side + "label.pad", context=True)
                if pad is not None:
                    self._suplabel_pad[side] = pad
                pad = rc.find(side + "label.sharedpad", context=True)
                if pad is not None:
                    self._suplabel_shared_pad[side] = pad
            if includepanels is not None:
                self._includepanels = includepanels

            # Update super title and labels text and settings
            suptitle_kw = suptitle_kw or {}
            leftlabels_kw = leftlabels_kw or {}
            rightlabels_kw = rightlabels_kw or {}
            bottomlabels_kw = bottomlabels_kw or {}
            toplabels_kw = toplabels_kw or {}
            self._update_super_title(suptitle, **suptitle_kw)
            self._update_super_labels("left", leftlabels, **leftlabels_kw)
            self._update_super_labels("right", rightlabels, **rightlabels_kw)
            self._update_super_labels("bottom", bottomlabels, **bottomlabels_kw)
            self._update_super_labels("top", toplabels, **toplabels_kw)

        # Phase 3: reconcile sharing and dispatch to each projection.
        if skip_axes:  # avoid recursion
            return

        # Reconcile sharing immediately before axes mutation. If projection-level
        # formatting rejects a value, restore the original policy and topology.
        sharing_state = psharing.snapshot_axis_sharing(self)
        plan.update_sharing(self)

        # Collect each class's matching kwargs without popping, then drop the union —
        # shared params (e.g. xlabel/ylabel, accepted by both CartesianAxes and
        # PolarAxes) need to reach every matching class.
        kws = {
            cls: {k: kwargs[k] for k in sig.parameters if kwargs.get(k) is not None}
            for cls, sig in paxes.Axes._format_signatures.items()
        }
        for k in {k for cls_kw in kws.values() for k in cls_kw}:
            kwargs.pop(k, None)
        classes = set()  # track used dictionaries

        def _axis_has_share_label_text(ax, axis):
            groups = self._share_label_groups.get(axis, {})
            for group in groups.values():
                if ax in group["axes"] and str(group.get("text", "")).strip():
                    return True
            return False

        def _axis_has_label_text(ax, axis):
            text = ax.get_xlabel() if axis == "x" else ax.get_ylabel()
            return bool(text and text.strip())

        for number, ax in enumerate(axs):
            number = number + 1  # number from 1
            store_old_number = ax.number
            if ax.number != number:
                ax.number = number
            kw = {
                key: value
                for cls, kw in kws.items()
                for key, value in kw.items()
                if isinstance(ax, cls) and not classes.add(cls)
            }
            generic_kw = generic_axis_kwargs.copy()
            plan.apply_overrides(number, ax, kw, generic_kw)
            if kw.get("xlabel") is not None and self._has_share_label_groups("x"):
                if _axis_has_share_label_text(ax, "x") or _axis_has_label_text(ax, "x"):
                    kw.pop("xlabel", None)
            if kw.get("ylabel") is not None and self._has_share_label_groups("y"):
                if _axis_has_share_label_text(ax, "y") or _axis_has_label_text(ax, "y"):
                    kw.pop("ylabel", None)
            explicit_kw = {}
            if isinstance(ax, paxes.CartesianAxes):
                explicit_kw["_explicit_format_keys"] = explicit_format_keys
            try:
                ax.format(
                    rc_kw=rc_kw,
                    rc_mode=rc_mode,
                    skip_figure=True,
                    **explicit_kw,
                    **kw,
                    **kwargs,
                    **generic_kw,
                )
            except Exception:
                psharing.restore_axis_sharing(self, sharing_state)
                raise
            finally:
                ax.number = store_old_number
        for which in implicit_label_directions:
            self._register_share_label_group(axs, target=which)
        # Warn unused keyword argument(s). Shared params (those in multiple
        # signatures) are considered "used" if any matched class consumed them.
        used_keys = {k for cls in classes for k in kws[cls]}
        kw = {
            key: value
            for name in kws.keys() - classes
            for key, value in kws[name].items()
            if key not in used_keys
        }
        if kw:
            warnings._warn_ultraplot(
                f"Ignoring unused projection-specific format() keyword argument(s): {kw}"  # noqa: E501
            )

    def _isolate_colorbar_axes(self, cax):
        """
        Detach an explicit colorbar axes from shared-axis groups so Matplotlib
        colorbar scale/limit/label changes do not leak onto data axes.
        """
        cax._colorbar_isolated = True
        self._detach_shared_axes(
            cax, reset_tickers=True, restore_labels=True, uninvert=True
        )
        if getattr(cax, "_panel_share", False):
            cax._panel_share = False
            side = getattr(cax, "_panel_side", None)
            parent = getattr(cax, "_panel_parent", None)
            if parent is not None and side in ("left", "bottom"):
                paxis = parent.yaxis if side == "left" else parent.xaxis
                paxis.set_tick_params(**{f"label{side}": True})
        for which in ("x", "y"):
            axis = getattr(cax, f"{which}axis", None)
            if axis is not None and getattr(axis, "label", None) is not None:
                axis.label.set_visible(True)

    @docstring._concatenate_inherited
    @docstring._snippet_manager
    @_alias_kwargs("colorbar")
    def colorbar(
        self,
        mappable,
        values=None,
        loc: Optional[str] = None,
        row: Optional[int] = None,
        col: Optional[int] = None,
        rows: Optional[Union[int, Tuple[int, int]]] = None,
        cols: Optional[Union[int, Tuple[int, int]]] = None,
        span: Optional[Union[int, Tuple[int, int]]] = None,
        space: Optional[Union[float, str]] = None,
        pad: Optional[Union[float, str]] = None,
        width: Optional[Union[float, str]] = None,
        **kwargs,
    ):
        """
        Add a colorbar along the side of the figure.

        Parameters
        ----------
        %(axes.colorbar_args)s
        length : float, default: :rc:`colorbar.length`
            The colorbar length (also accepted as ``shrink``). Units are relative
            to the span of the rows and columns of subplots.
        width : unit-spec, default: :rc:`colorbar.width`
            The colorbar width.
            %(units.in)s
        %(figure.colorbar_space)s
            Has no visible effect if `length` is ``1``.

        Other parameters
        ----------------
        %(axes.colorbar_kwargs)s

        See also
        --------
        ultraplot.axes.Axes.colorbar
        matplotlib.figure.Figure.colorbar
        """

        # Backwards compatibility
        def _unwrap_single_axes(obj):
            if isinstance(obj, pgridspec.SubplotGrid) and len(obj) == 1:
                return obj[0]
            return obj

        def _is_axes_arg(obj):
            if isinstance(obj, (maxes.Axes, pgridspec.SubplotGrid)):
                return True
            if isinstance(obj, np.ndarray):
                items = list(obj.flat)
                return bool(items) and all(
                    isinstance(item, maxes.Axes) for item in items
                )
            if np.iterable(obj) and not isinstance(obj, (str, bytes)):
                items = list(obj)
                return bool(items) and all(
                    isinstance(item, maxes.Axes) for item in items
                )
            return False

        def _normalize_axes_arg(obj):
            obj = _unwrap_single_axes(obj)
            if isinstance(obj, np.ndarray):
                items = list(obj.flat)
                return items[0] if len(items) == 1 else items
            return obj

        ax = _normalize_axes_arg(kwargs.pop("ax", None))
        ref = _normalize_axes_arg(kwargs.pop("ref", None))
        cax = _unwrap_single_axes(kwargs.pop("cax", None))
        if isinstance(values, maxes.Axes) or (
            isinstance(values, pgridspec.SubplotGrid) and len(values) == 1
        ):
            cax = _not_none(cax_positional=_unwrap_single_axes(values), cax=cax)
            values = None
        if _is_axes_arg(loc):
            ax = _not_none(ax_positional=_normalize_axes_arg(loc), ax=ax)
            loc = None
        loc_ax = ref if ref is not None else ax
        # Helpful warning
        if kwargs.pop("use_gridspec", None) is not None:
            warnings._warn_ultraplot(
                "Ignoring the 'use_gridspec' keyword. ultraplot always allocates "
                "additional space for colorbars using the figure gridspec "
                "rather than 'stealing space' from the parent subplot."
            )
        # Fill this axes
        if cax is not None:
            # Matplotlib uses its native spelling when given explicit axes.
            if "length" in kwargs:
                kwargs["shrink"] = kwargs.pop("length")
            self._isolate_colorbar_axes(cax)
            with context._state_context(cax, _internal_call=True):  # do not wrap pcolor
                cb = super().colorbar(mappable, cax=cax, **kwargs)
        # Axes panel colorbar
        elif loc_ax is not None:
            # Check if span parameters are provided
            has_span = _not_none(span, row, col, rows, cols) is not None
            default_loc = (
                {"vertical": "right", "horizontal": "bottom"}.get(
                    kwargs.get("orientation"), rc["colorbar.loc"]
                )
                if loc is None
                else rc["colorbar.loc"]
            )

            # Infer span from loc_ax if it is a list and no span provided
            if (
                not has_span
                and np.iterable(loc_ax)
                and not isinstance(loc_ax, (str, maxes.Axes))
            ):
                loc_trans = _translate_loc(loc, "colorbar", default=default_loc)
                side = (
                    loc_trans
                    if loc_trans in ("left", "right", "top", "bottom")
                    else None
                )

                if side:
                    r_min, r_max = float("inf"), float("-inf")
                    c_min, c_max = float("inf"), float("-inf")
                    valid_ax = False
                    for axi in loc_ax:
                        if not hasattr(axi, "get_subplotspec"):
                            continue
                        ss = axi.get_subplotspec()
                        if ss is None:
                            continue
                        ss = ss.get_topmost_subplotspec()
                        r1, r2, c1, c2 = ss._get_rows_columns()
                        gs = ss.get_gridspec()
                        if gs is not None:
                            try:
                                r1, r2 = gs._decode_indices(r1, r2, which="h")
                                c1, c2 = gs._decode_indices(c1, c2, which="w")
                            except ValueError:
                                # Non-panel decode can fail for panel or nested specs.
                                pass
                        r_min = min(r_min, r1)
                        r_max = max(r_max, r2)
                        c_min = min(c_min, c1)
                        c_max = max(c_max, c2)
                        valid_ax = True

                    if valid_ax:
                        if side in ("left", "right"):
                            rows = (r_min + 1, r_max + 1)
                        else:
                            cols = (c_min + 1, c_max + 1)
                        has_span = True

            # Extract a single axes from array if span is provided
            # Otherwise, pass the array as-is for normal colorbar behavior
            if (
                has_span
                and np.iterable(loc_ax)
                and not isinstance(loc_ax, (str, maxes.Axes))
            ):
                # Pick the best axis to anchor to based on the colorbar side
                loc_trans = _translate_loc(loc, "colorbar", default=default_loc)
                side = (
                    loc_trans
                    if loc_trans in ("left", "right", "top", "bottom")
                    else None
                )

                best_ax = None
                best_coord = float("-inf")

                # If side is determined, search for the edge axis
                if side:
                    for axi in loc_ax:
                        if not hasattr(axi, "get_subplotspec"):
                            continue
                        ss = axi.get_subplotspec()
                        if ss is None:
                            continue
                        ss = ss.get_topmost_subplotspec()
                        r1, r2, c1, c2 = ss._get_rows_columns()
                        gs = ss.get_gridspec()
                        if gs is not None:
                            try:
                                r1, r2 = gs._decode_indices(r1, r2, which="h")
                                c1, c2 = gs._decode_indices(c1, c2, which="w")
                            except ValueError:
                                # Non-panel decode can fail for panel or nested specs.
                                pass

                        if side == "right":
                            val = c2  # Maximize column index
                        elif side == "left":
                            val = -c1  # Minimize column index
                        elif side == "bottom":
                            val = r2  # Maximize row index
                        elif side == "top":
                            val = -r1  # Minimize row index
                        else:
                            val = 0

                        if val > best_coord:
                            best_coord = val
                            best_ax = axi

                # Fallback to first axis
                if best_ax is None:
                    try:
                        ax_single = next(iter(loc_ax))
                    except (TypeError, StopIteration):
                        ax_single = loc_ax
                else:
                    ax_single = best_ax
            else:
                ax_single = loc_ax

            # Pass span parameters through to axes colorbar
            cb = ax_single.colorbar(
                mappable,
                values,
                space=space,
                pad=pad,
                width=width,
                loc=loc,
                span=span,
                row=row,
                col=col,
                rows=rows,
                cols=cols,
                **kwargs,
            )
        # Figure panel colorbar
        else:
            default_loc = {"vertical": "r", "horizontal": "b"}.get(
                kwargs.get("orientation"), "r"
            )
            loc = _not_none(loc, default_loc)
            ax = self._add_figure_panel(
                loc,
                row=row,
                col=col,
                rows=rows,
                cols=cols,
                span=span,
                width=width,
                space=space,
                pad=pad,
            )
            cb = ax.colorbar(mappable, values, loc="fill", **kwargs)
        return cb

    @docstring._concatenate_inherited
    @docstring._snippet_manager
    @_alias_kwargs("legend")
    def legend(
        self,
        handles=None,
        labels=None,
        loc=None,
        row=None,
        col=None,
        rows=None,
        cols=None,
        span=None,
        space=None,
        pad=None,
        width=None,
        **kwargs,
    ):
        """
        Add a legend along the side of the figure.

        Parameters
        ----------
        %(axes.legend_args)s
        %(figure.legend_space)s
        width : unit-spec, optional
            The space allocated for the legend box. This does nothing if
            the :ref:`tight layout algorithm <ug_tight>` is active for the figure.
            %(units.in)s

        Other parameters
        ----------------
        %(axes.legend_kwargs)s

        See also
        --------
        ultraplot.axes.Axes.legend
        matplotlib.axes.Axes.legend
        """
        ax = kwargs.pop("ax", None)
        ref = kwargs.pop("ref", None)
        loc_ax = ref if ref is not None else ax

        # Axes panel legend
        if loc_ax is not None:
            content_ax = ax if ax is not None else loc_ax
            # Check if span parameters are provided
            has_span = _not_none(span, row, col, rows, cols) is not None

            # Automatically collect handles and labels from content axes if not provided
            # Case 1: content_ax is a list (we must auto-collect)
            # Case 2: content_ax != loc_ax (we must auto-collect because loc_ax.legend won't find content_ax handles)
            must_collect = (
                np.iterable(content_ax)
                and not isinstance(content_ax, (str, maxes.Axes))
            ) or (content_ax is not loc_ax)

            if must_collect and handles is None and labels is None:
                handles, labels = [], []
                # Handle list of axes
                if np.iterable(content_ax) and not isinstance(
                    content_ax, (str, maxes.Axes)
                ):
                    for axi in content_ax:
                        h, l = axi.get_legend_handles_labels()
                        handles.extend(h)
                        labels.extend(l)
                # Handle single axis
                else:
                    handles, labels = content_ax.get_legend_handles_labels()

            # Infer span from loc_ax if it is a list and no span provided
            if (
                not has_span
                and np.iterable(loc_ax)
                and not isinstance(loc_ax, (str, maxes.Axes))
            ):
                loc_trans = _translate_loc(loc, "legend", default=rc["legend.loc"])
                side = (
                    loc_trans
                    if loc_trans in ("left", "right", "top", "bottom")
                    else None
                )

                if side:
                    r_min, r_max = float("inf"), float("-inf")
                    c_min, c_max = float("inf"), float("-inf")
                    valid_ax = False
                    for axi in loc_ax:
                        if not hasattr(axi, "get_subplotspec"):
                            continue
                        ss = axi.get_subplotspec()
                        if ss is None:
                            continue
                        ss = ss.get_topmost_subplotspec()
                        r1, r2, c1, c2 = ss._get_rows_columns()
                        gs = ss.get_gridspec()
                        if gs is not None:
                            try:
                                r1, r2 = gs._decode_indices(r1, r2, which="h")
                                c1, c2 = gs._decode_indices(c1, c2, which="w")
                            except ValueError:
                                pass
                        r_min = min(r_min, r1)
                        r_max = max(r_max, r2)
                        c_min = min(c_min, c1)
                        c_max = max(c_max, c2)
                        valid_ax = True

                    if valid_ax:
                        if side in ("left", "right"):
                            rows = (r_min + 1, r_max + 1)
                        else:
                            cols = (c_min + 1, c_max + 1)
                        has_span = True

            # Extract a single axes from array if span is provided (or if ref is a list)
            # Otherwise, pass the array as-is for normal legend behavior (only if loc_ax is list)
            if (
                has_span
                and np.iterable(loc_ax)
                and not isinstance(loc_ax, (str, maxes.Axes))
            ):
                # Pick the best axis to anchor to based on the legend side
                loc_trans = _translate_loc(loc, "legend", default=rc["legend.loc"])
                side = (
                    loc_trans
                    if loc_trans in ("left", "right", "top", "bottom")
                    else None
                )

                best_ax = None
                best_coord = float("-inf")

                # If side is determined, search for the edge axis
                if side:
                    for axi in loc_ax:
                        if not hasattr(axi, "get_subplotspec"):
                            continue
                        ss = axi.get_subplotspec()
                        if ss is None:
                            continue
                        ss = ss.get_topmost_subplotspec()
                        r1, r2, c1, c2 = ss._get_rows_columns()
                        gs = ss.get_gridspec()
                        if gs is not None:
                            try:
                                r1, r2 = gs._decode_indices(r1, r2, which="h")
                                c1, c2 = gs._decode_indices(c1, c2, which="w")
                            except ValueError:
                                pass

                        if side == "right":
                            val = c2  # Maximize column index
                        elif side == "left":
                            val = -c1  # Minimize column index
                        elif side == "bottom":
                            val = r2  # Maximize row index
                        elif side == "top":
                            val = -r1  # Minimize row index
                        else:
                            val = 0

                        if val > best_coord:
                            best_coord = val
                            best_ax = axi

                # Fallback to first axis if no best axis found (or side is None)
                if best_ax is None:
                    try:
                        ax_single = next(iter(loc_ax))
                    except (TypeError, StopIteration):
                        ax_single = loc_ax
                else:
                    ax_single = best_ax

            else:
                ax_single = loc_ax
                if isinstance(ax_single, list):
                    try:
                        ax_single = pgridspec.SubplotGrid(ax_single)
                    except ValueError:
                        ax_single = ax_single[0]

            leg = ax_single.legend(
                handles,
                labels,
                loc=loc,
                space=space,
                pad=pad,
                width=width,
                span=span,
                row=row,
                col=col,
                rows=rows,
                cols=cols,
                **kwargs,
            )
        # Figure panel legend
        else:
            loc = _not_none(loc, "r")
            ax = self._add_figure_panel(
                loc,
                row=row,
                col=col,
                rows=rows,
                cols=cols,
                span=span,
                width=width,
                space=space,
                pad=pad,
            )
            leg = ax.legend(handles, labels, loc="fill", **kwargs)
        return leg

    @docstring._snippet_manager
    def save(self, filename, **kwargs):
        """
        %(figure.save)s
        """
        return self.savefig(filename, **kwargs)

    @docstring._concatenate_inherited
    @docstring._snippet_manager
    def savefig(self, filename, **kwargs):
        """
        %(figure.save)s
        """
        # Automatically expand the user name. Undocumented because we
        # do not want to overwrite the matplotlib docstring.
        if isinstance(filename, str):
            filename = os.path.expanduser(filename)
        # Blitting marks managed artists as animated so full interactive draws can
        # cache the static background. Temporarily restore their original states
        # so savefig includes them in normal z-order.
        managers = tuple(getattr(self, "_blit_managers", ()))
        with ExitStack() as stack:
            selective = getattr(self, "_selective_draw_manager", None)
            if selective is not None:
                stack.enter_context(selective.save_context())
            for manager in managers:
                stack.enter_context(manager._save_context())
            # NOTE: this draw ensures that we are applying ultraplots layout
            # adjustment. It is unclear what changed with ultraplot's history that
            # makes this necessary, but it seems to cause no issues.
            if (
                self.stale
                and getattr(self, "_layout_initialized", False)
                and not getattr(self, "_skip_autolayout", False)
                and any(
                    isinstance(ax, paxes.CartesianAxes)
                    and (
                        getattr(getattr(ax, "xaxis", None), "stale", False)
                        or getattr(getattr(ax, "yaxis", None), "stale", False)
                    )
                    for ax in self.axes
                )
            ):
                self._layout_dirty = True
            self.canvas.draw()
            super().savefig(filename, **kwargs)

    @docstring._concatenate_inherited
    def set_canvas(self, canvas):
        """
        Set the figure canvas. Add monkey patches for the instance-level
        `~matplotlib.backend_bases.FigureCanvasBase.draw` and
        `~matplotlib.backend_bases.FigureCanvasBase.print_figure` methods.

        Parameters
        ----------
        canvas : `~matplotlib.backend_bases.FigureCanvasBase`
            The figure canvas.

        See also
        --------
        matplotlib.figure.Figure.set_canvas
        """
        # NOTE: Use the _draw method if it exists, e.g. for osx backends. Critical
        # or else wrong renderer size is used.
        # NOTE: See _add_canvas_preprocessor for details. Critical to not add cache
        # print_figure renderer when the print method (print_pdf, print_png, etc.)
        # calls Figure.draw(). Otherwise have issues where (1) figure size and/or
        # bounds are incorrect after saving figure *then* displaying it in qt or inline
        # notebook backends, and (2) figure fails to update correctly after successively
        # modifying and displaying within inline notebook backend (previously worked
        # around this by forcing additional draw() call in this function before
        # proceeding with print_figure). Set the canvas and add monkey patches
        # to the instance-level draw and print_figure methods.
        previous = getattr(self, "_selective_draw_manager", None)
        if previous is not None:
            previous.close()
        method = "draw"
        # if getattr(canvas, "_draw", None):
        # method = "_draw"
        # method = '_draw' if callable(getattr(canvas, '_draw', None)) else 'draw'
        _add_canvas_preprocessor(canvas, "print_figure", cache=False)  # saves, inlines
        _add_canvas_preprocessor(canvas, method, cache=True)  # renderer displays

        orig_draw_idle = getattr(type(canvas), "draw_idle", None)
        if orig_draw_idle is not None:

            def _draw_idle(self, *args, **kwargs):
                fig = self.figure
                if fig is not None:
                    fig._skip_autolayout = True
                    selective = getattr(fig, "_selective_draw_manager", None)
                    preview = getattr(selective, "_navigation_preview", None)
                    if preview is not None and preview.request_draw(
                        lambda: orig_draw_idle(self, *args, **kwargs)
                    ):
                        return None
                return orig_draw_idle(self, *args, **kwargs)

            canvas.draw_idle = _draw_idle.__get__(canvas)
        super().set_canvas(canvas)
        from ._animation import _SelectiveDrawManager

        self._selective_draw_manager = _SelectiveDrawManager(canvas, self)

    def _is_same_size(self, figsize, eps=None):
        """
        Test if the figure size is unchanged up to some tolerance in inches.
        """
        eps = _not_none(eps, 0.01)
        figsize_active = self.get_size_inches()
        if figsize is None:  # e.g. GridSpec._calc_figsize() returned None
            return True
        else:
            return np.all(np.isclose(figsize, figsize_active, rtol=0, atol=eps))

    @docstring._concatenate_inherited
    def set_size_inches(self, w, h=None, *, forward=True, internal=False, eps=None):
        """
        Set the figure size. If this is being called manually or from an interactive
        backend, update the default layout with this fixed size. If the figure size is
        unchanged or this is an internal call, do not update the default layout.

        Parameters
        ----------
        *args : float
            The width and height passed as positional arguments or a 2-tuple.
        forward : bool, optional
            Whether to update the canvas.
        internal : bool, optional
            Whether this is an internal resize.
        eps : float, optional
            The deviation from the current size in inches required to treat this
            as a user-triggered figure resize that fixes the layout.

        See also
        --------
        matplotlib.figure.Figure.set_size_inches
        """
        # Parse input args
        figsize = w if h is None else (w, h)
        if not np.all(np.isfinite(figsize)):
            raise ValueError(f"Figure size must be finite, not {figsize}.")

        # Fix the figure size if this is a user action from an interactive backend
        # NOTE: If we fail to detect 'user' resize from the user, not only will
        # result be incorrect, but qt backend will crash because it detects a
        # recursive size change, since preprocessor size will differ.
        # NOTE: Bitmap renderers calculate the figure size in inches from
        # int(Figure.bbox.[width|height]) which rounds to whole pixels. When
        # renderer calls set_size_inches, size may be effectively the same, but
        # slightly changed due to roundoff error! Therefore only compare approx size.
        attrs = ("_is_idle_drawing", "_is_drawing", "_draw_pending")
        backend = any(getattr(self.canvas, attr, None) for attr in attrs)
        internal = internal or self._is_adjusting
        samesize = self._is_same_size(figsize, eps)
        ctx = context._empty_context()  # context not necessary most of the time
        if not backend and not internal and not samesize:
            ctx = self._context_adjusting()  # do not trigger layout solver
            self._figwidth, self._figheight = figsize
            self._refwidth = self._refheight = None  # critical!

        # Apply the figure size
        # NOTE: If size changes we always update the gridspec to enforce fixed spaces
        # and panel widths (necessary since axes use figure relative coords)
        with ctx:  # avoid recursion
            super().set_size_inches(figsize, forward=forward)
        if not samesize:  # gridspec positions will resolve differently
            self.gridspec.update()
            if not backend and not internal:
                self._invalidate_layout()

    def _iter_axes(self, hidden=False, children=False, panels=True):
        """
        Iterate over all axes and panels in the figure belonging to the
        `~ultraplot.axes.Axes` class. Exclude inset and twin axes.

        Parameters
        ----------
        hidden : bool, optional
            Whether to include "hidden" panels.
        children : bool, optional
            Whether to include child axes. Note this now includes "twin" axes.
        panels : bool or str or sequence of str, optional
            Whether to include panels or the panels to include.
        """
        # Parse panels
        if panels is False:
            panels = ()
        elif panels is True or panels is None:
            panels = ("left", "right", "bottom", "top")
        elif isinstance(panels, str):
            panels = (panels,)
        if not set(panels) <= {"left", "right", "bottom", "top"}:
            raise ValueError(f"Invalid sides {panels!r}.")
        # Iterate
        axs = (
            *self._iter_subplots(),
            *(ax for side in panels for ax in self._panel_dict[side]),
        )
        for ax in axs:
            if not hidden and ax._panel_hidden:
                continue  # ignore hidden panel and its colorbar/legend child
            yield from ax._iter_axes(hidden=hidden, children=children, panels=panels)

    @property
    def gridspec(self):
        """
        The single :class:`~ultraplot.gridspec.GridSpec` instance used for all
        subplots in the figure.

        See also
        --------
        ultraplot.figure.Figure.subplotgrid
        ultraplot.gridspec.GridSpec.figure
        ultraplot.gridspec.SubplotGrid.gridspec
        """
        return self._subplots.gridspec

    @gridspec.setter
    def gridspec(self, gs):
        self._subplots.gridspec = gs

    def _get_subplot(self, number: int):
        """Return the subplot with the given *number*, or ``None``."""
        return self._subplots.subplot_dict.get(number, None)

    def _iter_subplots(self):
        """Iterate over all numbered subplots."""
        return self._subplots.subplot_dict.values()

    @property
    def subplotgrid(self):
        """
        A :class:`~ultraplot.gridspec.SubplotGrid` containing the numbered subplots in the
        figure. The subplots are ordered by increasing `~ultraplot.axes.Axes.number`.

        See also
        --------
        ultraplot.figure.Figure.gridspec
        ultraplot.gridspec.SubplotGrid.figure
        """
        return self._subplots.subplotgrid

    @property
    def tight(self):
        """
        Whether the :ref:`tight layout algorithm <ug_tight>` is active for the
        figure. This value is passed to `~ultraplot.figure.Figure.auto_layout`
        every time the figure is drawn. Can be changed e.g. ``fig.tight = False``.

        See also
        --------
        ultraplot.figure.Figure.auto_layout
        """
        return self._tight_active

    @tight.setter
    def tight(self, b):
        self._tight_active = bool(b)

    # Apply signature obfuscation after getting keys
    # NOTE: This is needed for axes and figure instantiation.
    _format_signature = inspect.signature(format)
    format = docstring._obfuscate_kwargs(format)


# Add deprecated properties. There are *lots* of properties we pass to Figure
# and do not like idea of publicly tracking every single one of them. If we
# want to improve user introspection consider modifying Figure.__repr__.
for _attr in ("alignx", "aligny", "sharex", "sharey", "spanx", "spany", "tight", "ref"):

    def _get_deprecated(self, attr=_attr):
        warnings._warn_ultraplot(
            f"The property {attr!r} is no longer public as of v0.8. It will be "
            "removed in a future release."
        )
        return getattr(self, "_" + attr)

    _getter = property(_get_deprecated)
    setattr(Figure, _attr, property(_get_deprecated))


# Disable native matplotlib layout and spacing functions when called
# manually and emit warning message to help new users.
for _attr, _msg in (
    ("set_tight_layout", Figure._tight_message),
    ("set_constrained_layout", Figure._tight_message),
    ("tight_layout", Figure._tight_message),
    ("init_layoutbox", Figure._tight_message),
    ("execute_constrained_layout", Figure._tight_message),
    ("subplots_adjust", Figure._space_message),
):
    _func = getattr(Figure, _attr, None)
    if _func is None:
        continue

    @functools.wraps(_func)  # noqa: E301
    def _disable_method(self, *args, func=_func, message=_msg, **kwargs):
        message = (
            f"fig.{func.__name__}() has no effect on ultraplot figures. " + message
        )
        if self._is_authorized:
            return func(self, *args, **kwargs)
        else:
            warnings._warn_ultraplot(message)  # noqa: E501, U100

    _disable_method.__doc__ = None  # remove docs
    setattr(Figure, _attr, _disable_method)
