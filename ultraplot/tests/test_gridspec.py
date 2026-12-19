import pytest
import numpy as np
import matplotlib.colors as mcolors

import ultraplot as uplt
from ultraplot.gridspec import SubplotGrid


def _singleton_axis(obj):
    if isinstance(obj, SubplotGrid):
        assert len(obj) == 1
        return obj[0]
    return obj


def test_grid_has_dynamic_methods():
    """
    Check that we can apply the methods to a SubplotGrid object.
    """
    fig, axs = uplt.subplots(nrows=1, ncols=2)
    for method in ("altx", "dualx", "twinx", "panel"):
        assert hasattr(axs, method)
        assert callable(getattr(axs, method))
        args = []
        if method == "dualx":
            # needs function argument
            args = ["linear"]
        subplotgrid = getattr(axs, method)(*args)
        assert isinstance(subplotgrid, SubplotGrid)
        assert len(subplotgrid) == 2


def test_altx_calls_all_axes_methods():
    """
    Check the return types of newly added methods such as altx, dualx, and twinx.
    """
    fig, axs = uplt.subplots(nrows=1, ncols=2)
    result = axs.altx()
    assert isinstance(result, SubplotGrid)
    assert len(result) == 2
    for ax in result:
        assert isinstance(ax, uplt.axes.Axes)


def test_missing_command_is_skipped_gracefully():
    """For missing commands, we should raise an error."""
    fig, axs = uplt.subplots(nrows=1, ncols=2)
    # Pretend we have a method that doesn't exist on these axes
    with pytest.raises(AttributeError):
        axs.nonexistent()


def test_docstring_injection():
    """
    @_apply_to_all should inject the docstring
    """
    fig, axs = uplt.subplots(nrows=1, ncols=2)
    doc = axs.altx.__doc__
    assert "for every axes in the grid" in doc
    assert "Returns" in doc


def test_subplot_repr():
    """
    Panels don't have a subplotspec, so they return "unknown" in their repr, but normal subplots should
    """
    fig, ax = uplt.subplots()
    panel = ax.panel("r")
    assert panel.get_subplotspec().__repr__() == "SubplotSpec(unknown)"
    assert (
        ax[0].get_subplotspec().__repr__()
        == "SubplotSpec(nrows=1, ncols=1, index=(0, 0))"
    )


def test_tight_layout_disabled():
    """
    Some methods are disabled in gridspec, such as tight_layout.
    This should raise a RuntimeErrror when called on a SubplotGrid.
    """
    fig, ax = uplt.subplots()
    gs = ax.get_subplotspec().get_gridspec()
    with pytest.raises(RuntimeError):
        gs.tight_layout(fig)


def test_gridspec_slicing():
    """
    Test various slicing methods on SubplotGrid, including 1D list/array indexing.
    """
    import numpy as np

    fig, axs = uplt.subplots(nrows=4, ncols=4)

    # Test 1D integer indexing
    assert axs[0].number == 1
    assert axs[15].number == 16

    # Test 1D slice indexing
    subset = axs[0:2]
    assert isinstance(subset, SubplotGrid)
    assert len(subset) == 2
    assert subset[0].number == 1
    assert subset[1].number == 2

    # Test 1D list indexing (Fix #1)
    subset_list = axs[[0, 5]]
    assert isinstance(subset_list, SubplotGrid)
    assert len(subset_list) == 2
    assert subset_list[0].number == 1
    assert subset_list[1].number == 6

    # Test 1D array indexing
    subset_array = axs[np.array([0, 5])]
    assert isinstance(subset_array, SubplotGrid)
    assert len(subset_array) == 2
    assert subset_array[0].number == 1
    assert subset_array[1].number == 6

    # Test 2D slicing (tuple of slices)
    # axs[0:2, :] -> Rows 0 and 1, all cols
    subset_2d = axs[0:2, :]
    assert isinstance(subset_2d, SubplotGrid)
    # 2 rows * 4 cols = 8 axes
    assert len(subset_2d) == 8

    # Test 2D mixed slicing (list in one dim) (Fix #2 related to _encode_indices)
    # axs[[0, 1], :] -> Row indices 0 and 1, all cols
    subset_mixed = axs[[0, 1], :]
    assert isinstance(subset_mixed, SubplotGrid)
    assert len(subset_mixed) == 8

    # Verify content
    # subset_mixed[0] -> Row 0, Col 0 -> Number 1
    # subset_mixed[4] -> Row 1, Col 0 -> Number 5 (since 4 cols per row)
    assert subset_mixed[0].number == 1
    assert subset_mixed[4].number == 5


def test_gridspec_spanning_slice_deduplicates_axes():
    import numpy as np

    fig, axs = uplt.subplots(np.array([[1, 1, 2], [3, 4, 5]]))

    # The first two slots in the top row refer to the same spanning subplot.
    ax = axs[0, :2]
    assert isinstance(ax, uplt.SubplotGrid)
    assert len(ax) == 1
    assert _singleton_axis(ax) is _singleton_axis(axs[0, 0])

    data = np.array([[0.1, 0.2], [0.4, 0.5], [0.7, 0.8]])
    ax.scatter(data[:, 0], data[:, 1], c="grey", label="data", legend=True)
    fig.canvas.draw()

    legend = ax.get_legend()
    assert legend is not None
    assert [t.get_text() for t in legend.texts] == ["data"]


def test_subplotgrid_format_title_creates_shared_subset_title():
    fig, axs = uplt.subplots(nrows=2, ncols=2)

    subset = axs[:, 0]
    subset.format(title="Shared title")
    fig.canvas.draw()

    title = next(iter(fig._subset_title_dict.values()))["artist"]
    assert title.get_text() == "Shared title"
    assert all(not ax.get_title() for ax in subset)

    x_expected, _ = fig._get_align_coord("top", list(subset), align="center")
    bbox = title.get_window_extent(fig._get_renderer()).transformed(
        fig.transFigure.inverted()
    )
    top = max(ax.get_position().y1 for ax in subset)
    assert np.isclose(title.get_position()[0], x_expected)
    assert bbox.y0 > top


def test_subplotgrid_format_title_uses_rc_defaults():
    with uplt.rc.context({"title.loc": "left"}):
        fig, axs = uplt.subplots(nrows=2, ncols=2)
        subset = axs[:, 0]
        subset.format(title="Shared title")
        fig.canvas.draw()

        title = next(iter(fig._subset_title_dict.values()))["artist"]
        x_expected, _ = fig._get_align_coord("top", list(subset), align="left")
        assert title.get_ha() == "left"
        assert np.isclose(title.get_position()[0], x_expected)


def test_subplotgrid_format_title_uses_format_rc_settings():
    fig, axs = uplt.subplots(nrows=2, ncols=2)
    subset = axs[:, 0]
    subset.format(title="Shared title", titlesize=22, titlecolor="red")
    fig.canvas.draw()

    title = next(iter(fig._subset_title_dict.values()))["artist"]
    assert title.get_fontsize() == 22
    assert np.allclose(mcolors.to_rgba(title.get_color()), mcolors.to_rgba("red"))


@pytest.mark.parametrize(
    ("loc", "ha"),
    [
        ("upper left", "left"),
        ("lower center", "center"),
        ("outer right", "right"),
    ],
)
def test_subplotgrid_format_title_accepts_standard_title_locations(loc, ha):
    fig, axs = uplt.subplots(nrows=2, ncols=2)
    subset = axs[:, 0]
    subset.format(title="Shared title", titleloc=loc)
    fig.canvas.draw()

    title = next(iter(fig._subset_title_dict.values()))["artist"]
    x_expected, _ = fig._get_align_coord("top", list(subset), align=ha)
    assert title.get_ha() == ha
    assert np.isclose(title.get_position()[0], x_expected)


def test_subplotgrid_format_title_matches_axes_title_top_gap():
    fig, axs = uplt.subplots(ncols=3)
    # Match text and font size to isolate placement from font metrics and
    # the distinct defaults for axes titles and shared Figure.text titles.
    axs[0].format(title="Shared", title_kw={"fontsize": 10})
    subset = axs[1:]
    subset.format(title="Shared", title_kw={"fontsize": 10})
    fig.canvas.draw()

    renderer = fig._get_renderer()
    single = axs[0]._title_dict["center"]
    shared = next(iter(fig._subset_title_dict.values()))["artist"]
    assert single.get_fontsize() == shared.get_fontsize()
    single_top = fig.transFigure.transform((0, axs[0].get_position().y1))[1]
    shared_top = fig.transFigure.transform((0, axs[1].get_position().y1))[1]
    single_gap = single.get_window_extent(renderer).y0 - single_top
    shared_gap = shared.get_window_extent(renderer).y0 - shared_top

    assert np.isclose(single_gap, shared_gap)


def test_subplotgrid_format_title_across_rows_does_not_inflate_hspace():
    fig_plain, axs_plain = uplt.subplots(ncols=4, nrows=2, refwidth=1)
    fig_plain.canvas.draw()
    plain_hspace = fig_plain.gridspec.hspace_total[0]

    fig, axs = uplt.subplots(ncols=4, nrows=2, refwidth=1)
    subset = axs[:, :3]
    subset.format(title="A test title")
    fig.canvas.draw()

    title = next(iter(fig._subset_title_dict.values()))["artist"]
    bbox = title.get_window_extent(fig._get_renderer()).transformed(
        fig.transFigure.inverted()
    )
    top = max(ax.get_position().y1 for ax in subset[:3])

    assert bbox.y0 > top
    assert fig.gridspec.hspace_total[0] < plain_hspace + 0.2


def test_subplotgrid_format_title_allows_vertical_alignment_override():
    fig, axs = uplt.subplots(nrows=2, ncols=2)
    subset = axs[:, 0]
    subset.format(title="Shared title", title_kw={"va": "bottom"})
    fig.canvas.draw()

    title = next(iter(fig._subset_title_dict.values()))["artist"]
    assert title.get_va() == "bottom"


def test_subplotgrid_format_title_clears_bottom_colorbar_panels():
    fig, axs = uplt.subplots(nrows=2, ncols=2, refwidth=2.5, share=False)
    data = np.random.random((10, 10))
    top = axs[:2]
    top[0].contourf(data, colorbar="b")
    top[1].pcolormesh(data, colorbar="b")
    bottom = axs[2:]
    bottom.format(title="Shared title")
    fig.canvas.draw()

    renderer = fig._get_renderer()
    title = next(iter(fig._subset_title_dict.values()))["artist"]
    title_bbox = title.get_window_extent(renderer)
    panel_y0 = min(
        panel.get_tightbbox(renderer).y0
        for ax in top
        for panel in ax._panel_dict["bottom"]
    )
    assert title_bbox.y1 <= panel_y0


def test_subplotgrid_set_title_still_applies_per_axes():
    fig, axs = uplt.subplots(nrows=1, ncols=2)

    titles = axs[:].set_title("Shared title")

    assert isinstance(titles, tuple)
    assert len(titles) == 2
    assert [ax.get_title() for ax in axs] == ["Shared title", "Shared title"]


def test_return_type_after_indexing():
    """
    Inexing should always return a SubplotGrid even if we have 1 element
    """
    fig, axs = uplt.subplots(ncols=2, nrows=2)
    assert isinstance(axs[1, 0:], uplt.SubplotGrid)
    assert len(axs[1, 0:]) == 2

    assert isinstance(axs[1, 1:], uplt.SubplotGrid)
    assert len(axs[1, 1:]) == 1


def test_update_figsize_pixel_ceil_ignores_float_ulp_noise():
    """
    Reference-driven figsize pixel-ceil snapping should not jump by a full pixel
    when binary floating-point addition overshoots an exact integer by a few ULPs
    (e.g. 3.90 * 100 -> 390.00000000000006), while still rounding genuine
    fractional pixels upward.
    """
    fig, _ = uplt.subplots(
        nrows=2,
        refwidth=2.5,
        refaspect=2.0,
        dpi=100,
        tight=False,
    )
    gs = fig.gridspec
    # Exact mathematical height = 2 * 1.25 + (13 + 13 + 22) / 48 = 3.50 in,
    # with float64 addition overshoot (+5e-16 in -> 350.00000000000006 px).
    gs._top = 13 / 48
    gs._bottom = 13 / 48
    gs._hspace_total = [22 / 48 + 5e-16]
    _, figheight = gs._update_figsize()
    assert figheight == pytest.approx(3.50, abs=1e-12)

    # Genuine fractional pixel overshoot still rounds upward via ceil.
    gs._hspace_total = [22 / 48 + 0.002]
    _, figheight2 = gs._update_figsize()
    assert figheight2 == pytest.approx(3.51, abs=1e-12)
    uplt.close(fig)
