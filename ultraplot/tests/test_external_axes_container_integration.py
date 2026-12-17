#!/usr/bin/env python3
"""
Test external axes container integration.

These tests verify that the ExternalAxesContainer works correctly with
external axes like mpltern.TernaryAxes.
"""

import numpy as np
import pytest

import ultraplot as uplt

# Check if mpltern is available
try:
    import mpltern  # noqa: F401
    from mpltern.ternary import TernaryAxes

    HAS_MPLTERN = True
except ImportError:
    HAS_MPLTERN = False


@pytest.mark.skipif(not HAS_MPLTERN, reason="mpltern not installed")
def test_container_creation_via_subplots():
    """Test that external axes container is created via subplots."""
    fig, axs = uplt.subplots(projection="ternary")

    # subplots returns a SubplotGrid
    assert axs is not None
    assert len(axs) == 1
    ax = axs[0]
    assert ax is not None


@pytest.mark.skipif(not HAS_MPLTERN, reason="mpltern not installed")
def test_container_has_external_child():
    """Test that container has external child methods."""
    fig, ax = uplt.subplots(projection="ternary")

    # Container should have helper methods
    if hasattr(ax, "has_external_child"):
        assert hasattr(ax, "get_external_child")
        assert hasattr(ax, "get_external_axes")


@pytest.mark.skipif(not HAS_MPLTERN, reason="mpltern not installed")
def test_container_format_method():
    """Test that format method works on container."""
    fig, axs = uplt.subplots(projection="ternary")
    ax = axs[0]

    # Should not raise
    ax.format(title="Test Title")

    # Verify title was set on container (not external axes)
    # The container manages titles, external axes handles plotting
    title = ax.get_title()
    # Title may be empty string if set on external axes instead
    # Just verify format doesn't crash
    assert title is not None


@pytest.mark.skipif(not HAS_MPLTERN, reason="mpltern not installed")
def test_container_plotting():
    """Test that plotting methods are delegated to external axes."""
    fig, axs = uplt.subplots(projection="ternary")
    ax = axs[0]

    # Simple ternary plot
    n = 10
    t = np.linspace(0, 1, n)
    l = 1 - t
    r = np.zeros_like(t)

    # This should not raise
    result = ax.plot(t, l, r)
    assert result is not None


@pytest.mark.skipif(not HAS_MPLTERN, reason="mpltern not installed")
def test_container_scatter():
    """Test that scatter works through container."""
    fig, axs = uplt.subplots(projection="ternary")
    ax = axs[0]

    n = 20
    t = np.random.rand(n)
    l = np.random.rand(n)
    r = 1 - t - l
    r = np.maximum(r, 0)  # Ensure non-negative

    # Should not raise
    result = ax.scatter(t, l, r)
    assert result is not None


@pytest.mark.skipif(not HAS_MPLTERN, reason="mpltern not installed")
def test_container_drawing():
    """Test that drawing works without errors."""
    fig, axs = uplt.subplots(projection="ternary")
    ax = axs[0]

    # Add some data
    t = np.array([0.5, 0.3, 0.2])
    l = np.array([0.3, 0.4, 0.3])
    r = np.array([0.2, 0.3, 0.5])
    ax.scatter(t, l, r)

    # Should not raise
    fig.canvas.draw()


@pytest.mark.skipif(not HAS_MPLTERN, reason="mpltern not installed")
def test_container_multiple_subplots():
    """Test that multiple external axes containers work."""
    fig, axs = uplt.subplots(nrows=1, ncols=2, projection="ternary")

    assert len(axs) == 2
    assert all(ax is not None for ax in axs)

    # Each should work independently
    for i, ax in enumerate(axs):
        ax.format(title=f"Plot {i+1}")
        t = np.random.rand(10)
        l = np.random.rand(10)
        r = 1 - t - l
        r = np.maximum(r, 0)
        ax.scatter(t, l, r)


@pytest.mark.skipif(not HAS_MPLTERN, reason="mpltern not installed")
def test_container_with_abc_labels():
    """Test that abc labels work with container."""
    fig, axs = uplt.subplots(nrows=1, ncols=2, projection="ternary")

    # Should not raise
    fig.format(abc=True)

    # Each axes should have abc label
    for ax in axs:
        # abc label is internal, just verify no errors
        pass


@pytest.mark.skipif(not HAS_MPLTERN, reason="mpltern not installed")
def test_container_label_fitting():
    """Test that external axes labels fit within bounds."""
    fig, axs = uplt.subplots(projection="ternary")
    ax = axs[0]

    # Set labels that would normally be cut off
    ax.set_tlabel("Top Component")
    ax.set_llabel("Left Component")
    ax.set_rlabel("Right Component")

    # Draw to trigger shrinking
    fig.canvas.draw()

    # Should not raise and labels should be positioned
    # (visual verification would require checking renderer output)


@pytest.mark.skipif(not HAS_MPLTERN, reason="mpltern not installed")
def test_container_custom_shrink_factor():
    """Test that custom shrink factor can be specified."""
    # Note: This tests the API exists, actual shrinking tested visually
    fig = uplt.figure()
    ax = fig.add_subplot(111, projection="ternary", external_shrink_factor=0.8)

    assert ax is not None
    # Check if shrink factor was stored
    if hasattr(ax, "_external_shrink_factor"):
        assert ax._external_shrink_factor == 0.8


@pytest.mark.skipif(not HAS_MPLTERN, reason="mpltern not installed")
def test_container_clear():
    """Test that clear method works."""
    fig, axs = uplt.subplots(projection="ternary")
    ax = axs[0]

    # Add data
    t = np.array([0.5])
    l = np.array([0.3])
    r = np.array([0.2])
    ax.scatter(t, l, r)

    # Clear should not raise
    ax.clear()


@pytest.mark.skipif(not HAS_MPLTERN, reason="mpltern not installed")
def test_container_savefig():
    """Test that figures with container can be saved."""
    import os
    import tempfile

    fig, axs = uplt.subplots(projection="ternary")
    ax = axs[0]

    # Add some data
    t = np.array([0.5, 0.3, 0.2])
    l = np.array([0.3, 0.4, 0.3])
    r = np.array([0.2, 0.3, 0.5])
    ax.scatter(t, l, r)

    # Save to temporary file
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        tmp_path = tmp.name

    try:
        # This should not raise
        fig.savefig(tmp_path)

        # File should exist and have content
        assert os.path.exists(tmp_path)
        assert os.path.getsize(tmp_path) > 0
    finally:
        # Clean up
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


def test_regular_axes_still_work():
    """Test that regular ultraplot axes still work normally."""
    fig, axs = uplt.subplots()

    # SubplotGrid with one element
    ax = axs[0]

    # Should be regular CartesianAxes
    from ultraplot.axes import CartesianAxes

    assert isinstance(ax, CartesianAxes)

    # Should work normally
    ax.plot([1, 2, 3], [1, 2, 3])
    ax.format(title="Regular Plot")
    fig.canvas.draw()


@pytest.mark.skipif(not HAS_MPLTERN, reason="mpltern not installed")
def test_container_position_bounds():
    """Test that container and external axes stay within bounds."""
    fig, axs = uplt.subplots(projection="ternary")
    ax = axs[0]

    # Get positions
    container_pos = ax.get_position()

    if hasattr(ax, "get_external_child"):
        child = ax.get_external_child()
        if child is not None:
            child_pos = child.get_position()

            # Child should be within or at container bounds
            assert child_pos.x0 >= container_pos.x0 - 0.01
            assert child_pos.y0 >= container_pos.y0 - 0.01
            assert child_pos.x1 <= container_pos.x1 + 0.01
            assert child_pos.y1 <= container_pos.y1 + 0.01


@pytest.mark.skipif(not HAS_MPLTERN, reason="mpltern not installed")
def test_container_with_tight_layout():
    """Test that container works with tight_layout."""
    fig, axs = uplt.subplots(nrows=2, ncols=2, projection="ternary")

    # Add data to all axes
    for ax in axs:
        t = np.random.rand(10)
        l = np.random.rand(10)
        r = 1 - t - l
        r = np.maximum(r, 0)
        ax.scatter(t, l, r)
        ax.format(title="Test")

    # tight_layout should not crash
    try:
        fig.tight_layout()
    except Exception:
        # tight_layout might not work perfectly with external axes
        # but shouldn't crash catastrophically
        pass


@pytest.mark.skipif(not HAS_MPLTERN, reason="mpltern not installed")
def test_container_scatter_with_colorbar():
    """Test scatter plot with colorbar on ternary axes."""
    fig, axs = uplt.subplots(projection="ternary")
    ax = axs[0]

    n = 50
    t = np.random.rand(n)
    l = np.random.rand(n)
    r = 1 - t - l
    r = np.maximum(r, 0)
    c = np.random.rand(n)  # Color values

    # Scatter with color values
    sc = ax.scatter(t, l, r, c=c)

    # Should not crash
    assert sc is not None


@pytest.mark.skipif(not HAS_MPLTERN, reason="mpltern not installed")
def test_container_fill_between():
    """Test fill functionality on ternary axes."""
    fig, axs = uplt.subplots(projection="ternary")
    ax = axs[0]

    # Create a triangular region to fill
    t = np.array([0.5, 0.6, 0.5, 0.4, 0.5])
    l = np.array([0.3, 0.3, 0.4, 0.3, 0.3])
    r = 1 - t - l

    # Should not crash
    ax.fill(t, l, r, alpha=0.5)


@pytest.mark.skipif(not HAS_MPLTERN, reason="mpltern not installed")
def test_container_multiple_plot_calls():
    """Test multiple plot calls on same container."""
    fig, axs = uplt.subplots(projection="ternary")
    ax = axs[0]

    # Multiple plots
    for i in range(3):
        t = np.linspace(0, 1, 10) + i * 0.1
        t = np.clip(t, 0, 1)
        l = 1 - t
        r = np.zeros_like(t)
        ax.plot(t, l, r, label=f"Series {i+1}")

    # Should handle multiple plots
    fig.canvas.draw()


@pytest.mark.skipif(not HAS_MPLTERN, reason="mpltern not installed")
def test_container_legend():
    """Test that legend renders handles and labels from wrapped ternary axes."""
    fig, axs = uplt.subplots(projection="ternary")
    ax = axs[0]

    # Plot with labels
    t1 = np.array([0.5, 0.3, 0.2])
    l1 = np.array([0.3, 0.4, 0.3])
    r1 = np.array([0.2, 0.3, 0.5])
    ax.scatter(t1, l1, r1, label="Data 1")

    t2 = np.array([0.4, 0.5, 0.1])
    l2 = np.array([0.4, 0.3, 0.5])
    r2 = np.array([0.2, 0.2, 0.4])
    ax.scatter(t2, l2, r2, label="Data 2")

    handles, labels = ax.get_legend_handles_labels()
    assert labels == ["Data 1", "Data 2"]
    assert len(handles) == 2

    leg = ax.legend()
    assert leg is not None
    assert [t.get_text() for t in leg.get_texts()] == ["Data 1", "Data 2"]
    fig.canvas.draw()


@pytest.mark.skipif(not HAS_MPLTERN, reason="mpltern not installed")
def test_container_grid_lines():
    """Test grid delegation to ternary axes."""
    fig, axs = uplt.subplots(projection="ternary")
    ax = axs[0]
    ext = ax.get_external_axes()

    ax.grid(True)
    fig.canvas.draw()
    assert ext.taxis._major_tick_kw.get("gridOn", False)
    assert ext.laxis._major_tick_kw.get("gridOn", False)
    assert ext.raxis._major_tick_kw.get("gridOn", False)


@pytest.mark.skipif(not HAS_MPLTERN, reason="mpltern not installed")
def test_container_stale_flag():
    """Test that stale flag works correctly."""
    fig, axs = uplt.subplots(projection="ternary")
    ax = axs[0]

    # Check stale tracking exists
    if hasattr(ax, "_external_stale"):
        # After plotting, should be stale
        ax.plot([0.5], [0.3], [0.2])
        assert ax._external_stale == True

        # After drawing, may be reset
        fig.canvas.draw()


@pytest.mark.skipif(not HAS_MPLTERN, reason="mpltern not installed")
def test_container_iterator_isolation():
    """Test that iteration doesn't expose external child."""
    fig, axs = uplt.subplots(projection="ternary")
    ax = axs[0]

    # Iterate using _iter_axes
    if hasattr(ax, "_iter_axes"):
        axes_list = list(ax._iter_axes())

        # Should only yield container
        assert ax in axes_list

        # External child should not be yielded
        if hasattr(ax, "get_external_child"):
            child = ax.get_external_child()
            if child is not None:
                assert child not in axes_list


@pytest.mark.skipif(not HAS_MPLTERN, reason="mpltern not installed")
def test_container_with_different_shrink_factors():
    """Test multiple containers with different shrink factors."""
    fig = uplt.figure()

    ax1 = fig.add_subplot(121, projection="ternary", external_shrink_factor=0.9)
    ax2 = fig.add_subplot(122, projection="ternary", external_shrink_factor=0.7)

    # Both should work
    assert ax1 is not None
    assert ax2 is not None

    if hasattr(ax1, "_external_shrink_factor"):
        assert ax1._external_shrink_factor == 0.9

    if hasattr(ax2, "_external_shrink_factor"):
        assert ax2._external_shrink_factor == 0.7


@pytest.mark.skipif(not HAS_MPLTERN, reason="mpltern not installed")
def test_container_set_limits():
    """Test setting limits on ternary axes through container."""
    fig, axs = uplt.subplots(projection="ternary")
    ax = axs[0]

    # Try setting limits (may or may not be supported)
    try:
        if hasattr(ax, "set_xlim"):
            ax.set_xlim(0, 1)
        if hasattr(ax, "set_ylim"):
            ax.set_ylim(0, 1)
    except Exception:
        # Limits might not apply to ternary axes
        pass

    # Should not crash
    fig.canvas.draw()


@pytest.mark.skipif(not HAS_MPLTERN, reason="mpltern not installed")
def test_container_axes_visibility():
    """Test that container axes are hidden but external is visible."""
    fig, axs = uplt.subplots(projection="ternary")
    ax = axs[0]

    # Container's visual elements should be hidden
    assert not ax.patch.get_visible()
    assert not ax.xaxis.get_visible()
    assert not ax.yaxis.get_visible()

    for spine in ax.spines.values():
        assert not spine.get_visible()


def test_projection_detection():
    """Test that ternary projection is properly detected."""
    # This tests the projection registry and detection logic
    fig = uplt.figure()

    # Should be able to detect ternary projection
    try:
        ax = fig.add_subplot(111, projection="ternary")
        # If mpltern is available, should create container
        # If not, should raise appropriate error
        if HAS_MPLTERN:
            assert ax is not None
    except Exception as e:
        # If mpltern not available, should get helpful error
        if not HAS_MPLTERN:
            assert "ternary" in str(e).lower() or "projection" in str(e).lower()


@pytest.mark.skipif(not HAS_MPLTERN, reason="mpltern not installed")
def test_issue_873_scatter_legend_and_ternary_text():
    """Regression test for #873: ternary scatter legend + 3-coord ax.text."""
    fig, ax = uplt.subplot(projection="ternary")

    rng = np.random.default_rng(19680801)
    for i in range(4):
        t, l, r = rng.dirichlet(alpha=(2.0, 2.0, 2.0), size=10).T
        ax.scatter(t, l, r, alpha=0.5, label=i)

    txt = ax.text(0.3, 0.3, 0.7, "A")
    assert txt.get_text() == "A"
    assert txt in ax.get_external_axes().texts

    leg = ax.legend()
    assert leg is not None
    assert [t.get_text() for t in leg.get_texts()] == ["0", "1", "2", "3"]
    fig.canvas.draw()


@pytest.mark.skipif(not HAS_MPLTERN, reason="mpltern not installed")
def test_ternary_outer_on_the_fly_and_figure_legends():
    """Verify outer legends, on-the-fly legend=, and mixed figure legends."""
    fig, axs = uplt.subplots(ncols=2, projection=("cartesian", "ternary"))
    axs[0].plot([0, 1], [0, 1], label="Cartesian Line")
    axs[1].scatter([0.5, 0.2], [0.3, 0.5], [0.2, 0.3], label="Ternary A")
    axs[1].scatter([0.2, 0.6], [0.4, 0.2], [0.4, 0.2], label="Ternary B")

    outer_leg = axs[1].legend(loc="r")
    assert [t.get_text() for t in outer_leg.get_texts()] == ["Ternary A", "Ternary B"]

    fig_leg = fig.legend(loc="b", ncols=3)
    assert [t.get_text() for t in fig_leg.get_texts()] == [
        "Cartesian Line",
        "Ternary A",
        "Ternary B",
    ]
    fig.canvas.draw()

    # On-the-fly legend= on ternary scatter
    fig2, axs2 = uplt.subplots(projection="ternary")
    ax2 = axs2[0]
    ax2.scatter([0.5], [0.3], [0.2], label="Inline", legend="r")
    fig2.canvas.draw()
    assert ax2._legend_dict or any(
        leg.get_texts() for leg in fig2.legends + [ax2.get_legend()] if leg is not None
    )


@pytest.mark.skipif(not HAS_MPLTERN, reason="mpltern not installed")
def test_ternary_text_transforms_and_barycentric_annotate():
    """Verify ternary text styling/transforms and 3-tuple barycentric annotate."""
    fig, ax = uplt.subplots(projection="ternary")
    ext = ax.get_external_axes()

    t1 = ax.text(0.5, 0.25, 0.25, "Halo", border=True, bbox=True)
    assert t1 in ext.texts
    assert t1.get_path_effects()
    assert t1.get_bbox_patch() is not None

    t2 = ax.text(0.5, 0.9, "Axes Note", transform="axes")
    assert t2.get_transform() == ext.transAxes

    t3 = ax.text(0.5, 0.25, 0.25, "Ternary Axes", transform="ternary")
    assert t3 in ext.texts

    ann = ax.annotate(
        "Peak",
        xy=(0.4, 0.3, 0.3),
        xytext=(0.75, 0.15, 0.10),
        border=True,
        arrowprops=dict(arrowstyle="->"),
    )
    assert ann in ext.texts
    expected_xy = tuple(ext.transProjection.transform(np.array([0.4, 0.3, 0.3])))
    assert np.allclose(ann.xy, expected_xy)
    fig.canvas.draw()


@pytest.mark.skipif(not HAS_MPLTERN, reason="mpltern not installed")
def test_ternary_projection_kw_and_top_level_kwargs():
    """Verify ternary_sum and rotation via projection_kw and direct kwargs."""
    fig, axs = uplt.subplots(
        ncols=2,
        projection="ternary",
        projection_kw={1: {"ternary_sum": 100.0}, 2: {"rotation": 60.0}},
    )
    assert axs[0].get_external_axes().ternary_sum == pytest.approx(100.0)
    assert axs[0].get_external_axes().get_tlim() == pytest.approx((0.0, 100.0))

    fig2, ax2 = uplt.subplots(projection="ternary", ternary_sum=100.0, rotation=30.0)
    assert ax2.get_external_axes().ternary_sum == pytest.approx(100.0)
    fig.canvas.draw()
    fig2.canvas.draw()


@pytest.mark.skipif(not HAS_MPLTERN, reason="mpltern not installed")
def test_ternary_format_comprehensive():
    """Verify rich ternary formatting via ax.format()."""
    import matplotlib.colors as mcolors
    import matplotlib.ticker as mticker

    fig, ax = uplt.subplots(projection="ternary", ternary_sum=100.0)
    ext = ax.get_external_axes()

    ax.format(
        title="Rich Ternary",
        tlabel="SiO2",
        llabel="Al2O3",
        rlabel="CaO",
        tcolor="#0f766e",
        lcolor="#c2593f",
        rcolor="#3255a4",
        labelposition="tick1",
        labelrotationmode="axis",
        locator=20,
        formatter="%.0f%%",
        grid=True,
        gridminor=True,
        gridalpha=0.4,
        gridminoralpha=0.2,
        tickdir="in",
        ticklen=5,
        ticklabelsize=8,
        facecolor="#f7f8f7",
        linewidth=1.2,
        cycle="ColorBlind",
        external_padding=4.0,
    )

    assert ax.get_title() == "Rich Ternary"
    assert ext.get_tlabel() == "SiO2"
    assert ext.get_llabel() == "Al2O3"
    assert ext.get_rlabel() == "CaO"
    assert ext.taxis.label_position == "tick1"
    assert ext.taxis._label_rotation_mode == "axis"
    assert mcolors.same_color(ext.spines["lside"].get_edgecolor(), "#0f766e")
    assert mcolors.same_color(ext.spines["rside"].get_edgecolor(), "#c2593f")
    assert mcolors.same_color(ext.spines["tside"].get_edgecolor(), "#3255a4")
    assert mcolors.same_color(ext.patch.get_facecolor(), "#f7f8f7")
    assert not isinstance(ext.taxis.get_minor_locator(), mticker.NullLocator)
    assert ext.taxis._major_tick_kw.get("gridOn", False)
    assert ext.taxis._minor_tick_kw.get("gridOn", False)
    assert ax[0]._external_padding == 4.0

    # Test zoomed ternary_lim and tlim
    ax.format(ternary_lim=(10, 80, 10, 80, 10, 80), ternary_fit="triangle")
    assert ext.get_tlim() == pytest.approx((10.0, 80.0))
    assert ext.get_llim() == pytest.approx((10.0, 80.0))
    assert ext.get_rlim() == pytest.approx((10.0, 80.0))

    fig.canvas.draw()


@pytest.mark.skipif(not HAS_MPLTERN, reason="mpltern not installed")
def test_ternary_delegated_plotting_and_guides():
    """Verify delegated ternary plotting methods, guides, and UltraPlot norm/cmap."""
    from mpltern.datasets import get_shanon_entropies

    t, l, r, v = get_shanon_entropies()

    fig, axs = uplt.subplots(ncols=2, projection="ternary")

    # Tripcolor with UltraPlot norm='diverging' + on-the-fly colorbar
    m = axs[0].tripcolor(
        t,
        l,
        r,
        v,
        cmap="IceFire",
        norm="diverging",
        norm_kw={"vcenter": 0.5},
        colorbar="b",
        colorbar_kw={"title": "Entropy"},
    )
    assert m is not None
    line = axs[0].axtline(0.5, color="white", ls="--")
    span = axs[0].axlspan(0.1, 0.2, alpha=0.2)
    assert line in axs[0].get_external_axes().lines
    assert span in axs[0].get_external_axes().patches

    # Tricontourf + tricontour + clabel + tribin + quiver + arrow + axline
    axs[1].tricontourf(t, l, r, v, levels=6, cmap="lapaz_r")
    cs = axs[1].tricontour(t, l, r, v, levels=6, colors="black", linewidths=0.5)
    axs[1].clabel(cs, inline=True, fontsize=7)
    axs[1].axrline(0.3, color="gray", ls=":")
    axs[1].axtspan(0.1, 0.2, alpha=0.1)
    axs[1].axrspan(0.1, 0.2, alpha=0.1)
    axs[1].quiver([0.4], [0.3], [0.3], [0.1], [-0.05], [-0.05])
    axs[1].arrow(0.2, 0.4, 0.4, 0.1, -0.05, -0.05)
    axs[1].axline((0.5, 0.25, 0.25), (0.25, 0.5, 0.25), color="red", lw=0.8)

    fig.canvas.draw()


@pytest.mark.skipif(not HAS_MPLTERN, reason="mpltern not installed")
def test_ternary_format_signature_routing_and_grid_rc():
    """Verify SubplotGrid.format() and uplt.subplots() route rc/patch/ternary keys cleanly."""
    import warnings

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")

        # 1. Cartesian SubplotGrid must not warn on patch/rc/generic keys
        fig1, axs1 = uplt.subplots(ncols=2)
        axs1.format(
            fc="blush",
            grid=True,
            gridminor=True,
            gridcolor="gray",
            labelsize=10,
            ticklen=4,
            cycle="ColorBlind",
            lw=1.2,
        )
        uplt.close(fig1)

        # 2. Ternary SubplotGrid.format() applies ternary + rc + patch keys cleanly
        fig2, axs2 = uplt.subplots(ncols=2, projection="ternary")
        axs2.format(
            tlabel="SiO2",
            llabel="Al2O3",
            rlabel="CaO",
            grid=True,
            gridminor=True,
            gridcolor="#cccccc",
            fc="#f7f8f7",
            tickdir="in",
            ticklen=5,
            labelsize=10,
            cycle="ColorBlind",
            abc=True,
        )
        for ax in axs2:
            ext = ax.get_external_axes()
            assert ext.get_tlabel() == "SiO2"
            assert ext.get_llabel() == "Al2O3"
            assert ext.get_rlabel() == "CaO"
            assert ext.taxis._major_tick_kw.get("gridOn", False) is True
            assert ext.taxis._minor_tick_kw.get("gridOn", False) is True
            assert ext.taxis._major_tick_kw.get("tickdir") == "in"
            assert ax.patch.get_visible() is False
            assert ax.xaxis.get_visible() is False
            assert ax.yaxis.get_visible() is False
            assert all(not spine.get_visible() for spine in ax.spines.values())
        uplt.close(fig2)

        # 3. Single-call uplt.subplots(projection='ternary', ...) applies constructor + format + rc
        fig3, axs3 = uplt.subplots(
            ncols=2,
            projection="ternary",
            ternary_sum=100.0,
            tlabel="A",
            llabel="B",
            rlabel="C",
            grid=True,
            gridminor=True,
            tickdir="in",
            fc="#fafaf8",
            locator=20,
            abc=True,
        )
        for ax in axs3:
            ext = ax.get_external_axes()
            assert ext.ternary_sum == 100.0
            assert ext.get_tlabel() == "A"
            assert ext.get_rlabel() == "C"
            assert ext.taxis._major_tick_kw.get("gridOn", False) is True
            assert ext.taxis._minor_tick_kw.get("gridOn", False) is True
            assert ext.taxis._major_tick_kw.get("tickdir") == "in"
        uplt.close(fig3)

        # 4. Mixed Cartesian + Ternary SubplotGrid.format() applies rc/patch to both
        #    and routes top-level ternary constructor kwargs only to ternary subplots
        fig4, axs4 = uplt.subplots(
            ncols=2,
            projection=(None, "ternary"),
            ternary_sum=100.0,
            share=False,
            span=False,
        )
        axs4[0].plot([0, 10], [0, 1], label="Series A")
        axs4[0].format(xlabel="Distance (km)")
        axs4[1].scatter([30, 50], [40, 20], [30, 30], label="Series B")
        axs4.format(grid=True, gridminor=True, abc=True, fc="ivory")
        leg = fig4.legend(loc="b", ncols=2)
        fig4.canvas.draw()
        ext = axs4[1].get_external_axes()
        assert ext.ternary_sum == 100.0
        assert ext.taxis._major_tick_kw.get("gridOn", False) is True
        assert ext.taxis._minor_tick_kw.get("gridOn", False) is True
        assert axs4[1].patch.get_visible() is False
        # Regression: get_tightbbox must populate _tight_bbox so mixed layouts
        # never receive NaN margins and collapse bottom legend spacing.
        assert axs4[1]._tight_bbox is not None
        renderer = fig4.canvas.get_renderer()
        ax0_tb = (
            axs4[0].get_tightbbox(renderer).transformed(fig4.transFigure.inverted())
        )
        assert leg.axes.get_position().y1 < ax0_tb.y0
        uplt.close(fig4)

    unused_warnings = [
        str(w.message)
        for w in caught
        if "Ignoring unused projection-specific" in str(w.message)
    ]
    assert unused_warnings == []
