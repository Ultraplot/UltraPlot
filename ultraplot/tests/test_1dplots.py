#!/usr/bin/env python3
"""
Test 1D plotting overrides.
"""

import warnings

import numpy as np
import numpy.ma as ma
import pandas as pd
import pytest

import ultraplot as uplt


def test_bar_relative_width_by_default_external_and_internal():
    """
    Bars use relative widths by default regardless of external mode.
    """
    x = [0, 10]
    h = [1, 2]

    # Internal (external=False): relative width scales with step size
    fig, ax = uplt.subplots()
    ax.set_external(False)
    bars_int = ax.bar(x, h)
    w_int = [r.get_width() for r in bars_int.patches]

    # External (external=True): same default relative behavior
    fig, ax = uplt.subplots()
    ax.set_external(True)
    bars_ext = ax.bar(x, h)
    w_ext = [r.get_width() for r in bars_ext.patches]

    # With step=10, expect ~ 0.8 * 10 = 8
    assert pytest.approx(w_int[0], rel=1e-6) == 8.0
    assert pytest.approx(w_ext[0], rel=1e-6) == 0.8


def test_bar_absolute_width_manual_override():
    """
    Users can force absolute width by passing absolute_width=True.
    """
    x = [0, 10]
    h = [1, 2]

    fig, ax = uplt.subplots()
    bars_abs = ax.bar(x, h, absolute_width=True)
    w_abs = [r.get_width() for r in bars_abs.patches]

    # Absolute width should be the raw width (default 0.8) in data units
    assert pytest.approx(w_abs[0], rel=1e-6) == 0.8


def test_sticky_edges_rc_and_attribute():
    """
    Sticky edges for line and area plots can be disabled globally with the
    ``axes.sticky_edges`` setting or per-axes with ``use_sticky_edges``.
    See https://github.com/Ultraplot/UltraPlot/issues/631.
    """
    x = y = np.arange(10.0)

    # Default: sticky edges enabled, no padding
    fig, axs = uplt.subplots()
    ax = axs[0]
    assert ax.use_sticky_edges is True
    ax.plot(x, y)
    assert np.allclose(ax.get_xlim(), (0, 9))

    # Disabled globally via rc setting
    with uplt.rc.context({"axes.sticky_edges": False}):
        fig, axs = uplt.subplots()
        ax = axs[0]
        assert ax.use_sticky_edges is False
        ax.plot(x, y)
        xmin, xmax = ax.get_xlim()
        assert xmin < 0 and xmax > 9

        # plotx, area, and vlines also respect the setting
        fig, axs = uplt.subplots(nrows=3)
        axs[0].plotx(y, x)
        ymin, ymax = axs[0].get_ylim()
        assert ymin < 0 and ymax > 9
        axs[1].area(x, y)
        xmin, xmax = axs[1].get_xlim()
        assert xmin < 0 and xmax > 9
        axs[2].vlines(x, 0, y)
        ymin, ymax = axs[2].get_ylim()
        assert ymin < 0 and ymax > 9

    # Setting is restored after the context exits
    fig, axs = uplt.subplots()
    assert axs[0].use_sticky_edges is True

    # Disabled per-axes via attribute
    fig, axs = uplt.subplots()
    ax = axs[0]
    ax.use_sticky_edges = False
    ax.plot(x, y)
    xmin, xmax = ax.get_xlim()
    assert xmin < 0 and xmax > 9

    # Attribute values are validated as booleans
    ax.use_sticky_edges = "true"
    assert ax.use_sticky_edges is True
    with pytest.raises(ValueError):
        ax.use_sticky_edges = "bogus"


import pytest


@pytest.mark.mpl_image_compare
def test_auto_reverse(rng):
    """
    Test enabled and disabled auto reverse.
    """
    x = np.arange(10)[::-1]
    y = np.arange(10)
    z = rng.random((10, 10))
    fig, axs = uplt.subplots(ncols=2, nrows=3, share=0)
    # axs[0].format(xreverse=False)  # should fail
    axs[0].plot(x, y)
    axs[1].format(xlim=(0, 9))  # manual override
    axs[1].plot(x, y)
    axs[2].plotx(x, y)
    axs[3].format(ylim=(0, 9))  # manual override
    axs[3].plotx(x, y)
    axs[4].pcolor(x, y[::-1], z)
    axs[5].format(xlim=(0, 9), ylim=(0, 9))  # manual override!
    axs[5].pcolor(x, y[::-1], z)
    fig.format(suptitle="Auto-reverse test", collabels=["reverse", "fixed"])
    return fig


@pytest.mark.mpl_image_compare
def test_cmap_cycles(rng):
    """
    Test sampling of multiple continuous colormaps.
    """
    cycle = uplt.Cycle(
        "Boreal",
        "Grays",
        "Fire",
        "Glacial",
        "yellow",
        left=[0.4] * 5,
        right=[0.6] * 5,
        samples=[3, 4, 5, 2, 1],
    )
    fig, ax = uplt.subplots()
    data = rng.random((10, len(cycle))).cumsum(axis=1)
    data = pd.DataFrame(data, columns=list("abcdefghijklmno"))
    ax.plot(data, cycle=cycle, linewidth=2, legend="b")
    return fig


@pytest.mark.mpl_image_compare
def test_column_iteration(rng):
    """
    Test scatter column iteration.
    """
    fig, axs = uplt.subplots(ncols=2)
    axs[0].plot(rng.random((5, 5)), rng.random((5, 5)), lw=5)
    axs[1].scatter(
        rng.random((5, 5)),
        rng.random((5, 5)),
        rng.random((5, 5)),
        rng.random((5, 5)),
    )
    return fig


@pytest.mark.parametrize("method", ["bar", "barh"])
def test_bar_stack(method):
    """Each column starts at the preceding columns' sum at the same position."""
    fig, ax = uplt.subplots()
    positions = np.array([1, 2, 3])
    values = np.array([[1, 2, 3], [4, 2, 1], [2, 3, 4]])
    original = values.copy()
    containers = getattr(ax, method)(positions, values, stacked=True)

    assert len(containers) == values.shape[1]
    for column, container in enumerate(containers):
        assert len(container.patches) == len(positions)
        bottoms, heights, centers = [], [], []
        for patch in container.patches:
            if method == "bar":
                bottoms.append(patch.get_y())
                heights.append(patch.get_height())
                centers.append(patch.get_x() + patch.get_width() / 2)
            else:
                bottoms.append(patch.get_x())
                heights.append(patch.get_width())
                centers.append(patch.get_y() + patch.get_height() / 2)
        np.testing.assert_allclose(bottoms, values[:, :column].sum(axis=1))
        np.testing.assert_allclose(heights, values[:, column])
        np.testing.assert_allclose(centers, positions)
    np.testing.assert_array_equal(values, original)
    fig.canvas.draw()


@pytest.mark.mpl_image_compare
def test_bar_width(rng):
    """
    Test relative and absolute widths.
    """
    fig, axs = uplt.subplots(ncols=3)
    x = np.arange(10)
    y = rng.random((10, 2))
    for i, ax in enumerate(axs):
        ax.bar(x * (2 * i + 1), y, width=0.8, absolute_width=i == 1)
    return fig


def test_bar_scalar_bottom():
    """
    Regression for #731: pandas dispatches Series.plot(kind="barh") via
    matplotlib with a scalar ``bottom`` (or ``left``), which previously hit
    ``AttributeError: 'int' object has no attribute 'size'`` inside
    ``_inbounds_xylim``.
    """
    # Direct scalar `bottom` / `left`
    fig, ax = uplt.subplots()
    ax.bar([1, 2, 3], [4, 5, 6], bottom=0)
    ax.barh([1, 2, 3], [4, 5, 6], left=0)

    # The original failing reproducer from the issue
    series = pd.Series({"a": 1, "b": 2, "c": 3})
    fig, ax = uplt.subplots()
    series.plot(kind="barh", ax=ax[0])


@pytest.mark.mpl_image_compare
def test_bar_vectors():
    """
    Test vector arguments to bar plots.
    """
    facecolors = np.repeat(0.1, 3) * np.arange(1, 11)[:, None]
    fig, ax = uplt.subplots()
    ax.bar(
        np.arange(10),
        np.arange(1, 11),
        linewidth=3,
        edgecolor=[f"gray{i}" for i in range(9, -1, -1)],
        alpha=np.linspace(0.1, 1, 10),
        hatch=[None, "//"] * 5,
    )
    return fig


@pytest.mark.mpl_image_compare
def test_boxplot_colors(rng):
    """
    Test box colors and cycle colors.
    """
    fig = uplt.figure(share=False)
    ax = fig.subplot(221)
    box_data = rng.uniform(-3, 3, size=(1000, 5))
    violin_data = rng.normal(0, 1, size=(1000, 5))
    ax.box(box_data, fillcolor=["red", "blue", "green", "orange", "yellow"])
    ax = fig.subplot(222)
    ax.violin(
        violin_data,
        cycle=["gray1", "gray7"],
        hatches=[None, "//", None, None, "//"],
        means=True,
        barstds=2,
    )  # noqa: E501
    ax = fig.subplot(223)
    ax.boxh(box_data, cycle="pastel2")
    ax = fig.subplot(224)
    ax.violinh(violin_data, cycle="pastel1")
    return fig


@pytest.mark.mpl_image_compare
def test_boxplot_vectors(rng):
    """
    Test vector property arguments.
    """
    coords = (0.5, 1, 2)
    counts = (10, 20, 100)
    labels = ["foo", "bar", "baz"]
    datas = []
    for count in counts:
        data = rng.random(count)
        datas.append(data)
    datas = np.array(datas, dtype=object)
    assert len(datas) == len(coords)
    fig, ax = uplt.subplot(refwidth=3)
    cycle = uplt.Cycle("538")
    ax.boxplot(
        coords,
        datas,
        lw=2,
        notch=False,
        whis=(10, 90),
        fillalpha=[0.5, 0.5, 1],
        cycle=cycle,
        hatch=[None, "//", "**"],
        boxlw=[2, 1, 1],
    )
    ax.format(xticklabels=labels)
    return fig


@pytest.mark.parametrize("method", ["box", "boxh", "boxplot", "boxploth"])
@pytest.mark.parametrize("marker_key", ["m", "marker", "markers"])
@pytest.mark.parametrize("size_key", ["ms", "s", "markersize", "markersizes"])
def test_boxplot_marker_and_markersize_aliases(method, marker_key, size_key):
    data = np.r_[np.linspace(0.0, 1.0, 10), 10.0]
    fig, ax = uplt.subplots()
    artists = getattr(ax, method)(1, data, **{marker_key: "o", size_key: 8})
    assert artists["fliers"][0].get_marker() == "o"
    assert artists["fliers"][0].get_markersize() == pytest.approx(8.0)
    fig.canvas.draw()
    uplt.close(fig)


def test_boxplot_marker_units_sequences_and_custom_markers(rng):
    data = np.column_stack([np.r_[rng.random(10), 10.0], np.r_[rng.random(10), -10.0]])

    fig, ax = uplt.subplots()
    artists = ax.box([1, 2], data, m=["o", "x"], ms=[5, "10pt"])
    assert [flier.get_marker() for flier in artists["fliers"]] == ["o", "x"]
    assert [flier.get_markersize() for flier in artists["fliers"]] == pytest.approx(
        [5.0, 10.0]
    )
    fig.canvas.draw()
    uplt.close(fig)

    # Single polygon vertex array and tuple marker specs must not be indexed per box
    verts = [(0.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    fig, ax = uplt.subplots()
    artists = ax.box(1, data[:, 0], m=verts, ms="6pt")
    assert artists["fliers"][0].get_marker() == verts
    assert artists["fliers"][0].get_markersize() == pytest.approx(6.0)
    fig.canvas.draw()
    uplt.close(fig)

    fig, ax = uplt.subplots()
    artists = ax.box(1, data[:, 0], m=(3, 0, 45))
    assert artists["fliers"][0].get_marker() == (3, 0, 45)
    fig.canvas.draw()
    uplt.close(fig)


def test_boxplot_marker_alias_conflicts_raise():
    data = np.linspace(0.0, 1.0, 10)
    fig, ax = uplt.subplots()
    with pytest.raises(TypeError, match="aliases"):
        ax.box(1, data, m="o", marker="x")
    with pytest.raises(TypeError, match="aliases"):
        ax.box(1, data, ms=5, markersize=8)
    uplt.close(fig)


@pytest.mark.mpl_image_compare
def test_histogram_types(rng):
    """
    Test the different histogram types using basic keywords.
    """
    fig, axs = uplt.subplots(ncols=2, nrows=2, share=False)
    data = rng.normal(size=(100, 5))
    data += np.arange(5)
    kws = ({"stack": 0}, {"stack": 1}, {"fill": 0}, {"fill": 1, "alpha": 0.5})
    for ax, kw in zip(axs, kws):
        ax.hist(data, ec="k", **kw)
    return fig


def test_hist_kde_lines(rng):
    """
    Test the kde overlay drawn by hist.
    """
    pytest.importorskip("scipy")
    data = rng.normal(size=200)
    # No kde line unless kde=True
    fig, ax = uplt.subplot()
    ax.hist(data, bins=20)
    assert len(ax.lines) == 0
    ax.hist(data, bins=20, kde=False)
    assert len(ax.lines) == 0
    # One kde line spanning the data range, sampled at the default resolution
    ax.hist(data, bins=20, kde=True)
    assert len(ax.lines) == 1
    line = ax.lines[-1]
    assert line.get_xdata().size == uplt.rc["kde.points"]
    assert line.get_ydata().size == uplt.rc["kde.points"]
    assert line.get_xdata()[0] == pytest.approx(data.min())
    assert line.get_xdata()[-1] == pytest.approx(data.max())
    # Another line with a custom resolution and density=True
    ax.hist(data, bins=20, kde=True, density=True, kde_kw={"points": 150})
    density_line = ax.lines[-1]
    assert density_line.get_xdata().size == 150
    assert density_line.get_ydata().size == 150
    # The default curve tracks the bin counts, the density curve integrates to 1
    assert line.get_ydata().max() > 1.0
    assert density_line.get_ydata().max() <= 1.0
    area = np.trapezoid(density_line.get_ydata(), density_line.get_xdata())
    assert area == pytest.approx(1.0, rel=1e-2)
    uplt.close(fig)


def test_hist_kde_points_rc(rng):
    """
    Test that the kde resolution follows the rc setting and that an explicit
    keyword still wins over it.
    """
    pytest.importorskip("scipy")
    data = rng.normal(size=200)
    with uplt.rc.context({"kde.points": 57}):
        fig, ax = uplt.subplots()
        ax.hist(data, bins=20, kde=True)
        assert ax.lines[-1].get_xdata().size == 57
        ax.hist(data, bins=20, kde=True, kde_kw={"points": 21})
        assert ax.lines[-1].get_xdata().size == 21
        uplt.close(fig)
    # Ridgeline reads the same setting
    with uplt.rc.context({"kde.points": 64}):
        fig, ax = uplt.subplots()
        ax.ridgeline([rng.normal(i, 1, 300) for i in range(3)], fill=False)
        assert ax.lines[0].get_xdata().size == 64
        uplt.close(fig)


def test_hist_kde_points_alias(rng):
    """
    Test that 'stepsize' remains accepted as an alias for 'points'.
    """
    pytest.importorskip("scipy")
    data = rng.normal(size=200)
    fig, ax = uplt.subplots()
    ax.hist(data, bins=20, kde=True, kde_kw={"stepsize": 42})
    assert ax.lines[-1].get_xdata().size == 42
    uplt.close(fig)


def test_hist_kde_line_style(rng):
    """
    Test that leftover kde_kw keys style the kde line and that the line
    otherwise inherits the color of its histogram.
    """
    pytest.importorskip("scipy")
    data = rng.normal(size=(100, 3))
    fig, ax = uplt.subplots()
    obj = ax.hist(data, bins=20, kde=True)
    assert len(ax.lines) == 3
    for line, container in zip(ax.lines, obj[2]):
        assert np.allclose(line.get_color(), container[0].get_facecolor()[:3])
    ax.hist(data[:, 0], bins=20, kde=True, kde_kw={"color": "k", "ls": "--"})
    assert ax.lines[-1].get_linestyle() == "--"
    assert uplt.colors.to_rgba(ax.lines[-1].get_color()) == uplt.colors.to_rgba("k")
    uplt.close(fig)


def test_hist_kde_stacked(rng):
    """
    Test that stacked histograms accumulate their kde lines.
    """
    pytest.importorskip("scipy")
    data = rng.normal(size=(100, 3))
    fig, ax = uplt.subplots()
    ax.hist(data, bins=20, kde=True, stack=True)
    assert len(ax.lines) == 3
    # Stacked curves share one grid and increase monotonically
    xs = [line.get_xdata() for line in ax.lines]
    assert all(np.allclose(x, xs[0]) for x in xs)
    ys = [line.get_ydata() for line in ax.lines]
    assert np.all(ys[1] >= ys[0]) and np.all(ys[2] >= ys[1])
    uplt.close(fig)


def test_hist_kde_multiple_columns(rng):
    """
    Test data with multiple columns
    """
    pytest.importorskip("scipy")
    data = rng.normal(size=(100, 3))
    fig, ax = uplt.subplots()
    ax.hist(data, bins=20, kde=True)
    assert len(ax.lines) == 3
    uplt.close(fig)


def test_hist_kde_orientation(rng):
    """
    Test when orientation='horizontal'
    """
    pytest.importorskip("scipy")
    data = rng.normal(size=200)
    fig, ax = uplt.subplots()
    ax.hist(data, bins=20, kde=True, orientation="horizontal")
    line = ax.lines[0]
    assert line.get_ydata()[0] == pytest.approx(data.min())
    assert line.get_ydata()[-1] == pytest.approx(data.max())
    uplt.close(fig)


def test_hist_kde_nan_and_weights(rng):
    """
    Test that non-finite values are dropped and weights are shared with hist.
    """
    pytest.importorskip("scipy")
    data = rng.normal(size=200)
    data[::10] = np.nan
    fig, ax = uplt.subplots()
    ax.hist(data, bins=20, kde=True)
    line = ax.lines[-1]
    assert np.all(np.isfinite(line.get_ydata()))
    assert line.get_xdata()[0] == pytest.approx(np.nanmin(data))
    # Weighted counts scale the curve by the total weight rather than the count
    ax.hist(data, bins=20, kde=True, weights=np.full(data.size, 2.0))
    assert ax.lines[-1].get_ydata().max() > 1.5 * line.get_ydata().max()
    uplt.close(fig)


def test_hist_kde_requires_variation(rng):
    """
    Test that a degenerate distribution raises a helpful error.
    """
    pytest.importorskip("scipy")
    fig, ax = uplt.subplots()
    with pytest.raises(ValueError, match="zero variance"):
        ax.hist(np.ones(50), bins=5, kde=True)
    uplt.close(fig)


@pytest.mark.mpl_image_compare
def test_invalid_plot(rng):
    """
    Test lines with missing or invalid values.
    """
    fig, axs = uplt.subplots(ncols=2)
    data = rng.normal(size=(100, 5))
    for j in range(5):
        data[:, j] = np.sort(data[:, j])
        data[: 19 * (j + 1), j] = np.nan
        # data[:20, :] = np.nan
    data_masked = ma.masked_invalid(data)  # should be same result
    for ax, dat in zip(axs, (data, data_masked)):
        ax.plot(dat, cycle="538", lw=3)
    return fig


@pytest.mark.mpl_image_compare
def test_invalid_dist(rng):
    """
    Test distributions with missing or invalid data.
    """
    fig, axs = uplt.subplots(ncols=2, nrows=2)
    data = rng.normal(size=(100, 5))
    for i in range(5):  # test uneven numbers of invalid values
        data[: 10 * (i + 1), :] = np.nan
    data_masked = ma.masked_invalid(data)  # should be same result
    for ax, dat in zip(axs[:2], (data, data_masked)):
        ax.violin(dat, means=True)
    for ax, dat in zip(axs[2:], (data, data_masked)):
        ax.box(dat)
    return fig


@pytest.mark.mpl_image_compare
def test_pie_charts():
    """
    Test basic pie plots. No examples in user guide right now.
    """
    with uplt.rc.context({"inlineformat": "svg"}):
        labels = ["foo", "bar", "baz", "biff", "buzz"]
        array = np.arange(1, 6)
        data = pd.Series(array, index=labels)
        fig, ax = uplt.subplots(ncols=2)
        ax[0].pie(array, edgefix=True, labels=labels, ec="k", cycle="reds")
        ax[1].pie(data, ec="k", cycle="blues")
    return fig


@pytest.mark.mpl_image_compare
def test_parametric_labels(rng):
    """
    Test parametric plot with labels.
    """
    with uplt.rc.context({"inlineformat": "svg"}):
        fig, ax = uplt.subplots()
        ax.parametric(
            rng.random(5),
            c=list("abcde"),
            lw=20,
            colorbar="b",
            cmap_kw={"left": 0.2},
        )
    return fig


@pytest.mark.mpl_image_compare
def test_parametric_colors(rng):
    """
    Test color input arguments. Should be able to make monochromatic
    plots for case where we want `line` without sticky x/y edges.
    """
    fig, axs = uplt.subplots(ncols=2, nrows=2)
    colors = (
        [(0, 1, 1), (0, 1, 0), (1, 0, 0), (0, 0, 1), (1, 1, 0)],
        ["b", "r", "g", "m", "c", "y"],
        "black",
        (0.5, 0.5, 0.5),
    )
    for ax, color in zip(axs, colors):
        ax.parametric(
            rng.random(5),
            rng.random(5),
            linewidth=2,
            label="label",
            color=color,
            colorbar="b",
            legend="b",
        )
    return fig


@pytest.mark.mpl_image_compare
def test_scatter_args(rng):
    """
    Test diverse scatter keyword parsing and RGB scaling.
    """
    x, y = rng.standard_normal(50), rng.standard_normal(50)
    data = rng.random((50, 3))
    fig, axs = uplt.subplots(ncols=4, share=0)
    ax = axs[0]
    ax.scatter(x, y, s=80, fc="none", edgecolors="r")
    ax = axs[1]
    ax.scatter(data, c=data, cmap="reds")  # column iteration
    ax = axs[2]
    with pytest.warns(uplt.internals.UltraPlotWarning) as record:
        ax.scatter(data[:, 0], c=data, cmap="reds")  # actual colors
    assert len(record) == 1
    ax = axs[3]
    ax.scatter(data, mean=True, shadestd=1, barstd=0.5)  # distribution
    ax.format(xlim=(-0.1, 2.1))
    return fig


@pytest.mark.mpl_image_compare
def test_scatter_edgecolor_single_row():
    """
    Test that edgecolor is properly handled for single-row DataFrame input.
    This is a regression test for issue #324.
    """
    import pandas as pd

    # Create test data
    df_multi = pd.DataFrame({"x": [1, 2], "y": [1, 2], "sizes": [300, 300]})
    df_single = pd.DataFrame({"x": [2], "y": [2], "sizes": [300]})

    fig, axs = uplt.subplots(ncols=3, share=0)

    # Test multiple rows with alpha
    result1 = axs[0].scatter(
        "x", "y", s="sizes", data=df_multi, fc="red8", ec="none", alpha=1
    )

    # Test single row with alpha (the problematic case)
    result2 = axs[1].scatter(
        "x", "y", s="sizes", data=df_single, fc="red8", ec="none", alpha=1
    )

    # Test single row without alpha
    result3 = axs[2].scatter("x", "y", s="sizes", data=df_single, fc="red8", ec="none")

    # Verify that edgecolors are correctly set to no edges for all cases
    # An empty array means no edges (which is what 'none' should produce)
    assert len(result1.get_edgecolors()) == 0, "Multiple rows should have no edges"
    assert (
        len(result2.get_edgecolors()) == 0
    ), "Single row with alpha should have no edges"
    assert (
        len(result3.get_edgecolors()) == 0
    ), "Single row without alpha should have no edges"

    return fig


def test_scatter_numeric_c_honors_cmap():
    """
    Numeric 1D ``c`` arrays should be treated as scalar data for colormapping.
    """
    fig, ax = uplt.subplots()
    values = np.array([0.1, 0.2, 0.3, 0.4])
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        obj = ax.scatter(
            [1.0, 2.0, 3.0, 4.0],
            [1.0, 2.0, 3.0, 4.0],
            c=values,
            cmap="turbo",
        )
    messages = [str(item.message) for item in caught]
    assert not any("Ignoring unused keyword arg(s)" in message for message in messages)
    assert "turbo" in obj.get_cmap().name
    np.testing.assert_allclose(obj.get_array(), values)


@pytest.mark.mpl_image_compare
def test_scatter_inbounds():
    """
    Test in-bounds scatter plots.
    """
    fig, axs = uplt.subplots(ncols=2, share=False)
    N = 100
    fig.format(xlim=(0, 20))
    for i, ax in enumerate(axs):
        c = ax.scatter(np.arange(N), np.arange(N), c=np.arange(N), inbounds=bool(i))
        ax.colorbar(c, loc="b")
    return fig


@pytest.mark.mpl_image_compare
def test_scatter_alpha(rng):
    """
    Test behavior with multiple alpha values.
    """
    fig, ax = uplt.subplots()
    data = rng.random(10)
    alpha = np.linspace(0.1, 1, data.size)
    ax.scatter(data, alpha=alpha)
    ax.scatter(data + 1, c=np.arange(data.size), cmap="BuRd", alpha=alpha)
    ax.scatter(data + 2, color="k", alpha=alpha)
    ax.scatter(data + 3, color=[f"red{i}" for i in range(data.size)], alpha=alpha)
    return fig


def test_scatter_size_aliases_are_areas():
    """
    Scatter preserves existing area semantics for all size aliases.
    """
    fig, ax = uplt.subplots()
    try:
        s = ax.scatter([0], [0], s=30)
        size = ax.scatter([1], [0], size=30)
        sizes = ax.scatter([2], [0], sizes=30)
        ms = ax.scatter([3], [0], ms=30)
        markersize = ax.scatter([4], [0], markersize=30)

        assert s.get_sizes()[0] == pytest.approx(30)
        assert size.get_sizes()[0] == pytest.approx(30)
        assert sizes.get_sizes()[0] == pytest.approx(30)
        assert ms.get_sizes()[0] == pytest.approx(30)
        assert markersize.get_sizes()[0] == pytest.approx(30)
    finally:
        uplt.close(fig)


def test_scatter_cycle_markersize_is_area():
    fig, ax = uplt.subplots()
    try:
        cycle = uplt.Cycle(marker=["o"], markersize=[30])
        obj = ax.scatter([0], [0], cycle=cycle)
        assert obj.get_sizes()[0] == pytest.approx(30)
    finally:
        uplt.close(fig)


@pytest.mark.mpl_image_compare
def test_scatter_cycle(rng):
    """
    Test scatter property cycling.
    """
    fig, ax = uplt.subplots()
    cycle = uplt.Cycle(
        "538",
        marker=["X", "o", "s", "d"],
        sizes=[20, 100],
        edgecolors=["r", "k"],
    )
    ax.scatter(
        rng.random((10, 4)),
        rng.random((10, 4)),
        cycle=cycle,
        area_size=False,
    )
    return fig


@pytest.mark.mpl_image_compare
def test_scatter_sizes(rng):
    """
    Test marker size scaling.
    """
    # Compare setting size to input size
    size = 20
    with uplt.rc.context({"lines.markersize": size}):
        fig = uplt.figure()
        ax = fig.subplot(121, margin=0.15)
        for i in range(3):
            kw = {"absolute_size": i == 2}
            if i == 1:
                kw["smin"] = 0
                kw["smax"] = size**2  # should be same as relying on lines.markersize
            ax.scatter(np.arange(5), [0.25 * (1 + i)] * 5, size**2, **kw)
    # Test various size arguments
    ax = fig.subplot(122, margin=0.15)
    data = rng.random(5) * 500
    ax.scatter(
        np.arange(5),
        [0.25] * 5,
        c="blue7",
        sizes=[5, 10, 15, 20, 25],
        area_size=False,
        absolute_size=True,
    )
    ax.scatter(np.arange(5), [0.50] * 5, c="red7", sizes=data, absolute_size=True)
    ax.scatter(np.arange(5), [0.75] * 5, c="red7", sizes=data, absolute_size=False)
    for i, d in enumerate(data):
        ax.text(i, 0.5, format(d, ".0f"), va="center", ha="center")
    return fig


# Test introduced by issue #https://github.com/Ultraplot/ultraplot/issues/12#issuecomment-2576154882
# Check for concave triangulation related functions
from matplotlib import tri


@pytest.mark.mpl_image_compare
@pytest.mark.parametrize(
    "x, y, z, triangles, use_triangulation, use_datadict",
    [
        # Base data that's common to all test cases
        base_data := (
            np.array([0, 1, 0, 0, 1]),
            np.array([0, 0, 1, 2, 2]),
            np.array([0, 1, -1, 0, 2]),
            np.array([[0, 1, 2], [2, 3, 4]]),
            False,
            False,
        ),
        # Test without triangles
        (*base_data[:3], None, False, False),
        # Test with triangulation
        (*base_data[:4], True, False),
        (*base_data[:3], None, False, False),
        # Test using data dictionary
        (*base_data[:3], None, False, True),
    ],
)
def test_triplot_variants(x, y, z, triangles, use_triangulation, use_datadict):
    fig, ax = uplt.subplots(figsize=(4, 3))
    if use_datadict:
        df = {"x": x, "y": y, "z": z}

    if use_triangulation:
        # Use a Triangulation object
        triangulation = tri.Triangulation(x, y, triangles)
        ax.tricontourf(triangulation, z, levels=64, cmap="PuBu")
    elif use_datadict:
        ax.tricontourf("x", "y", "z", data=df)
        return fig
    else:
        # Use direct x, y, z inputs
        ax.tricontourf(x, y, z, triangles=triangles, levels=64, cmap="PuBu")

    if triangles is not None:
        ax.triplot(x, y, triangles, "ko-")  # Display cell edges
    else:
        if use_datadict:
            df = {"x": x, "y": y, "z": z}
            ax.triplot("x", "y", "ko-", data=df)
        else:
            ax.triplot(x, y, "ko-")  # Without specific triangles
    return fig


@pytest.mark.mpl_image_compare
def test_norm_not_modified(rng):
    """
    Ensure that norm is correctly passed to pcolor and related functions.
    """
    # Create mock data and assign the colors to y
    # The norm should clip the data and not be modified
    x = np.arange(10)
    y = x**2
    c = y
    cmap = uplt.Colormap("viridis")
    norm = uplt.Norm("linear", 0, 10)
    fig, (left, right) = uplt.subplots(ncols=2, share=0)
    left.scatter(x, y, c=c, cmap=cmap, norm=norm)
    assert norm.vmin == 0
    assert norm.vmax == 10

    arr = rng.random((20, 40)) * 1000
    xe = np.linspace(0, 1, num=40, endpoint=True)
    ye = np.linspace(0, 1, num=20, endpoint=True)

    norm = uplt.Norm("linear", vmin=0, vmax=1)
    right.pcolor(xe, ye, arr, cmap="viridis", norm=norm)
    assert norm.vmin == 0
    assert norm.vmax == 1
    return fig


@pytest.mark.mpl_image_compare
def test_line_plot_cyclers(rng):
    # Sample data
    M, N = 50, 10
    data1 = (rng.random((M, N)) - 0.48).cumsum(axis=1).cumsum(axis=0)
    data2 = (rng.random((M, N)) - 0.48).cumsum(axis=1).cumsum(axis=0) * 1.5
    data1 += rng.random((M, N))
    data2 += rng.random((M, N))
    data1 *= 2

    cmaps = ("Blues", "Reds")
    cycle = uplt.Cycle(*cmaps)

    # Use property cycle for columns of 2D input data
    fig, ax = uplt.subplots(ncols=3, sharey=True)

    # Intention of subplots
    ax[0].set_title("Property cycle")
    ax[1].set_title("Joined cycle")
    ax[2].set_title("Separate cycles")

    ax[0].plot(
        data1 + data2,
        cycle="black",  # cycle from monochromatic colormap
        cycle_kw={"ls": ("-", "--", "-.", ":")},
    )

    # Plot all dat with both cyclers on
    ax[1].plot(
        (data1 + data2),
        cycle=cycle,
    )

    # Test cyclers separately
    cycle = uplt.Cycle(*cmaps)
    for idx in range(0, N):
        ax[2].plot(
            (data1[..., idx] + data2[..., idx]),
            cycle=cycle,
            cycle_kw={"N": N, "left": 0.3},
        )

    fig.format(xlabel="xlabel", ylabel="ylabel", suptitle="On-the-fly property cycles")
    return fig


@pytest.mark.mpl_image_compare
def test_heatmap_labels(rng):
    """
    Heatmap function should show labels when asked
    """
    x = rng.random((10, 10))
    # Nans should not be shown
    x[0, 0] = np.nan
    x[0, -1] = np.nan
    x[-1, 0] = np.nan
    x[-1, -1] = np.nan
    x[4:6, 4:6] = np.nan

    fig, ax = uplt.subplots()
    ax.heatmap(x, labels=True)
    return fig


@pytest.mark.mpl_image_compare
def test_networks(rng):
    """
    Create a baseline network graph that tests
    a few features. It is not the prettiest graphs but highlights what the functions can do.
    """
    import networkx as nx

    # Ensure that the seed for the networkx are
    # using the same seed
    from .conftest import SEED

    graphs = [
        nx.karate_club_graph(),
        nx.florentine_families_graph(),
        nx.davis_southern_women_graph(),
        nx.les_miserables_graph(),
        nx.krackhardt_kite_graph(),
    ]
    facecolors = ["#CC7722", "#254441", "#43AA8B", "#EF3054", "#F7F7FF"]
    positions = [
        (0.05, 0.75),
        (0.75, 0.75),
        (0.05, 0.0),
        (0.75, 0.0),
    ]

    fig, ax = uplt.subplots()
    ax.graph(graphs[-1], node_kw=dict(node_size=300))
    ax.format(facecolor=facecolors[-1])
    ax.margins(0.75)
    ax.set_aspect("equal", "box")

    spines = [
        ["bottom", "right"],
        ["bottom", "left"],
        ["top", "right"],
        ["top", "left"],
    ]
    edge_alphas = [1, 0.75, 0.5, 0.25]

    layouts = ["arf", "forceatlas2", "circular", "random"]
    cmaps = ["acton", "viko", "roma", "blues"]
    for g, facecolor, pos, layout, spines, alpha, cmap in zip(
        graphs, facecolors, positions, layouts, spines, edge_alphas, cmaps
    ):
        node_color = uplt.colormaps.get_cmap(cmap)(np.linspace(0, 1, len(g)))
        inax = ax.inset_axes([*pos, 0.2, 0.2], zoom=0)
        layout_kw = {}
        if layout in ("random", "arf", "forceatlas2"):
            layout_kw = dict(seed=SEED)

        inax.graph(
            g,
            layout=layout,
            edge_kw=dict(alpha=alpha),
            node_kw=dict(node_color=node_color),
            layout_kw=layout_kw,
        )
        xspine, yspine = spines
        inax[0]._toggle_spines(spines)
        inax.format(
            facecolor=facecolor,
        )
        for spine in inax.spines.values():
            spine.set_linewidth(3)

    return fig


def test_bar_alpha(rng):
    """
    Verify that alphas are applied over the columns
    """
    # No img comp needed just internal testing
    import pandas as pd

    # When we make rows shorter than columns an issue appeared
    # where it was taking the x size rather than the number of bars (columns)
    data = rng.random((5, 5)).cumsum(axis=0).cumsum(axis=1)[:, ::-1]
    data = pd.DataFrame(
        data,
        columns=pd.Index(np.arange(1, 6), name="column"),
        index=pd.Index(["a", "b", "c", "d", "e"], name="row idx"),
    )
    fig, ax = uplt.subplots()
    ax.bar(data)
    ax.bar(data, alphas=np.zeros(data.shape[1]))
    # We are going over columns so this should be ok
    ax.bar(data.iloc[:-1, :], alphas=np.zeros(data.shape[1]))
    with pytest.raises(ValueError):
        ax.bar(data, alphas=np.zeros(data.shape[0] - 1))

    # We should also be allowed to pass a singular number
    x = [0, 1]
    y = [2]
    ax.bar(x, y, alphas=[0.2])
    ax.bar(x, y, alphas=0.2)
    uplt.close(fig)


@pytest.mark.parametrize("method", ["bar", "barh"])
@pytest.mark.parametrize("alpha", [0, 0.5, 1])
def test_bar_negpos_alpha(method, alpha):
    """Apply scalar alpha to both sign containers (issue #865)."""
    fig, ax = uplt.subplots()
    bars = getattr(ax, method)([1, 2, 3], [1, -1, 2], negpos=True, alpha=alpha)
    assert len(bars) == 2
    for container in bars:
        assert len(container.patches) == 3
        assert all(patch.get_alpha() == alpha for patch in container.patches)
    fig.canvas.draw()
    uplt.close(fig)


@pytest.mark.parametrize("method", ["bar", "barh"])
def test_bar_negpos_column_alpha(method):
    """Apply each column's alpha to both of its sign containers."""
    fig, ax = uplt.subplots()
    values = np.array([[1, -2], [-1, 3], [2, -1]])
    alphas = [0.2, 0.8]
    bars = getattr(ax, method)([1, 2, 3], values, negpos=True, alpha=alphas)
    assert len(bars) == len(alphas)
    for group, alpha in zip(bars, alphas):
        assert len(group) == 2
        for container in group:
            assert len(container.patches) == 3
            assert all(patch.get_alpha() == alpha for patch in container.patches)
    fig.canvas.draw()
    uplt.close(fig)


@pytest.mark.mpl_image_compare
def test_lollipop_graph(rng):
    """
    Verify that lollipop graph is plotted correctly
    """
    # No img comp needed just internal testing
    import pandas as pd

    # When we make rows shorter than columns an issue appeared
    # where it was taking the x size rather than the number of bars (columns)
    data = rng.random((5, 5)).cumsum(axis=0).cumsum(axis=1)[:, ::-1]
    data = pd.DataFrame(
        data,
        columns=pd.Index(np.arange(1, 6), name="column"),
        index=pd.Index(["a", "b", "c", "d", "e"], name="row idx"),
    )
    fig, ax = uplt.subplots(ncols=3, share=0)
    ax[0].lollipop(
        data,
        stemcolor="green",
        stemwidth=2,
        marker="d",
        edgecolor="k",
    )
    ax[1].lollipoph(data, linestyle="solid")
    x = [0, 1, 2]
    y = [0, 2, 3]
    ax[2].lollipop(x, y)
    return fig


@pytest.mark.mpl_image_compare
def test_bar_labels():
    """
    Simple bar test that rescales the limits if
    bar labels are added
    """
    categories = ["Apple", "Banana", "Orange", "Grape"]
    percentages = [25.3, 42.1, 18.7, 65.2]
    fig, ax = uplt.subplots(ncols=2, nrows=1, share=0)
    ax.format(abc=True, abcloc="ul")
    df = pd.DataFrame({"Percentages": percentages}, index=categories)
    ax[0].barh(y="Percentages", data=df, bar_labels=True)
    ax[1].bar(x="Percentages", data=df, bar_labels=True)
    return fig


@pytest.mark.mpl_image_compare
def test_beeswarm(rng):
    """
    Test beeswarm plots with both traditional and feature value coloring.
    """

    # Create some sample data for beeswarm
    n_points = 40
    n_cats = 4
    categories = np.arange(n_cats)
    shape = (n_points, n_cats)

    levels = np.empty(shape)
    data = np.empty(shape)
    feature_values = np.zeros(shape)
    for cat in range(n_cats):
        levels[:, cat] = np.ones(n_points) * cat
        data[:, cat] = rng.normal(cat * 1.5, 0.6, n_points)
        feature_values[:, cat] = rng.standard_normal(n_points)

    fig, (ax1, ax2, ax3) = uplt.subplots(
        ncols=3,
        share=0,
    )

    # Traditional series coloring
    ax1.beeswarm(
        data,
        levels=levels,
        ss=30,
        orientation="vertical",
        alpha=0.7,
    )
    ax1.format(
        title="Beeswarm Plot",
        xlabel="Category",
        ylabel="Value",
        xticks=categories,
        xticklabels=["Group A", "Group B", "Group C", "Group D"],
    )

    # # Feature value coloring
    ax2.beeswarm(
        data,
        levels,
        feature_values=feature_values,
        orientation="horizontal",
        ss=30,
        colorbar="ul",
        colorbar_kw=dict(
            title="Feature Score",
        ),
    )
    ax2.format(
        xlabel="Category",
        ylabel="Value",
        title="Feature Value Beeswarm",
        yticks=categories,
        yticklabels=["Group A", "Group B", "Group C", "Group D"],
    )
    ax3.beeswarm(data[:, 0], levels[:, 0])
    ax3.format(
        title="Singular Beeswarm",
    )
    return fig
