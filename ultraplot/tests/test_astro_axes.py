import warnings

import numpy as np
import pytest

import ultraplot as uplt
from ultraplot import axes as paxes

pytest.importorskip("astropy.visualization.wcsaxes")
from astropy.wcs import WCS


def _ticklabels_visible(coord):
    if hasattr(coord, "get_ticklabel_visible"):
        return coord.get_ticklabel_visible()
    labels = coord._ticklabels if hasattr(coord, "_ticklabels") else coord.ticklabels
    return labels.get_visible()


def _ticklabel_position(coord):
    if hasattr(coord, "get_ticklabel_position"):
        return coord.get_ticklabel_position()
    return list(coord.ticklabels._visible_axes)


def _axislabel_position(coord):
    if hasattr(coord, "get_axislabel_position"):
        return coord.get_axislabel_position()
    return coord.axislabels.get_visible_axes()


def _grid_style(coord):
    # WCSAxes has no public getter for the grid settings.
    if hasattr(coord, "_grid_lines_kwargs"):
        return coord._grid_lines_kwargs
    return coord.grid_lines_kwargs


def _make_test_wcs():
    wcs = WCS(naxis=2)
    wcs.wcs.crpix = [50.0, 50.0]
    wcs.wcs.cdelt = [-0.066667, 0.066667]
    wcs.wcs.crval = [0.0, -90.0]
    wcs.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    wcs.wcs.cunit = ["deg", "deg"]
    return wcs


class CustomWCS(WCS):
    """Application-defined WCS subclass outside the astropy namespace."""


@pytest.mark.parametrize("method", ["add_axes", "add_subplot"])
def test_custom_wcs_subclass_uses_native_astro_axes(method):
    wcs = CustomWCS(_make_test_wcs().to_header())
    fig = uplt.figure()
    if method == "add_axes":
        ax = fig.add_axes([0.1, 0.1, 0.8, 0.8], projection=wcs)
    else:
        ax = fig.add_subplot(111, projection=wcs)

    assert isinstance(ax, paxes.AstroAxes)
    assert ax.wcs is wcs
    uplt.close(fig)


def test_add_subplot_with_wcs_projection_returns_native_astro_axes():
    fig = uplt.figure()
    ax = fig.add_subplot(111, projection=_make_test_wcs())

    assert paxes.AstroAxes is not None
    assert isinstance(ax, paxes.AstroAxes)
    assert not (hasattr(ax, "has_external_axes") and ax.has_external_axes())
    assert ax.get_transform("icrs") is not None

    fig.canvas.draw()
    bbox = ax.get_tightbbox(fig.canvas.get_renderer())
    assert bbox.width > 0
    assert bbox.height > 0


def test_add_axes_with_wcs_projection_supports_basic_formatting():
    fig = uplt.figure()
    ax = fig.add_axes([0.1, 0.1, 0.8, 0.8], projection=_make_test_wcs())

    ax.format(xlabel="RA", ylabel="Dec", title="Sky", xgrid=True, ygrid=True)

    assert isinstance(ax, paxes.AstroAxes)
    assert ax.get_xlabel() == "RA"
    assert ax.get_ylabel() == "Dec"
    assert ax.get_title() == "Sky"

    fig.canvas.draw()
    bbox = ax.get_tightbbox(fig.canvas.get_renderer())
    assert bbox.width > 0
    assert bbox.height > 0


def test_string_wcs_projection_uses_native_astro_axes():
    fig = uplt.figure()
    ax = fig.add_subplot(111, projection="wcs", wcs=_make_test_wcs())

    assert isinstance(ax, paxes.AstroAxes)


def test_astro_registration_keeps_grid_style_global():
    """A WCS subplot must not claim a shared keyword in Figure.format."""
    fig, axs = uplt.subplots(ncols=2, proj=["cartesian", _make_test_wcs()], share=0)
    for visible in (False, True):
        axs.format(grid=visible)
        fig.canvas.draw()
        assert any(line.get_visible() for line in axs[0].get_xgridlines()) == visible
        assert _grid_style(axs[1].coords[0])["visible"] == visible
    uplt.close(fig)

    fig, ax = uplt.subplot()
    with warnings.catch_warnings():
        warnings.simplefilter("error", uplt.internals.UltraPlotWarning)
        fig.format(grid=False)
    assert not any(line.get_visible() for line in ax.get_xgridlines())
    uplt.close(fig)


def test_same_family_astro_axes_can_share_without_warning():
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        fig, (ax1, ax2) = uplt.subplots(
            nrows=2,
            proj=[_make_test_wcs(), _make_test_wcs()],
            sharex=2,
        )

    messages = [str(item.message) for item in caught]
    assert not any("Skipping incompatible x-axis sharing" in msg for msg in messages)
    assert ax1.get_shared_x_axes().joined(ax1, ax2)


def test_different_astro_coordinate_families_do_not_share():
    galactic = _make_test_wcs()
    galactic.wcs.ctype = ["GLON-TAN", "GLAT-TAN"]

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        fig, (ax1, ax2) = uplt.subplots(
            nrows=2,
            proj=[_make_test_wcs(), galactic],
            sharex=2,
        )

    messages = [str(item.message) for item in caught]
    assert any("different Astro coordinate families" in msg for msg in messages)
    assert not ax1.get_shared_x_axes().joined(ax1, ax2)


def test_subplot_grid_arrow_dispatches_per_axes_transforms():
    fig, axs = uplt.subplots(
        ncols=2,
        proj=[_make_test_wcs(), _make_test_wcs()],
        share=0,
    )
    axs.imshow(np.zeros((16, 16)), origin="lower")

    arrows = axs.arrow(
        0.0,
        -89.95,
        0.0,
        0.02,
        head_width=0,
        head_length=0,
        width=0.01,
        transform=axs.get_transform("icrs"),
    )

    assert len(arrows) == 2
    fig.canvas.draw()


def test_astro_axes_share_ticklabels_without_hiding_outer_wcs_labels():
    fig, axs = uplt.subplots(
        ncols=2,
        proj=[_make_test_wcs(), _make_test_wcs()],
    )
    axs.imshow(np.zeros((16, 16)), origin="lower")

    fig.canvas.draw()

    assert _ticklabels_visible(axs[0].coords[1])
    assert _axislabel_position(axs[0].coords[1])
    assert not _ticklabels_visible(axs[1].coords[1])
    assert not _axislabel_position(axs[1].coords[1])


def test_astro_axes_preserve_shared_top_labels():
    fig, axs = uplt.subplots(
        nrows=2,
        proj=[_make_test_wcs(), _make_test_wcs()],
    )
    axs.imshow(np.zeros((16, 16)), origin="lower")
    for ax in axs:
        ax.coords[0].set_ticklabel_position("t")
        ax.coords[0].set_axislabel_position("t")

    fig.canvas.draw()

    assert _ticklabel_position(axs[0].coords[0]) == ["t"]
    assert _axislabel_position(axs[0].coords[0]) == ["t"]
    assert not _ticklabel_position(axs[1].coords[0])
    assert not _axislabel_position(axs[1].coords[0])


def test_astro_axes_preserve_shared_right_labels():
    fig, axs = uplt.subplots(
        ncols=2,
        proj=[_make_test_wcs(), _make_test_wcs()],
    )
    axs.imshow(np.zeros((16, 16)), origin="lower")
    for ax in axs:
        ax.coords[1].set_ticklabel_position("r")
        ax.coords[1].set_axislabel_position("r")

    fig.canvas.draw()

    assert not _ticklabel_position(axs[0].coords[1])
    assert not _axislabel_position(axs[0].coords[1])
    assert _ticklabel_position(axs[1].coords[1]) == ["r"]
    assert _axislabel_position(axs[1].coords[1]) == ["r"]


def test_astro_axes_panels_preserve_explicit_top_right_labels():
    fig, axs = uplt.subplots(
        nrows=2,
        ncols=2,
        proj=[_make_test_wcs() for _ in range(4)],
    )
    axs.imshow(np.zeros((16, 16)), origin="lower")
    for ax in axs:
        ax.coords[0].set_ticklabel_position("t")
        ax.coords[0].set_axislabel_position("t")
        ax.coords[1].set_ticklabel_position("r")
        ax.coords[1].set_axislabel_position("r")

    pax_top = axs[0].panel("top")
    pax_right = axs[1].panel("right")
    fig.canvas.draw()

    assert not _ticklabel_position(axs[0].coords[0])
    assert not _axislabel_position(axs[0].coords[0])
    assert pax_top._is_ticklabel_on("labeltop")
    assert not pax_top._is_ticklabel_on("labelbottom")

    assert not _ticklabel_position(axs[1].coords[1])
    assert not _axislabel_position(axs[1].coords[1])
    assert pax_right._is_ticklabel_on("labelright")
    assert not pax_right._is_ticklabel_on("labelleft")


def _make_3d_wcs():
    wcs = WCS(naxis=3)
    wcs.wcs.crpix = [10.0, 10.0, 1.0]
    wcs.wcs.cdelt = [-0.01, 0.01, 1e6]
    wcs.wcs.crval = [180.0, 0.0, 1.4e9]
    wcs.wcs.ctype = ["RA---TAN", "DEC--TAN", "FREQ"]
    wcs.wcs.cunit = ["deg", "deg", "Hz"]
    return wcs


def test_grid_and_figure_format_and_add_subplot_kwargs():
    wcs = _make_test_wcs()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        fig, axs = uplt.subplots(ncols=2, proj=[wcs, wcs])
        axs.format(xlabel="RA", ylabel="Dec", xlim=(0, 20), ylim=(0, 20), grid=True)
        fig.format(suptitle="Astro Title")
        fig2 = uplt.figure()
        ax2 = fig2.add_subplot(111, projection=wcs, xlabel="RA direct")

    uplt_warnings = [
        str(w.message)
        for w in caught
        if issubclass(w.category, uplt.internals.UltraPlotWarning)
    ]
    assert not uplt_warnings, f"Unexpected UltraPlotWarnings: {uplt_warnings}"
    assert axs[0].get_xlabel() == "RA"
    assert axs[0].get_ylabel() == "Dec"
    assert axs[0].get_xlim() == (0.0, 20.0)
    assert _grid_style(axs[0].coords[0])["visible"] is True
    assert _grid_style(axs[0].coords[1])["visible"] is True
    assert ax2.get_xlabel() == "RA direct"
    uplt.close(fig)
    uplt.close(fig2)


def test_proj_kw_forwarding_slices_frame_and_aliases():
    from astropy.visualization.wcsaxes.frame import EllipticalFrame

    wcs2 = _make_test_wcs()
    wcs3 = _make_3d_wcs()

    fig1, ax1 = uplt.subplots(proj=wcs3, proj_kw={"slices": ("x", "y", 0)})
    assert isinstance(ax1[0], paxes.AstroAxes)
    assert ax1[0]._get_coord_helper("x") is ax1[0].coords[0]
    assert ax1[0]._get_coord_helper("y") is ax1[0].coords[1]
    uplt.close(fig1)

    fig2, ax2 = uplt.subplots(proj=wcs3, proj_kw={"slices": ("y", "x", 0)})
    assert isinstance(ax2[0], paxes.AstroAxes)
    assert ax2[0]._get_coord_helper("x") is ax2[0].coords[1]
    assert ax2[0]._get_coord_helper("y") is ax2[0].coords[0]
    ax2[0].format(xgrid=True, ygrid=False)
    assert _grid_style(ax2[0].coords[1])["visible"] is True
    assert _grid_style(ax2[0].coords[0])["visible"] is False
    uplt.close(fig2)

    fig3, ax3 = uplt.subplots(proj=wcs2, proj_kw={"frame_class": EllipticalFrame})
    assert isinstance(ax3[0], paxes.AstroAxes)
    assert isinstance(ax3[0].coords.frame, EllipticalFrame)
    uplt.close(fig3)

    fig4, ax4 = uplt.subplots(proj="astro", proj_kw={"wcs": wcs2})
    assert isinstance(ax4[0], paxes.AstroAxes)
    assert ax4[0].wcs is wcs2
    uplt.close(fig4)

    fig5, ax5 = uplt.subplots(proj="ultraplot_wcs", proj_kw={"wcs": wcs2})
    assert isinstance(ax5[0], paxes.AstroAxes)
    assert ax5[0].wcs is wcs2
    uplt.close(fig5)


def test_ape14_sliced_and_high_level_wcs_wrappers():
    from astropy.wcs.wcsapi import HighLevelWCSWrapper, SlicedLowLevelWCS

    wcs3 = _make_3d_wcs()
    sliced = SlicedLowLevelWCS(wcs3, slices=(0, slice(None), slice(None)))
    wrapped = HighLevelWCSWrapper(sliced)

    for wcs_obj in (sliced, wrapped):
        fig, axs = uplt.subplots(proj=wcs_obj)
        assert isinstance(axs[0], paxes.AstroAxes)
        axs[0].imshow(np.zeros((10, 10)))
        fig.canvas.draw()
        uplt.close(fig)


def test_grid_label_kw_frame_and_locator_formatting():
    from astropy import units as u

    wcs = _make_test_wcs()
    fig, axs = uplt.subplots(proj=wcs)
    ax = axs[0]

    # Setting xgridcolor without xgrid must NOT turn gridlines on.
    ax.format(xgrid=False)
    assert _grid_style(ax.coords[0])["visible"] is False
    ax.format(xgridcolor="red")
    assert _grid_style(ax.coords[0])["visible"] is False
    assert _grid_style(ax.coords[0])["edgecolor"] == "red"

    # Unified grid and gridcolor apply to both axes.
    ax.format(grid=True, gridcolor="blue")
    assert _grid_style(ax.coords[0])["visible"] is True
    assert _grid_style(ax.coords[1])["visible"] is True
    assert _grid_style(ax.coords[0])["edgecolor"] == "blue"
    assert _grid_style(ax.coords[1])["edgecolor"] == "blue"

    # A style-only update preserves an existing grid on every Astropy version.
    ax.format(xgridcolor="green")
    assert _grid_style(ax.coords[0])["visible"] is True
    assert _grid_style(ax.coords[0])["edgecolor"] == "green"
    assert _grid_style(ax.coords[1])["edgecolor"] == "blue"

    ax.format(grid=False, xgrid=True)
    assert _grid_style(ax.coords[0])["visible"] is True
    assert _grid_style(ax.coords[1])["visible"] is False

    ax.format(grid=False)
    assert _grid_style(ax.coords[0])["visible"] is False
    assert _grid_style(ax.coords[1])["visible"] is False

    # xlabel_kw without xlabel still applies styling.
    ax.set_xlabel("Initial RA")
    ax.format(xlabel_kw={"color": "green"})
    assert ax.get_xlabel() == "Initial RA"

    # edgecolor / linewidth propagate to coords.frame.
    ax.format(edgecolor="purple", linewidth=2.5)
    assert ax.coords.frame.get_color() == "purple"
    assert ax.coords.frame.get_linewidth() == pytest.approx(2.5)

    # Plain numeric iterable locator and Astropy Quantity locator both work.
    ax.format(xlocator=[359.5, 0.0, 0.5], ylocator=[-89.5, -89.0] * u.deg)
    fig.canvas.draw()
    uplt.close(fig)


def test_plot_axes_integration_and_astronomy_workflows(tmp_path):
    from astropy import units as u
    from astropy.coordinates import SkyCoord
    from astropy.visualization.wcsaxes import SphericalCircle

    wcs = _make_test_wcs()
    data = np.arange(400, dtype=float).reshape(20, 20)
    fig, axs = uplt.subplots(proj=wcs)
    ax = axs[0]

    # imshow uses UltraPlot default cmap ('Fire'), preserves origin='lower',
    # and supports inline colorbar='r'.
    im = ax.imshow(data, colorbar="r")
    assert im.origin == "lower"
    assert uplt.rc["image.cmap"].lower() in im.get_cmap().name.lower()

    # Explicit ax.colorbar and fig.colorbar work.
    cbar_ax = ax.colorbar(im, loc="b")
    assert cbar_ax is not None
    cbar_fig = fig.colorbar(im, loc="t")
    assert cbar_fig is not None

    # Contour / contourf with world transform work.
    yy, xx = np.mgrid[0:20, 0:20]
    world_ra, world_dec = wcs.all_pix2world(xx, yy, 0)
    cs = ax.contour(world_ra, world_dec, data, transform=ax.get_transform("icrs"))
    csf = ax.contourf(
        world_ra, world_dec, data, alpha=0.3, transform=ax.get_transform("icrs")
    )
    assert cs is not None and csf is not None

    # SphericalCircle, plot_coord, scatter_coord, get_coords_overlay work.
    coord = SkyCoord(ra=[0.0, 0.1] * u.deg, dec=[-89.8, -89.7] * u.deg, frame="icrs")
    ax.plot_coord(coord, color="cyan")
    ax.scatter_coord(coord, color="yellow")
    circle = SphericalCircle(
        (0.0 * u.deg, -89.8 * u.deg),
        0.1 * u.deg,
        edgecolor="white",
        facecolor="none",
        transform=ax.get_transform("icrs"),
    )
    ax.add_patch(circle)
    overlay = ax.get_coords_overlay("galactic")
    assert overlay is not None

    # Unshared panels and insets work without raising or turning on dummy ticks.
    pax_top = ax.panel("top", share=False)
    pax_right = ax.panel("right", share=False)
    iax = ax.inset([0.6, 0.6, 0.35, 0.35])
    iax.plot([0, 1], [0, 1])
    assert pax_top is not None and pax_right is not None
    fig.canvas.draw()
    uplt.close(fig)

    # All-sky AIT projection saves cleanly with bbox_inches="tight".
    ait = WCS(naxis=2)
    ait.wcs.crpix = [180.0, 90.0]
    ait.wcs.cdelt = [-1.0, 1.0]
    ait.wcs.crval = [0.0, 0.0]
    ait.wcs.ctype = ["RA---AIT", "DEC--AIT"]
    fig_ait, axs_ait = uplt.subplots(proj=ait)
    axs_ait[0].imshow(np.zeros((180, 360)))
    out = tmp_path / "allsky_ait.png"
    fig_ait.savefig(out, bbox_inches="tight")
    assert out.exists() and out.stat().st_size > 0
    uplt.close(fig_ait)


def test_different_sky_fields_and_scales_do_not_share():
    wcs_a = _make_test_wcs()
    wcs_a.wcs.crval = [150.0, 20.0]

    wcs_b = _make_test_wcs()
    wcs_b.wcs.crval = [210.0, -30.0]

    wcs_scale = _make_test_wcs()
    wcs_scale.wcs.crval = [150.0, 20.0]
    wcs_scale.wcs.cdelt = [-0.2, 0.2]

    for other_wcs in (wcs_b, wcs_scale):
        fig, axs = uplt.subplots(ncols=2, proj=[wcs_a, other_wcs])
        axs[0].imshow(np.zeros((20, 20)))
        axs[1].imshow(np.zeros((40, 40)))
        fig.canvas.draw()

        assert not axs[0].get_shared_y_axes().joined(axs[0], axs[1])
        assert _ticklabels_visible(axs[0].coords[1])
        assert _ticklabels_visible(axs[1].coords[1])
        assert axs[0].get_ylim() != axs[1].get_ylim()
        uplt.close(fig)


def test_set_axis_sharing_restores_astro_ticklabels():
    wcs = _make_test_wcs()
    fig, axs = uplt.subplots(ncols=2, proj=[wcs, wcs])
    axs.imshow(np.zeros((16, 16)))
    fig.canvas.draw()

    assert not _ticklabels_visible(axs[1].coords[1])
    fig.set_axis_sharing("y", ticklabels=False)
    fig.canvas.draw()

    assert _ticklabels_visible(axs[1].coords[1])
    assert not axs[1].yaxis.get_tick_params().get(axs[1]._label_key("labelleft"), False)
    uplt.close(fig)


def test_grid_command_result_length_mismatch_raises():
    wcs = _make_test_wcs()
    fig1, axs2 = uplt.subplots(ncols=2, proj=[wcs, wcs], share=0)
    fig2, axs3 = uplt.subplots(ncols=3, proj=[wcs, wcs, wcs], share=0)
    transforms_2 = axs2.get_transform("icrs")
    with pytest.raises(ValueError, match="Expected a result tuple of length 3, got 2"):
        axs3.plot([0, 1], [0, 1], transform=transforms_2)
    uplt.close(fig1)
    uplt.close(fig2)


def test_wcs_tick_and_label_styles_survive_draw():
    wcs = _make_test_wcs()
    wcs.wcs.crval = [180, -10]
    fig, ax = uplt.subplot(proj=wcs)
    ax.format(
        xlim=(0, 100),
        ylim=(0, 100),
        xlocator=4,
        xformatter="hh:mm",
        xtickminor=True,
        xticklen=6,
        xtickwidth=1.5,
        xtickcolor="purple",
        xtickdir="out",
        xticklabelpad=3,
        xticklabelcolor="red",
        xticklabelsize=9,
        xticklabelweight="bold",
        xlabel="Right ascension",
        xlabelpad=8,
        xlabelcolor="green",
        xlabelsize=12,
        xlabelweight="bold",
    )
    fig.canvas.draw()

    ra = ax.coords[0]
    # Astropy 7 moved the underlying artists to private attributes.
    ticks = ra._ticks if hasattr(ra, "_ticks") else ra.ticks
    labels = ra._ticklabels if hasattr(ra, "_ticklabels") else ra.ticklabels
    title = ra._axislabels if hasattr(ra, "_axislabels") else ra.axislabels
    assert ra.format_coord(180).startswith("12")
    assert ticks.get_ticksize() == 6
    assert ticks.get_linewidth() == 1.5
    assert ticks.get_color() == "purple"
    assert ticks.get_tick_out()
    assert ticks._display_minor_ticks
    assert labels.get_pad() == 3
    assert labels.get_color() == "red"
    assert labels.get_fontsize() == 9
    assert labels.get_weight() == "bold"
    assert ax.get_xlabel() == "Right ascension"
    assert title.get_color() == "green"
    assert title.get_fontsize() == 12
    assert title.get_weight() == "bold"
    uplt.close(fig)


def test_wcs_reversing_pixel_limits_is_idempotent():
    fig, ax = uplt.subplot(proj=_make_test_wcs())
    ax.format(xmin=10, xmax=40, ylim=(-5, 5), xreverse=True)
    ax.format(xreverse=True)
    assert ax.get_xlim() == (40, 10)
    assert ax.get_ylim() == (-5, 5)
    ax.format(xreverse=False, yreverse=True)
    assert ax.get_xlim() == (10, 40)
    assert ax.get_ylim() == (5, -5)
    uplt.close(fig)


def test_wcs_unsupported_tick_specs_explain_the_coordinate_api():
    fig, ax = uplt.subplot(proj=_make_test_wcs())
    with pytest.raises(TypeError, match="numeric or iterable tick locators"):
        ax.format(xlocator="auto")
    with pytest.raises(TypeError, match="string or callable tick formatters"):
        ax.format(yformatter=3)
    uplt.close(fig)


def _make_allsky_wcs(proj_code, *, dec=0.0, scale=1.0, unit=1):
    wcs = WCS(naxis=2)
    wcs.wcs.crpix = [180.5 / unit, 90.5 / unit]
    wcs.wcs.cdelt = [-scale * unit, scale * unit]
    wcs.wcs.crval = [0.0, dec]
    wcs.wcs.ctype = [f"RA---{proj_code}", f"DEC--{proj_code}"]
    wcs.wcs.cunit = ["deg", "deg"]
    wcs.wcs.set()
    return wcs


@pytest.mark.parametrize("proj_code", ["AIT", "MOL"])
def test_allsky_imshow_different_resolutions_do_not_falsely_share(proj_code):
    fig, (ax1, ax2) = uplt.subplots(
        ncols=2,
        proj=[_make_allsky_wcs(proj_code), _make_allsky_wcs(proj_code, unit=2)],
    )
    ax1.imshow(np.zeros((180, 360)))
    ax2.imshow(np.zeros((90, 180)))
    fig.canvas.draw()

    assert not ax1.get_shared_y_axes().joined(ax1, ax2)
    assert ax1.get_ylim() == pytest.approx((-0.5, 179.5))
    assert ax2.get_ylim() == pytest.approx((-0.5, 89.5))
    assert _ticklabels_visible(ax1.coords[1])
    assert _ticklabels_visible(ax2.coords[1])
    uplt.close(fig)


@pytest.mark.parametrize("proj_code", ["TAN", "AIT", "MOL"])
def test_identical_wcs_clones_preserve_sharing(proj_code):
    fig, (ax1, ax2) = uplt.subplots(
        ncols=2,
        proj=[_make_allsky_wcs(proj_code), _make_allsky_wcs(proj_code)],
    )
    ax1.imshow(np.zeros((180, 360)))
    ax2.imshow(np.zeros((180, 360)))
    fig.canvas.draw()

    assert ax1.get_shared_y_axes().joined(ax1, ax2)
    assert ax1._share_coord_signature("y") == ax2._share_coord_signature("y")
    assert ax1.get_ylim() == pytest.approx((-0.5, 179.5))
    assert _ticklabels_visible(ax1.coords[1])
    assert not _ticklabels_visible(ax2.coords[1])
    uplt.close(fig)


@pytest.mark.parametrize("proj_code", ["TAN", "AIT", "MOL"])
@pytest.mark.parametrize(
    "other_kwargs",
    [
        {"dec": 12.0},
        {"scale": 0.95},
        {"unit": 2},
    ],
)
def test_distinct_wcs_center_scale_halfsize_do_not_share(proj_code, other_kwargs):
    wcs_a = _make_allsky_wcs(proj_code)
    wcs_b = _make_allsky_wcs(proj_code, **other_kwargs)
    fig, (ax1, ax2) = uplt.subplots(ncols=2, proj=[wcs_a, wcs_b])
    ax1.set_ylim(-0.5, 179.5)
    ax2.set_ylim(-0.5, 89.5 if other_kwargs.get("unit") == 2 else 179.5)

    assert not ax1.get_shared_y_axes().joined(ax1, ax2)
    assert ax1._share_coord_signature("y") != ax2._share_coord_signature("y")
    assert ax1.get_ylim() == pytest.approx((-0.5, 179.5))
    uplt.close(fig)


def test_wcs_slices_discriminate_sharing():
    from astropy.wcs.wcsapi import SlicedLowLevelWCS

    wcs3 = _make_3d_wcs()

    # Different 3D slice indices via reset_wcs / proj_kw must not share.
    fig = uplt.figure()
    ax1 = fig.add_subplot(121, projection=wcs3, slices=("x", "y", 0))
    ax2 = fig.add_subplot(122, projection=wcs3, slices=("x", "y", 1))
    assert ax1._share_coord_signature("y") != ax2._share_coord_signature("y")
    uplt.close(fig)

    # Identical 3D slices share cleanly.
    fig_same, (s1, s2) = uplt.subplots(
        ncols=2,
        proj=[wcs3, wcs3],
        proj_kw={"slices": ("x", "y", 0)},
    )
    assert s1.get_shared_y_axes().joined(s1, s2)
    uplt.close(fig_same)

    # Wrapped APE-14 SlicedLowLevelWCS conservatively opts out of sharing.
    sliced0 = SlicedLowLevelWCS(wcs3, slices=(0, slice(None), slice(None)))
    sliced1 = SlicedLowLevelWCS(wcs3, slices=(1, slice(None), slice(None)))
    fig_diff, (a1, a2) = uplt.subplots(ncols=2, proj=[sliced0, sliced1])
    assert not a1.get_shared_y_axes().joined(a1, a2)
    assert a1._share_coord_signature("y") != a2._share_coord_signature("y")
    uplt.close(fig_diff)

    fig_eq, (b1, b2) = uplt.subplots(ncols=2, proj=[sliced0, sliced0])
    assert not b1.get_shared_y_axes().joined(b1, b2)
    assert b1._share_coord_signature("y") != b2._share_coord_signature("y")
    uplt.close(fig_eq)


def test_precision_scale_sip_distortion_and_frame_discriminate_sharing():
    from astropy.wcs import Sip

    def _make_fine_tan(unit=0.01):
        wcs = WCS(naxis=2)
        wcs.wcs.crval = [125.0, 34.0]
        wcs.wcs.crpix = [512.5, 512.5]
        wcs.wcs.cdelt = [-unit, unit]
        wcs.wcs.ctype = ["RA---TAN", "DEC--TAN"]
        wcs.wcs.set()
        return wcs

    def _make_sip(coeff):
        wcs = _make_fine_tan()
        wcs.wcs.ctype = ["RA---TAN-SIP", "DEC--TAN-SIP"]
        wcs.wcs.set()
        a_mat = np.zeros((3, 3))
        a_mat[2, 0] = coeff
        b_mat = a_mat.T.copy()
        wcs.sip = Sip(a_mat, b_mat, None, None, wcs.wcs.crpix)
        return wcs

    # Fine milliarcsecond pixel scale differences must not falsely share.
    fig_fine, (ax1, ax2) = uplt.subplots(
        ncols=2, proj=[_make_fine_tan(1e-7), _make_fine_tan(2e-7)]
    )
    assert not ax1.get_shared_y_axes().joined(ax1, ax2)
    uplt.close(fig_fine)

    # Modest and larger SIP distortion differences must not falsely share.
    for c1, c2 in ((5e-7, 2.5e-6), (4e-6, 2e-5)):
        fig_sip, (sx1, sx2) = uplt.subplots(
            ncols=2, proj=[_make_sip(c1), _make_sip(c2)]
        )
        assert not sx1.get_shared_y_axes().joined(sx1, sx2)
        uplt.close(fig_sip)

    # Identical SIP WCS clones still share cleanly.
    fig_sip_same, (ss1, ss2) = uplt.subplots(
        ncols=2, proj=[_make_sip(4e-6), _make_sip(4e-6)]
    )
    assert ss1.get_shared_y_axes().joined(ss1, ss2)
    uplt.close(fig_sip_same)

    # Different celestial frames (B1950 FK4 vs ICRS) must not falsely share.
    icrs = _make_fine_tan()
    fk4 = _make_fine_tan()
    fk4.wcs.radesys = "FK4"
    fk4.wcs.equinox = 1950.0
    fk4.wcs.set()
    fig_frame, (fx1, fx2) = uplt.subplots(ncols=2, proj=[icrs, fk4])
    assert not fx1.get_shared_y_axes().joined(fx1, fx2)
    uplt.close(fig_frame)


def test_invalid_or_missing_samples_fallback_to_unshareable():
    class _NaNTransform:
        def transform(self, pts):
            return np.full((len(pts), 2), np.nan)

    class _ErrorTransform:
        def transform(self, pts):
            raise ValueError("invalid sample")

    fig, (ax1, ax2) = uplt.subplots(
        ncols=2,
        proj=[_make_allsky_wcs("AIT"), _make_allsky_wcs("AIT")],
        share=0,
    )
    ax1.coords._transform = _NaNTransform()
    ax2.coords._transform = _NaNTransform()
    assert ax1._share_coord_signature("y") != ax2._share_coord_signature("y")

    ax1.coords._transform = _ErrorTransform()
    ax2.coords._transform = _ErrorTransform()
    assert ax1._share_coord_signature("y") != ax2._share_coord_signature("y")

    ax1.coords._transform = None
    ax2.coords._transform = None
    assert ax1._share_coord_signature("y") != ax2._share_coord_signature("y")
    uplt.close(fig)


@pytest.mark.parametrize("proj_code", ["TAN", "AIT", "MOL"])
def test_share_zero_opt_out_prevents_sharing_even_for_identical_wcs(proj_code):
    fig, (ax1, ax2) = uplt.subplots(
        ncols=2,
        proj=[_make_allsky_wcs(proj_code), _make_allsky_wcs(proj_code)],
        share=0,
    )
    ax1.imshow(np.zeros((180, 360)))
    ax2.imshow(np.zeros((90, 180)))
    fig.canvas.draw()

    assert not ax1.get_shared_y_axes().joined(ax1, ax2)
    assert ax1.get_ylim() == pytest.approx((-0.5, 179.5))
    assert ax2.get_ylim() == pytest.approx((-0.5, 89.5))
    assert _ticklabels_visible(ax1.coords[1])
    assert _ticklabels_visible(ax2.coords[1])
    uplt.close(fig)


def test_gridalpha_forwards_to_wcs_and_preserves_visibility_and_cartesian_routing():
    fig, ax = uplt.subplot(proj=_make_allsky_wcs("TAN"))
    ax.format(grid=True, gridcolor="red", gridalpha=0.16)
    for idx in (0, 1):
        style = _grid_style(ax.coords[idx])
        assert style["visible"] is True
        assert style["edgecolor"] == "red"
        assert style["alpha"] == pytest.approx(0.16)

    # Updating gridalpha while grid is off must not turn gridlines on.
    ax.format(grid=False)
    ax.format(gridalpha=0.25)
    for idx in (0, 1):
        style = _grid_style(ax.coords[idx])
        assert style["visible"] is False
        assert style["alpha"] == pytest.approx(0.25)
    uplt.close(fig)

    # Cartesian routing in mixed and standalone figures remains intact.
    fig_mix, axs = uplt.subplots(ncols=2, proj=["cartesian", _make_test_wcs()], share=0)
    axs.format(grid=True, gridalpha=0.22)
    fig_mix.canvas.draw()
    assert all(
        line.get_alpha() == pytest.approx(0.22) for line in axs[0].get_xgridlines()
    )
    assert _grid_style(axs[1].coords[0])["alpha"] == pytest.approx(0.22)
    assert _grid_style(axs[1].coords[1])["alpha"] == pytest.approx(0.22)
    uplt.close(fig_mix)

    fig_cart, ax_cart = uplt.subplot()
    with warnings.catch_warnings():
        warnings.simplefilter("error", uplt.internals.UltraPlotWarning)
        fig_cart.format(grid=True, gridalpha=0.33)
    assert all(
        line.get_alpha() == pytest.approx(0.33) for line in ax_cart.get_xgridlines()
    )
    uplt.close(fig_cart)
