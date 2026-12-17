#!/usr/bin/env python3
"""
Astropy WCS axes integration.
"""

import inspect
import numbers
from collections.abc import Iterable

import numpy as np
from astropy import units as u
from astropy.visualization.wcsaxes.core import WCSAxes
from astropy.wcs.wcsapi import BaseHighLevelWCS, BaseLowLevelWCS

from ..config import rc
from ..internals import _pop_rc
from ..utils import _not_none
from . import base, plot

try:
    from typing import override
except ImportError:
    from typing_extensions import override

ASTROPY_WCS_TYPES = (BaseLowLevelWCS, BaseHighLevelWCS)


def _ticklabel_sides(coord):
    """Return the requested WCS label sides, including before the first draw."""
    if hasattr(coord, "get_ticklabel_visible"):  # Astropy 7.2+
        visible = coord.get_ticklabel_visible()
    else:
        labels = (
            coord._ticklabels if hasattr(coord, "_ticklabels") else coord.ticklabels
        )
        visible = labels.get_visible()
    if not visible:
        return ()
    if hasattr(coord, "get_ticklabel_position"):
        return coord.get_ticklabel_position()
    # Astropy 6 filters get_visible_axes() down to ticks already drawn.
    positions = coord.ticklabels._visible_axes
    return coord.frame if positions == "all" else positions


class AstroAxes(plot.PlotAxes, WCSAxes):
    """
    Native UltraPlot wrapper for Astropy WCS axes.

    This class keeps Astropy's `WCSAxes` drawing/transform machinery intact
    while inheriting UltraPlot's plotting and formatting machinery.
    """

    _name = "astro"
    _name_aliases = ("astropy", "wcs")

    @override
    def reset_wcs(self, wcs=None, slices=None, transform=None, coord_meta=None):
        """
        Record active WCS slices so logical ``x``/``y`` coordinate lookup
        tracks transposed or higher-dimensional slices.
        """
        self._wcs_slices = tuple(slices) if slices is not None else None
        return super().reset_wcs(
            wcs=wcs,
            slices=slices,
            transform=transform,
            coord_meta=coord_meta,
        )

    @override
    def _update_background(self, **kwargs):
        """
        Override `shared._SharedAxes._update_background` for WCS axes.

        WCSAxes owns its own patch and frame artists, so we apply resolved
        face/edge properties to `self.patch` and mirror edge properties onto
        `self.coords.frame` when available.
        """
        kw_face, kw_edge = rc._get_background_props(**kwargs)
        self.patch.update(kw_face)
        self.patch.update(kw_edge)
        coords = getattr(self, "coords", None)
        frame = getattr(coords, "frame", None) if coords is not None else None
        if frame is not None:
            if "edgecolor" in kw_edge:
                frame.set_color(kw_edge["edgecolor"])
            if "linewidth" in kw_edge:
                frame.set_linewidth(kw_edge["linewidth"])

    def _get_coord_helper(self, axis):
        """
        Return the Astropy coordinate helper backing logical ``x`` or ``y``.

        UltraPlot's formatting code talks in Cartesian ``x``/``y`` terms,
        while WCSAxes exposes coordinate state through `self.coords[...]`.
        This helper respects ``slices`` mappings (e.g. ``('y', 'x', 0)``).
        """
        slices = getattr(self, "_wcs_slices", None)
        if slices is not None and axis in slices:
            index = slices.index(axis)
        else:
            index = {"x": 0, "y": 1}[axis]
        try:
            return self.coords[index]
        except IndexError:
            return None

    def _unshareable_signature(self, axis):
        """Return a unique per-axes sentinel preventing silent axis sharing."""
        return ("unshareable", id(self), axis)

    def _share_sample_anchor(self, wcs_obj):
        """Choose a 2D pixel anchor near the WCS reference pixel."""
        wcsprm = getattr(wcs_obj, "wcs", None)
        if wcsprm is None or not hasattr(wcsprm, "crpix"):
            return None
        crpix = np.asarray(wcsprm.crpix, dtype=float)
        slices = getattr(self, "_wcs_slices", None)
        if slices is not None and "x" in slices and "y" in slices:
            ix = slices.index("x")
            iy = slices.index("y")
            if ix >= crpix.size or iy >= crpix.size:
                return None
            anchor = (float(crpix[ix]) - 1.0, float(crpix[iy]) - 1.0)
        elif crpix.size >= 2:
            anchor = (float(crpix[0]) - 1.0, float(crpix[1]) - 1.0)
        else:
            return None
        return anchor if np.all(np.isfinite(anchor)) else None

    def _share_coord_signature(self, axis):
        """
        Build a share-compatibility signature for one axis.

        Two Astro axes only share when their coordinate helper, exact FITS WCS
        definition (including frame, scale, reference pixel, and SIP
        distortion), active slice mapping, and finite pixel-to-world samples
        all agree. Complex, wrapped, or non-finite mappings conservatively
        return a per-axes sentinel so axes never silently join.
        """
        coord = self._get_coord_helper(axis)
        wcs_obj = getattr(self, "wcs", None)
        if coord is None or wcs_obj is None or not hasattr(wcs_obj, "to_header_string"):
            return self._unshareable_signature(axis)
        if any(
            getattr(wcs_obj, attr, None) is not None
            for attr in ("cpdis1", "cpdis2", "det2im1", "det2im2")
        ):
            return self._unshareable_signature(axis)
        try:
            header_sig = wcs_obj.to_header_string(relax=True)
        except Exception:
            return self._unshareable_signature(axis)
        coords = getattr(self, "coords", None)
        transform = getattr(coords, "_transform", None) if coords is not None else None
        coord_idx = getattr(coord, "coord_index", None)
        anchor = self._share_sample_anchor(wcs_obj)
        if transform is None or coord_idx is None or anchor is None:
            return self._unshareable_signature(axis)
        x0, y0 = anchor
        sample_pts = np.array(
            [
                [x0, y0],
                [x0 + 1.0, y0],
                [x0, y0 + 1.0],
                [x0 + 1.0, y0 + 1.0],
            ],
            dtype=float,
        )
        try:
            world = np.asarray(transform.transform(sample_pts), dtype=float)
        except (TypeError, ValueError, RuntimeError):
            return self._unshareable_signature(axis)
        if world.ndim != 2 or coord_idx >= world.shape[1]:
            return self._unshareable_signature(axis)
        col = world[:, coord_idx]
        if not np.all(np.isfinite(col)):
            return self._unshareable_signature(axis)
        unit = getattr(coord, "coord_unit", None)
        if unit is not None and hasattr(unit, "to_string"):
            unit = unit.to_string()
        transform_sig = ((x0, y0), tuple(float(val) for val in col))
        return (
            getattr(coord, "coord_type", None),
            unit,
            getattr(coord, "default_label", None),
            getattr(self, "_wcs_slices", None),
            header_sig,
            transform_sig,
        )

    def _update_coord_locator(self, axis, locator):
        """
        Apply UltraPlot locator-style inputs to a WCS coordinate helper.

        This intentionally supports only the small subset that maps cleanly
        onto Astropy's API. More advanced WCS locator setup should go
        through `ax.coords[...]` directly.
        """
        coord = self._get_coord_helper(axis)
        if coord is None or locator is None:
            return
        if isinstance(locator, numbers.Real) and not isinstance(locator, bool):
            coord.set_ticks(number=locator)
            return
        if isinstance(locator, Iterable) and not isinstance(locator, (str, bytes)):
            values = locator
            if (
                not isinstance(values, u.Quantity)
                and getattr(coord, "coord_unit", None) is not None
            ):
                values = u.Quantity(values, coord.coord_unit)
            coord.set_ticks(values=values)
            return
        raise TypeError(
            "AstroAxes.format only supports numeric or iterable tick locators. "
            f"Received {locator!r}. Use ax.coords[...] for advanced locator setup."
        )

    def _update_coord_formatter(self, axis, formatter):
        """
        Apply UltraPlot formatter inputs to a WCS coordinate helper.

        WCSAxes formatter configuration differs from Matplotlib's ordinary
        axis formatter API, so this bridge keeps the supported surface
        intentionally small and explicit.
        """
        coord = self._get_coord_helper(axis)
        if coord is None or formatter is None:
            return
        if isinstance(formatter, str) or callable(formatter):
            coord.set_major_formatter(formatter)
            return
        raise TypeError(
            "AstroAxes.format only supports string or callable tick formatters. "
            f"Received {formatter!r}. Use ax.coords[...] for advanced formatter setup."
        )

    def _update_coord_ticks(
        self,
        axis,
        *,
        grid=None,
        gridcolor=None,
        gridalpha=None,
        tickcolor=None,
        ticklen=None,
        tickwidth=None,
        tickdir=None,
        ticklabelpad=None,
        ticklabelcolor=None,
        ticklabelsize=None,
        ticklabelweight=None,
        tickminor=None,
    ):
        """
        Translate UltraPlot tick/grid kwargs to Astropy coordinate helpers.

        This is the WCS equivalent of the shared Cartesian tick-update path:
        collect the supported styling inputs and forward them to
        `CoordinateHelper.tick_params()` / `grid()`.
        """
        coord = self._get_coord_helper(axis)
        if coord is None:
            return
        if tickminor is not None:
            coord.display_minor_ticks(bool(tickminor))
        major = {}
        if ticklen is not None:
            major["length"] = ticklen
        if tickwidth is not None:
            major["width"] = tickwidth
        if tickcolor is not None:
            major["color"] = tickcolor
        if tickdir is not None:
            major["direction"] = tickdir
        if ticklabelpad is not None:
            major["pad"] = ticklabelpad
        if ticklabelcolor is not None:
            major["labelcolor"] = ticklabelcolor
        if ticklabelsize is not None:
            major["labelsize"] = ticklabelsize
        if gridcolor is not None:
            # Styling through tick_params preserves visibility and grid type.
            major["grid_color"] = gridcolor
        if gridalpha is not None:
            major["grid_alpha"] = gridalpha
        if major:
            coord.tick_params(**major)
        if ticklabelweight is not None:
            coord.set_ticklabel(weight=ticklabelweight)
        if grid is not None:
            coord.grid(draw_grid=bool(grid))

    def _update_axis_label(
        self,
        axis,
        *,
        label=None,
        labelpad=None,
        labelcolor=None,
        labelsize=None,
        labelweight=None,
        label_kw=None,
    ):
        """
        Update WCS axis labels through Astropy's label API.

        This mirrors the behavior of `Axes.format` for Cartesian axes, but
        delegates to `set_xlabel` / `set_ylabel` so Astropy can place and
        style labels on the active coordinate helpers.
        """
        coord = self._get_coord_helper(axis)
        if coord is None:
            return
        if (
            label is None
            and not label_kw
            and not any(
                value is not None
                for value in (labelpad, labelcolor, labelsize, labelweight)
            )
        ):
            return
        setter = getattr(self, f"set_{axis}label")
        getter = getattr(self, f"get_{axis}label")
        kw = dict(label_kw or {})
        if labelcolor is not None:
            kw["color"] = labelcolor
        if labelsize is not None:
            kw["size"] = labelsize
        if labelweight is not None:
            kw["weight"] = labelweight
        if labelpad is not None:
            kw["labelpad"] = labelpad
        setter(getter() if label is None else label, **kw)

    def _update_limits(self, axis, *, lim=None, min_=None, max_=None, reverse=None):
        """
        Apply x/y limit and inversion requests using the normal Matplotlib API.

        WCSAxes still exposes `get_xlim`, `set_xlim`, etc., so we keep limit
        handling on the axes object itself rather than trying to route it
        through `coords[...]`.
        """
        lo = hi = None
        if lim is not None:
            lo, hi = lim
        lo = _not_none(min_=min_, lim_0=lo)
        hi = _not_none(max_=max_, lim_1=hi)
        if lo is not None or hi is not None:
            get_lim = getattr(self, f"get_{axis}lim")
            set_lim = getattr(self, f"set_{axis}lim")
            cur_lo, cur_hi = get_lim()
            set_lim((_not_none(lo, cur_lo), _not_none(hi, cur_hi)))
        if reverse is not None:
            inverted = getattr(self, f"{axis}axis_inverted")()
            if bool(reverse) != bool(inverted):
                getattr(self, f"invert_{axis}axis")()

    def _share_axis_limits(self, other, which):
        """
        Share axis limit state with another Astro axes instance.

        This mirrors the relevant parts of Matplotlib's shared-axis setup
        while staying inside UltraPlot's higher-level share policy.
        """
        self._shared_axes[which].join(self, other)
        axis = getattr(self, f"{which}axis")
        other_axis = getattr(other, f"{which}axis")
        setattr(self, f"_share{which}", other)
        axis.major = other_axis.major
        axis.minor = other_axis.minor
        get_lim = getattr(other, f"get_{which}lim")
        set_lim = getattr(self, f"set_{which}lim")
        get_auto = getattr(other, f"get_autoscale{which}_on")
        set_lim(*get_lim(), emit=False, auto=get_auto())
        axis._scale = other_axis._scale

    def _share_axis_setup(self, other, *, which, labels=True, limits=True):
        """
        Configure orthogonal sharing flags for Astro axes after verifying
        coordinate compatibility.
        """
        if other in (None, self) or not isinstance(other, AstroAxes):
            return
        if self._share_coord_signature(which) != other._share_coord_signature(which):
            return
        panel_group = getattr(
            self, f"_panel_share{which}_group"
        ) and self._is_panel_group_member(other)
        share_labels = panel_group or getattr(self.figure, f"_share{which}_labels")
        share_limits = panel_group or getattr(self.figure, f"_share{which}_limits")
        share_ticklabels = panel_group or getattr(
            self.figure, f"_share{which}_ticklabels"
        )
        if (share_labels and labels) or (share_limits and limits) or share_ticklabels:
            setattr(self, f"_share{which}", other)
        if share_limits and limits:
            self._share_axis_limits(other, which)

    @override
    def _sharex_setup(self, sharex, *, labels=True, limits=True):
        """
        Override `base.Axes._sharex_setup` for Astro-aware share policy.
        """
        super()._sharex_setup(sharex, labels=labels, limits=limits)
        self._share_axis_setup(sharex, which="x", labels=labels, limits=limits)

    @override
    def _sharey_setup(self, sharey, *, labels=True, limits=True):
        """
        Override `base.Axes._sharey_setup` for Astro-aware share policy.
        """
        super()._sharey_setup(sharey, labels=labels, limits=limits)
        self._share_axis_setup(sharey, which="y", labels=labels, limits=limits)

    def _is_ticklabel_on(self, side: str) -> bool:
        """
        Interpret Astropy ticklabel position tokens as UltraPlot booleans.

        Astropy can return explicit side tokens (``'t'``, ``'b'``, ``'l'``,
        ``'r'``) or the special ``'#'`` default token. Figure-level sharing
        logic wants plain on/off state per side, so we normalize that here.
        """
        token = side.removeprefix("label")[:1]
        axis = "x" if token in ("b", "t") else "y"
        coord = self._get_coord_helper(axis)
        if coord is None:
            return False
        positions = _ticklabel_sides(coord)
        if "#" in positions and len(positions) == 1:
            return token == ("b" if axis == "x" else "l")
        return token in positions

    @override
    def _set_ticklabel_state(self, axis: str, state: dict):
        """
        Override `base.Axes._set_ticklabel_state` using Astropy side tokens.

        Figure-level sharing/panel code passes the same state dictionary used
        by Cartesian axes, and this method converts it into the position
        string expected by `CoordinateHelper`.
        """
        coord = self._get_coord_helper(axis)
        if coord is None:
            return
        positions = []
        for side in ("bottom", "top") if axis == "x" else ("left", "right"):
            if state.get(f"label{side}", False):
                positions.append(side[0])
        position = "".join(positions)
        coord.set_ticklabel_position(position)
        coord.set_axislabel_position(position)
        coord.set_ticklabel_visible(bool(positions))

    @override
    def format(
        self,
        *,
        aspect=None,
        xreverse=None,
        yreverse=None,
        xlim=None,
        ylim=None,
        xmin=None,
        ymin=None,
        xmax=None,
        ymax=None,
        xformatter=None,
        yformatter=None,
        xlocator=None,
        ylocator=None,
        xtickminor=None,
        ytickminor=None,
        xtickcolor=None,
        ytickcolor=None,
        xticklen=None,
        yticklen=None,
        xtickwidth=None,
        ytickwidth=None,
        xtickdir=None,
        ytickdir=None,
        xticklabelpad=None,
        yticklabelpad=None,
        xticklabelcolor=None,
        yticklabelcolor=None,
        xticklabelsize=None,
        yticklabelsize=None,
        xticklabelweight=None,
        yticklabelweight=None,
        xlabel=None,
        ylabel=None,
        xlabelpad=None,
        ylabelpad=None,
        xlabelcolor=None,
        ylabelcolor=None,
        xlabelsize=None,
        ylabelsize=None,
        xlabelweight=None,
        ylabelweight=None,
        xgrid=None,
        ygrid=None,
        xgridcolor=None,
        ygridcolor=None,
        xlabel_kw=None,
        ylabel_kw=None,
        **kwargs,
    ):
        """
        Override `base.Axes.format` with a narrow WCS-aware front-end.

        The Astro-specific pieces are applied first through the coordinate
        helpers, then the remaining generic UltraPlot formatting is delegated
        back to `base.Axes.format`.
        """
        if aspect is not None:
            self.set_aspect(aspect)
        # Keep shared grid options out of the WCS signature. Otherwise
        # Figure.format routes them only to AstroAxes after registration.
        rc_kw, rc_mode = _pop_rc(kwargs)
        with rc.context(rc_kw, mode=rc_mode):
            xgrid = rc._get_gridline_bool(xgrid, axis="x")
            ygrid = rc._get_gridline_bool(ygrid, axis="y")
            gridcolor = rc.find("grid.color", context=True)
            gridalpha = rc.find("grid.alpha", context=True)
        xgridcolor = _not_none(xgridcolor, gridcolor)
        ygridcolor = _not_none(ygridcolor, gridcolor)
        self._update_limits("x", lim=xlim, min_=xmin, max_=xmax, reverse=xreverse)
        self._update_limits("y", lim=ylim, min_=ymin, max_=ymax, reverse=yreverse)
        self._update_coord_locator("x", xlocator)
        self._update_coord_locator("y", ylocator)
        self._update_coord_formatter("x", xformatter)
        self._update_coord_formatter("y", yformatter)
        self._update_coord_ticks(
            "x",
            grid=xgrid,
            gridcolor=xgridcolor,
            gridalpha=gridalpha,
            tickcolor=xtickcolor,
            ticklen=xticklen,
            tickwidth=xtickwidth,
            tickdir=xtickdir,
            ticklabelpad=xticklabelpad,
            ticklabelcolor=xticklabelcolor,
            ticklabelsize=xticklabelsize,
            ticklabelweight=xticklabelweight,
            tickminor=xtickminor,
        )
        self._update_coord_ticks(
            "y",
            grid=ygrid,
            gridcolor=ygridcolor,
            gridalpha=gridalpha,
            tickcolor=ytickcolor,
            ticklen=yticklen,
            tickwidth=ytickwidth,
            tickdir=ytickdir,
            ticklabelpad=yticklabelpad,
            ticklabelcolor=yticklabelcolor,
            ticklabelsize=yticklabelsize,
            ticklabelweight=yticklabelweight,
            tickminor=ytickminor,
        )
        self._update_axis_label(
            "x",
            label=xlabel,
            labelpad=xlabelpad,
            labelcolor=xlabelcolor,
            labelsize=xlabelsize,
            labelweight=xlabelweight,
            label_kw=xlabel_kw,
        )
        self._update_axis_label(
            "y",
            label=ylabel,
            labelpad=ylabelpad,
            labelcolor=ylabelcolor,
            labelsize=ylabelsize,
            labelweight=ylabelweight,
            label_kw=ylabel_kw,
        )
        return base.Axes.format(self, rc_kw=rc_kw, rc_mode=rc_mode, **kwargs)


AstroAxes._format_signatures[AstroAxes] = inspect.signature(AstroAxes.format)
