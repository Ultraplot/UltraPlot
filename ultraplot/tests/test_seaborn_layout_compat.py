#!/usr/bin/env python3
"""
Regression tests for UltraPlot x Seaborn layout, colorbar, figure, and SubplotGrid compatibility.
"""

import io

import numpy as np
import pandas as pd
import pytest

import ultraplot as uplt

sns = pytest.importorskip("seaborn")
so = pytest.importorskip("seaborn.objects")


@pytest.fixture
def sample_df():
    rng = np.random.default_rng(42)
    return pd.DataFrame(
        {
            "x": rng.normal(5.0, 2.0, 60),
            "y": rng.normal(50.0, 15.0, 60),
            "z": rng.normal(0.0, 1.0, 60),
            "cat": np.tile(["A", "B", "C"], 20),
            "grp": np.repeat(["G1", "G2", "G3"], 20),
        }
    )


@pytest.fixture
def sample_matrix():
    rng = np.random.default_rng(123)
    return pd.DataFrame(
        rng.normal(0.0, 2.0, size=(4, 5)),
        index=[f"R{i}" for i in range(4)],
        columns=[f"C{i}" for i in range(5)],
    )


# ---------------------------------------------------------------------------
# 1. Figure.colorbar positional loc -> ax unpacking & SubplotGrid handling
# ---------------------------------------------------------------------------


def test_figure_colorbar_positional_singleton_subplotgrid_heatmap(sample_matrix):
    """sns.heatmap(ax=axs) with singleton SubplotGrid must not raise KeyError."""
    fig, axs = uplt.subplots()
    try:
        sns.heatmap(sample_matrix, ax=axs)
        fig.canvas.draw()
        cbar_axes = [a for a in fig.axes if a is not axs[0]]
        assert len(cbar_axes) == 1
        assert getattr(cbar_axes[0], "_panel_parent", None) is axs[0]
        assert getattr(cbar_axes[0], "_panel_side", None) == "right"
    finally:
        uplt.close(fig)


def test_figure_colorbar_positional_2d_indexed_subplotgrid_histplot(sample_df):
    """2D-indexed axs[0, 0] (1-element SubplotGrid) works with 2D histplot cbar=True."""
    fig, axs = uplt.subplots(nrows=2, ncols=2, share=False)
    try:
        sns.histplot(data=sample_df, x="x", y="y", cbar=True, ax=axs[0, 0])
        fig.canvas.draw()
        cbar_ax = fig.axes[-1]
        ax0 = axs[0, 0][0]
        assert getattr(cbar_ax, "_panel_parent", None) is ax0
        assert cbar_ax.get_position().height == pytest.approx(
            ax0.get_position().height, abs=0.05
        )
    finally:
        uplt.close(fig)


@pytest.mark.parametrize("fill", [True, False])
def test_figure_colorbar_positional_subplotgrid_kdeplot_2d(sample_df, fill):
    """2D kdeplot with cbar=True works on singleton and 2D-indexed SubplotGrid."""
    fig, axs = uplt.subplots()
    try:
        sns.kdeplot(data=sample_df, x="x", y="y", fill=fill, cbar=True, ax=axs)
        fig.canvas.draw()
        assert len(fig.axes) == 2
    finally:
        uplt.close(fig)

    fig, axs = uplt.subplots(nrows=2, ncols=2)
    try:
        sns.kdeplot(data=sample_df, x="x", y="y", fill=fill, cbar=True, ax=axs[0, 0])
        fig.canvas.draw()
        assert getattr(fig.axes[-1], "_panel_parent", None) is axs[0, 0][0]
    finally:
        uplt.close(fig)


def test_figure_colorbar_2x2_heatmaps_attach_to_parent_axes(sample_matrix):
    """2x2 heatmaps must attach each colorbar to its subplot, not the figure edge."""
    fig, axs = uplt.subplots(nrows=2, ncols=2)
    try:
        for ax in axs:
            sns.heatmap(sample_matrix, ax=ax)
        fig.canvas.draw()
        cbars = [a for a in fig.axes if a not in axs]
        assert len(cbars) == 4
        parents = [getattr(a, "_panel_parent", None) for a in cbars]
        assert set(parents) == set(axs)
        for cbar_ax, parent in zip(cbars, parents):
            assert cbar_ax.get_position().height == pytest.approx(
                parent.get_position().height, abs=0.05
            )
    finally:
        uplt.close(fig)


def test_figure_colorbar_horizontal_cbar_kws(sample_matrix):
    """orientation='horizontal' in cbar_kws places a horizontal bottom panel."""
    fig, axs = uplt.subplots()
    try:
        sns.heatmap(
            sample_matrix,
            ax=axs[0],
            cbar_kws={"orientation": "horizontal", "label": "Z"},
        )
        fig.canvas.draw()
        cbar_ax = fig.axes[1]
        pos = cbar_ax.get_position()
        assert getattr(cbar_ax, "_panel_side", None) == "bottom"
        assert pos.width > pos.height
    finally:
        uplt.close(fig)


def test_figure_colorbar_positional_cax_and_multi_ax():
    """Positional cax (singleton SubplotGrid) and multi-axes orientation='horizontal' work."""
    data = np.arange(16, dtype=float).reshape(4, 4)

    fig, axs = uplt.subplots(ncols=2, wratios=(8, 1))
    try:
        m = axs[0].pcolormesh(data)
        cb = fig.colorbar(m, axs[0, 1])
        fig.canvas.draw()
        assert cb.ax is axs[1]
    finally:
        uplt.close(fig)

    fig, axs = uplt.subplots(nrows=2, ncols=2)
    try:
        m = axs[0].pcolormesh(data)
        cb = fig.colorbar(m, None, axs, orientation="horizontal")
        fig.canvas.draw()
        assert cb.orientation == "horizontal"
        pos = cb.ax.get_position()
        assert pos.width > pos.height
        assert pos.y1 < axs[1, 0][0].get_position().y0
    finally:
        uplt.close(fig)


# ---------------------------------------------------------------------------
# 2. cbar_ax sharing isolation (without breaking non-colorbar panel sharing)
# ---------------------------------------------------------------------------


def test_cbar_ax_panel_r_isolated_from_parent_histplot(sample_df):
    """cbar_ax=ax.panel('r') (default share=True) must not hijack parent y-limits/ylabel."""
    fig, axs = uplt.subplots(span=False)
    try:
        cax = axs[0].panel("r", width="0.2in")
        sns.histplot(
            data=sample_df,
            x="x",
            y="y",
            cbar=True,
            cbar_ax=cax,
            cbar_kws={"label": "Count"},
            ax=axs[0],
        )
        fig.savefig(io.BytesIO(), format="png")
        assert axs[0].get_yscale() == "linear"
        assert axs[0].get_ylim()[1] > 40.0
        assert axs[0].get_ylabel() == "y"
        assert cax.get_ylabel() == "Count"
        assert cax.yaxis.label.get_visible()
        assert cax.yaxis.get_tick_params().get("labelright") is True
    finally:
        uplt.close(fig)


def test_cbar_ax_panel_and_subplot_isolated_from_heatmap(sample_matrix):
    """Heatmap with default-shared cbar_ax must not propagate FuncScale or invert cbar."""
    # Sibling subplot from default share=True
    fig, axs = uplt.subplots(ncols=2, wratios=(10, 1))
    try:
        sns.heatmap(sample_matrix, ax=axs[0], cbar_ax=axs[1])
        fig.canvas.draw()
        assert axs[0].get_yscale() == "linear"
        assert axs[0].get_ylim() == (4.0, 0.0)
        assert not axs[1].yaxis_inverted()
        assert axs[1] not in axs[0].get_shared_y_axes().get_siblings(axs[0])
    finally:
        uplt.close(fig)

    # Right panel from default share=True
    fig, axs = uplt.subplots()
    try:
        cax = axs[0].panel("r", width="1em")
        sns.heatmap(sample_matrix, ax=axs[0], cbar_ax=cax)
        fig.canvas.draw()
        assert axs[0].get_yscale() == "linear"
        assert axs[0].get_ylim() == (4.0, 0.0)
        assert not cax.yaxis_inverted()
        assert cax not in axs[0].get_shared_y_axes().get_siblings(axs[0])
    finally:
        uplt.close(fig)

    # Bottom horizontal panel (shares x by default)
    fig, axs = uplt.subplots()
    try:
        cax = axs[0].panel("b", width="1em")
        sns.heatmap(
            sample_matrix,
            ax=axs[0],
            cbar_ax=cax,
            cbar_kws={"orientation": "horizontal", "label": "Val"},
        )
        fig.canvas.draw()
        assert axs[0].get_xscale() == "linear"
        assert axs[0].get_xlim() == (0.0, 5.0)
        assert cax.get_xlabel() == "Val"
    finally:
        uplt.close(fig)

    # Left vertical panel restores parent left tick labels
    fig, axs = uplt.subplots()
    try:
        cax = axs[0].panel("l", width="1em")
        sns.heatmap(sample_matrix, ax=axs[0], cbar_ax=cax)
        fig.canvas.draw()
        assert axs[0].get_yscale() == "linear"
        assert axs[0].yaxis.get_tick_params().get("labelleft") is True
    finally:
        uplt.close(fig)


def test_cbar_ax_isolation_preserves_other_siblings_and_non_cbar_panel_sharing(
    sample_matrix,
):
    """Isolating a colorbar axes preserves sharing among remaining subplots and normal panels."""
    # 3-column grid: axs[2] used as cbar_ax must leave axs[0] and axs[1] shared
    fig, axs = uplt.subplots(ncols=3, wratios=(5, 5, 1))
    try:
        sns.heatmap(sample_matrix, ax=axs[0], cbar_ax=axs[2])
        axs[1].plot([0, 1], [1, 2])
        fig.canvas.draw()
        assert axs[1] in axs[0].get_shared_y_axes().get_siblings(axs[0])
        assert axs[2] not in axs[0].get_shared_y_axes().get_siblings(axs[0])
    finally:
        uplt.close(fig)

    # Non-colorbar panel() MUST retain default share=True behavior
    fig, axs = uplt.subplots()
    try:
        pax = axs[0].panel("r")
        axs[0].set_ylim(10.0, 20.0)
        assert pax.get_ylim() == (10.0, 20.0)
        assert pax in axs[0].get_shared_y_axes().get_siblings(axs[0])
    finally:
        uplt.close(fig)


# ---------------------------------------------------------------------------
# 3. ax.format() after heatmap preserves tick marks & labels
# ---------------------------------------------------------------------------


def test_heatmap_format_after_preserves_ticks_and_labels(sample_matrix):
    """ax.format(title=..., xlabel=...) after sns.heatmap must preserve tick labels."""
    fig, axs = uplt.subplots()
    try:
        ax = axs[0]
        sns.heatmap(sample_matrix, ax=ax)
        fig.canvas.draw()
        before_x = [t.get_text() for t in ax.get_xticklabels()]
        before_y = [t.get_text() for t in ax.get_yticklabels()]

        ax.format(title="My Heatmap", xlabel="Cols", ylabel="Rows", xrotation=45)
        fig.canvas.draw()
        after_x = [t.get_text() for t in ax.get_xticklabels()]
        after_y = [t.get_text() for t in ax.get_yticklabels()]

        assert before_x == ["C0", "C1", "C2", "C3", "C4"]
        assert before_y == ["R0", "R1", "R2", "R3"]
        assert after_x == before_x
        assert after_y == before_y
        xparams = ax.xaxis.get_tick_params()
        assert xparams.get("labelbottom", xparams.get("labelleft")) is True
        assert ax.yaxis.get_tick_params().get("labelleft") is True
        assert all(
            t.get_rotation() == pytest.approx(45.0) for t in ax.get_xticklabels()
        )
    finally:
        uplt.close(fig)


def test_heatmap_format_explicit_tick_override_and_disabled_labels(sample_matrix):
    """Explicit xtickloc='none' still hides ticks; xticklabels=False stays off."""
    fig, axs = uplt.subplots()
    try:
        ax = axs[0]
        sns.heatmap(sample_matrix, ax=ax)
        ax.format(xtickloc="none")
        fig.canvas.draw()
        xparams = ax.xaxis.get_tick_params()
        assert xparams.get("labelbottom", xparams.get("labelleft")) is False
        assert ax.yaxis.get_tick_params().get("labelleft") is True
    finally:
        uplt.close(fig)

    fig, axs = uplt.subplots()
    try:
        ax = axs[0]
        sns.heatmap(sample_matrix, ax=ax, xticklabels=False, yticklabels=False)
        ax.format(title="No Tick Labels")
        fig.canvas.draw()
        assert [t.get_text() for t in ax.get_xticklabels()] == []
        assert [t.get_text() for t in ax.get_yticklabels()] == []
    finally:
        uplt.close(fig)


# ---------------------------------------------------------------------------
# 4. Plain fig.savefig() does not clip rotated/long heatmap tick labels
# ---------------------------------------------------------------------------


def test_heatmap_plain_savefig_does_not_clip_rotated_labels():
    """Plain fig.savefig() after sns.heatmap must re-run layout for rotated labels."""
    rng = np.random.default_rng(1)
    mat = pd.DataFrame(
        rng.normal(0, 1, size=(5, 6)),
        index=[f"Sample_Row_Row{i}" for i in range(5)],
        columns=[f"Feature_Column_Col{i}" for i in range(6)],
    )
    fig, axs = uplt.subplots()
    try:
        ax = axs[0]
        sns.heatmap(
            mat, annot=True, fmt=".1f", cbar_kws={"label": "Expression (log2)"}, ax=ax
        )
        fig.savefig(io.BytesIO(), format="png", dpi=100)
        renderer = fig.canvas.get_renderer()
        min_y0 = min(t.get_window_extent(renderer).y0 for t in ax.get_xticklabels())
        min_x0 = min(t.get_window_extent(renderer).x0 for t in ax.get_yticklabels())
        assert min_y0 >= 0.0
        assert min_x0 >= 0.0
    finally:
        uplt.close(fig)

    # Also verify direct print_figure() (Jupyter inline / plt.savefig path)
    fig, axs = uplt.subplots()
    try:
        ax = axs[0]
        sns.heatmap(mat, ax=ax)
        fig.canvas.print_figure(io.BytesIO(), format="png", dpi=100)
        renderer = fig.canvas.get_renderer()
        min_y0 = min(t.get_window_extent(renderer).y0 for t in ax.get_xticklabels())
        min_x0 = min(t.get_window_extent(renderer).x0 for t in ax.get_yticklabels())
        assert min_y0 >= 0.0
        assert min_x0 >= 0.0
    finally:
        uplt.close(fig)


# ---------------------------------------------------------------------------
# 5. so.Plot.on(uplt.figure()), layout engines, extent, and external legend gap
# ---------------------------------------------------------------------------


def test_so_plot_on_uplt_figure_single_faceted_wrapped_paired(sample_df):
    """so.Plot.on(uplt.figure()) works for single, faceted, wrapped, and paired plots."""
    # Single
    fig = uplt.figure()
    try:
        so.Plot(sample_df, x="x", y="y", color="cat").add(so.Dot()).on(fig).plot()
        fig.savefig(io.BytesIO(), format="png")
        assert len(fig.axes) == 1
    finally:
        uplt.close(fig)

    # Faceted (col, row, col+row, wrapped col, wrapped row)
    for facet_kw, expected_n in [
        ({"col": "cat"}, 3),
        ({"row": "grp"}, 3),
        ({"col": "cat", "row": "grp"}, 9),
        ({"col": "cat", "wrap": 2}, 3),
        ({"row": "grp", "wrap": 2}, 3),
    ]:
        fig = uplt.figure()
        try:
            so.Plot(sample_df, x="x", y="y").add(so.Dot()).facet(**facet_kw).on(
                fig
            ).plot()
            fig.savefig(io.BytesIO(), format="png")
            assert len(fig.axes) == expected_n
        finally:
            uplt.close(fig)

    # Paired (cross=True, cross=False, wrap=2)
    fig = uplt.figure()
    try:
        so.Plot(sample_df).add(so.Dot()).pair(x=["x", "z"], y=["y", "z"]).on(fig).plot()
        fig.savefig(io.BytesIO(), format="png")
        assert len(fig.axes) == 4
        a00, a01, a10, a11 = fig.axes
        assert set(a00.get_shared_x_axes().get_siblings(a00)) == {a00, a10}
        assert set(a00.get_shared_y_axes().get_siblings(a00)) == {a00, a01}
        assert set(a11.get_shared_x_axes().get_siblings(a11)) == {a01, a11}
        assert set(a11.get_shared_y_axes().get_siblings(a11)) == {a10, a11}
    finally:
        uplt.close(fig)

    fig = uplt.figure()
    try:
        so.Plot(sample_df).add(so.Dot()).pair(
            x=["x", "z"], y=["y", "x"], cross=False
        ).on(fig).plot()
        fig.savefig(io.BytesIO(), format="png")
        assert len(fig.axes) == 2
    finally:
        uplt.close(fig)

    fig = uplt.figure()
    try:
        so.Plot(sample_df, y="y").add(so.Dot()).pair(x=["x", "z", "y"], wrap=2).on(
            fig
        ).plot()
        fig.savefig(io.BytesIO(), format="png")
        assert len(fig.axes) == 3
    finally:
        uplt.close(fig)


def test_figure_subplots_sharex_col_and_squeeze_false():
    """fig.subplots honors squeeze=False and sharex='col'/sharey='row'."""
    fig = uplt.figure()
    try:
        axs_2d = fig.subplots(
            nrows=2, ncols=2, sharex="col", sharey="row", squeeze=False
        )
        assert isinstance(axs_2d, np.ndarray)
        assert axs_2d.shape == (2, 2)
        assert set(axs_2d[0, 0].get_shared_x_axes().get_siblings(axs_2d[0, 0])) == {
            axs_2d[0, 0],
            axs_2d[1, 0],
        }
        assert set(axs_2d[0, 0].get_shared_y_axes().get_siblings(axs_2d[0, 0])) == {
            axs_2d[0, 0],
            axs_2d[0, 1],
        }
    finally:
        uplt.close(fig)


@pytest.mark.parametrize("engine", ["tight"])
def test_so_plot_layout_engine_and_extent(sample_df, engine):
    """layout(engine='tight', extent=...) works cleanly on uplt.Figure."""
    fig, axs = uplt.subplots()
    try:
        so.Plot(sample_df, x="x", y="y", color="cat").add(so.Dot()).layout(
            engine=engine, extent=(0.05, 0.05, 0.65, 0.95)
        ).on(axs[0]).plot()
        fig.savefig(io.BytesIO(), format="png")
        pos = axs[0].get_position()
        assert pos.x1 <= 0.66
        assert pos.x0 >= 0.04
    finally:
        uplt.close(fig)


def test_so_plot_external_figure_legend_avoids_dead_right_whitespace(sample_df):
    """External figure legend must not inflate auto_layout right margin by ~0.78 in."""
    fig, axs = uplt.subplots()
    try:
        so.Plot(sample_df, x="x", y="y", color="cat").add(so.Dot()).on(axs[0]).plot()
        fig.savefig(io.BytesIO(), format="png")
        renderer = fig.canvas.get_renderer()
        ax_bb = axs[0].get_window_extent(renderer)
        leg_bb = fig.legends[0].get_window_extent(renderer)
        gap_in = (leg_bb.x0 - ax_bb.x1) / fig.dpi
        assert gap_in < 0.35
    finally:
        uplt.close(fig)


# ---------------------------------------------------------------------------
# 6. Singleton SubplotGrid hashability & swarmplot(ax=axs)
# ---------------------------------------------------------------------------


def test_singleton_subplotgrid_hashability_and_swarmplot():
    """Singleton SubplotGrid is hashable without breaking list equality; swarmplot works."""
    rng = np.random.default_rng(0)
    df = pd.DataFrame(
        {
            "cat": np.repeat(["A", "B"], 15),
            "val": rng.normal(10.0, 2.0, size=30),
            "hue": np.tile(["G1", "G2"], 15),
        }
    )

    fig, axs = uplt.subplots()
    try:
        assert hash(axs) == hash(axs[0])
        assert axs == [axs[0]]
        assert axs == axs[:]
        assert hash(axs) == hash(axs[:])
        assert axs != axs[0]
        mapping = {(axs, "A"): "ok"}
        assert mapping[(axs, "A")] == "ok"

        sns.swarmplot(data=df, x="cat", y="val", hue="hue", ax=axs)
        fig.savefig(io.BytesIO(), format="png")
    finally:
        uplt.close(fig)

    fig, axs = uplt.subplots(nrows=2, ncols=2)
    try:
        # Multi-element SubplotGrid remains unhashable (mutable list contract)
        with pytest.raises(TypeError, match="unhashable"):
            hash(axs)
        # Empty SubplotGrid remains unhashable
        with pytest.raises(TypeError, match="unhashable"):
            hash(uplt.SubplotGrid([]))
        # 2D-indexed singleton SubplotGrid is hashable and works with swarmplot
        assert hash(axs[0, 0]) == hash(axs[0])
        sns.swarmplot(data=df, x="cat", y="val", hue="hue", ax=axs[0, 0])
        fig.savefig(io.BytesIO(), format="png")
    finally:
        uplt.close(fig)


def test_detach_shared_axes_rebinds_surviving_tickers_and_2d_ndarray_colorbar():
    """Detaching a shared sibling for colorbar or delaxes preserves surviving ticks."""
    fig, axs = uplt.subplots(ncols=2)
    try:
        m = axs[1].imshow(np.linspace(0, 1, 9).reshape(3, 3))
        fig.colorbar(m, cax=axs[0])
        axs[1].set_ylim(100, 300)
        fig.canvas.draw()
        assert any(100 <= t <= 300 for t in axs[1].get_yticks())
    finally:
        uplt.close(fig)

    fig2, axs2 = uplt.subplots(ncols=2)
    try:
        fig2.delaxes(axs2[0])
        axs2[1].set_ylim(100, 300)
        fig2.canvas.draw()
        assert any(100 <= t <= 300 for t in axs2[1].get_yticks())
    finally:
        uplt.close(fig2)

    fig3 = uplt.figure()
    try:
        axs2d = fig3.subplots(2, 2, sharex=1, squeeze=False)
        assert fig3._sharex == 1
        m = axs2d[0, 0].imshow(np.arange(4).reshape(2, 2))
        cb = fig3.colorbar(m, ax=axs2d)
        assert cb is not None
    finally:
        uplt.close(fig3)
