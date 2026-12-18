#!/usr/bin/env python3
"""
Regression tests for UltraPlot x Seaborn legend and shim compatibility.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import warnings

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest

import ultraplot as uplt

sns = pytest.importorskip("seaborn")


def _sample_df() -> pd.DataFrame:
    rng = np.random.default_rng(42)
    return pd.DataFrame(
        {
            "x": rng.normal(5, 2, 90),
            "y": rng.normal(10, 3, 90),
            "cat": rng.choice(["A", "B", "C"], 90),
            "size": rng.uniform(10, 100, 90),
            "style": rng.choice(["S1", "S2"], 90),
            "cont_hue": rng.uniform(0, 50, 90),
        }
    )


def _run_subprocess(code: str) -> str:
    env = os.environ.copy()
    env["MPLBACKEND"] = "Agg"
    repo_root = os.path.dirname(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    )
    existing_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = (
        f"{repo_root}{os.pathsep}{existing_pp}" if existing_pp else repo_root
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        check=True,
        capture_output=True,
        text=True,
        env=env,
    )
    return proc.stdout.strip()


@pytest.mark.parametrize(
    "case_name, preamble, move_expr",
    [
        (
            "sns_before_uplt",
            "import seaborn as sns\nimport ultraplot as uplt\nfig, axs = uplt.subplots()",
            "sns.move_legend(axs, 'upper right')",
        ),
        (
            "uplt_before_sns",
            "import ultraplot as uplt\nimport seaborn as sns\nfig, axs = uplt.subplots()",
            "sns.move_legend(axs, 'upper right')",
        ),
        (
            "set_external_true",
            "import seaborn as sns\nimport ultraplot as uplt\nfig, axs = uplt.subplots()\naxs.set_external(True)",
            "sns.move_legend(axs, 'upper right')",
        ),
    ],
)
def test_move_legend_subprocess_import_orders(case_name, preamble, move_expr):
    code = f"""
import json
import pandas as pd
{preamble}
df = pd.DataFrame({{"x": [0, 1, 2, 3], "y": [0, 1, 0, 1], "h": ["a", "a", "b", "b"]}})
sns.scatterplot(data=df, x="x", y="y", hue="h", ax=axs)
{move_expr}
leg = axs[0].get_legend()
print(json.dumps({{
    "uplt_file": uplt.__file__,
    "patched": bool(getattr(sns.move_legend, "_ultraplot", False)),
    "has_leg": leg is not None,
    "labels": [t.get_text() for t in leg.get_texts()] if leg else [],
    "keys": [list(k) for k in axs[0]._legend_dict.keys()],
}}))
uplt.close(fig)
"""
    out = json.loads(_run_subprocess(code))
    assert os.path.samefile(out["uplt_file"], uplt.__file__), case_name
    assert out["patched"], case_name
    assert out["has_leg"], case_name
    assert out["labels"] == ["a", "b"], case_name
    assert out["keys"] == [["upper right", "center"]], case_name


def test_seaborn_shim_is_lazy_and_does_not_import_seaborn():
    code_no_sns = """
import json
import sys
import ultraplot as uplt
fig, axs = uplt.subplots()
axs[0].plot([0, 1], [0, 1], label="a")
axs[0].legend()
uplt.close(fig)
print(json.dumps({"seaborn_loaded": "seaborn" in sys.modules}))
"""
    out_no_sns = json.loads(_run_subprocess(code_no_sns))
    assert out_no_sns["seaborn_loaded"] is False

    code_lazy = """
import json
import ultraplot as uplt
import seaborn as sns
print(json.dumps({"setup_done": bool(uplt._SETUP_DONE)}))
"""
    out_lazy = json.loads(_run_subprocess(code_lazy))
    assert out_lazy["setup_done"] is False


@pytest.mark.parametrize(
    "preamble",
    [
        "import seaborn.objects as so\nimport ultraplot as uplt\nfig, axs = uplt.subplots()",
        "import ultraplot as uplt\nimport seaborn.objects as so\nfig, axs = uplt.subplots()",
    ],
)
def test_seaborn_objects_plot_on_singleton_subplotgrid_import_orders(preamble):
    code = f"""
import json
import pandas as pd
{preamble}
df = pd.DataFrame({{"x": [1, 2, 3], "y": [2, 3, 1]}})
plotter = so.Plot(df, x="x", y="y").add(so.Dot()).on(axs).plot()
print(json.dumps({{
    "patched": bool(getattr(so.Plot.on, "_ultraplot", False)),
    "n_collections": len(axs[0].collections),
    "has_plotter": plotter is not None,
}}))
uplt.close(fig)
"""
    out = json.loads(_run_subprocess(code))
    assert out["patched"] is True
    assert out["has_plotter"] is True
    assert out["n_collections"] >= 1


def test_seaborn_objects_plot_on_2d_singleton_and_rejects_multi_grid():
    so = pytest.importorskip("seaborn.objects")
    df = pd.DataFrame({"x": [1, 2, 3], "y": [2, 3, 1]})

    fig, axs = uplt.subplots(nrows=2, ncols=2)
    try:
        # 2D-indexed axs[0, 0] is a singleton SubplotGrid in UltraPlot
        so.Plot(df, x="x", y="y").add(so.Dot()).on(axs[0, 0]).plot()
        assert len(axs[0, 0][0].collections) >= 1

        # Multi-axes SubplotGrid must still raise TypeError
        with pytest.raises(TypeError, match="Plot.on"):
            so.Plot(df, x="x", y="y").add(so.Dot()).on(axs)
    finally:
        uplt.close(fig)


def test_move_legend_axes_singleton_grid_panel_roundtrip_and_error_safety():
    df = _sample_df()
    fig, axs = uplt.subplots()
    try:
        sns.scatterplot(data=df, x="x", y="y", hue="cat", ax=axs)
        expected_labels = [t.get_text() for t in axs[0].get_legend().get_texts()]

        # Move on singleton SubplotGrid without ax.external()
        sns.move_legend(
            axs, "upper right", title="Group", title_fontsize=12, frameon=False
        )
        leg = axs[0].get_legend()
        assert leg is not None
        assert [t.get_text() for t in leg.get_texts()] == expected_labels
        assert leg.get_title().get_text() == "Group"
        assert leg.get_title().get_fontsize() == pytest.approx(12)
        assert leg.legendPatch.get_visible() is False
        assert list(axs[0]._legend_dict.keys()) == [("upper right", "center")]

        # Move to an outer UltraPlot panel
        sns.move_legend(axs, "r")
        assert axs[0].get_legend() is None
        assert list(axs[0]._legend_dict.keys()) == [("right", "center")]
    finally:
        uplt.close(fig)

    # Multi-axes SubplotGrid must still raise TypeError
    fig2, axs2 = uplt.subplots(ncols=2)
    try:
        axs2[0].plot([0, 1], [0, 1], label="A")
        axs2[0].legend()
        with pytest.raises(TypeError, match="seaborn Grid or matplotlib Axes"):
            sns.move_legend(axs2, "upper right")
    finally:
        uplt.close(fig2)


def test_move_legend_facetgrid():
    df = _sample_df()
    g = sns.FacetGrid(df, col="style", hue="cat")
    g.map_dataframe(sns.scatterplot, x="x", y="y")
    g.add_legend()
    try:
        expected = [t.get_text() for t in g.legend.get_texts()]
        sns.move_legend(g, "upper center", bbox_to_anchor=(0.5, 1.02))
        assert g.legend is not None
        assert [t.get_text() for t in g.legend.get_texts()] == expected
    finally:
        plt.close(g.figure)


def test_bare_ax_legend_preserves_get_legend_and_move_legend():
    df = _sample_df()

    # Seaborn plot followed by bare ax.legend() and sns.move_legend()
    fig, axs = uplt.subplots()
    try:
        ax = axs[0]
        sns.scatterplot(data=df, x="x", y="y", hue="cat", ax=ax)
        expected_labels = [t.get_text() for t in ax.get_legend().get_texts()]

        ret = ax.legend()
        assert ax.get_legend() is ret
        assert [t.get_text() for t in ret.get_texts()] == expected_labels
        assert len(ax._legend_dict) == 1

        sns.move_legend(ax, "upper left")
        moved = ax.get_legend()
        assert moved is not None
        assert [t.get_text() for t in moved.get_texts()] == expected_labels
        assert list(ax._legend_dict.keys()) == [("upper left", "center")]
    finally:
        uplt.close(fig)

    # Native UltraPlot plot followed by repeated bare ax.legend()
    fig2, axs2 = uplt.subplots()
    try:
        ax = axs2[0]
        ax.plot([0, 1], [0, 1], label="A")
        leg1 = ax.legend()
        assert ax.get_legend() is leg1
        leg2 = ax.legend()
        assert ax.get_legend() is leg2
        assert leg2 is not leg1
        assert len(ax._legend_dict) == 1
    finally:
        uplt.close(fig2)

    # Seaborn plot + newly added user artist + bare ax.legend()
    fig3, axs3 = uplt.subplots()
    try:
        ax = axs3[0]
        sns.scatterplot(data=df, x="x", y="y", hue="cat", ax=ax)
        ax.axhline(10.0, color="k", label="threshold")
        leg = ax.legend()
        assert ax.get_legend() is leg
        labels = [t.get_text() for t in leg.get_texts()]
        assert "threshold" in labels
        assert {"A", "B", "C"}.issubset(set(labels))
    finally:
        uplt.close(fig3)


@pytest.mark.parametrize(
    "plot_name, plot_fn",
    [
        (
            "scatterplot",
            lambda df, ax: sns.scatterplot(data=df, x="x", y="y", hue="cat", ax=ax),
        ),
        (
            "histplot",
            lambda df, ax: sns.histplot(data=df, x="x", hue="cat", ax=ax),
        ),
        (
            "kdeplot",
            lambda df, ax: sns.kdeplot(data=df, x="x", hue="cat", ax=ax),
        ),
        (
            "ecdfplot",
            lambda df, ax: sns.ecdfplot(data=df, x="x", hue="cat", ax=ax),
        ),
        (
            "rugplot",
            lambda df, ax: sns.rugplot(data=df, x="x", hue="cat", ax=ax),
        ),
    ],
)
def test_ax_legend_outer_panel_replaces_seaborn_inner_legend_no_duplicate(
    plot_name, plot_fn
):
    df = _sample_df()
    fig, axs = uplt.subplots()
    try:
        ax = axs[0]
        plot_fn(df, ax)
        expected_labels = [t.get_text() for t in ax.get_legend().get_texts()]

        outer = ax.legend(loc="r")
        assert ax.get_legend() is None, f"{plot_name} left duplicate inner legend"
        assert list(ax._legend_dict.keys()) == [("right", "center")]
        assert [t.get_text() for t in outer.get_texts()] == expected_labels
        assert set(expected_labels) == {"A", "B", "C"}
        assert outer.get_title().get_text() == "cat"
    finally:
        uplt.close(fig)


def test_native_ultraplot_dual_inset_and_outer_legends_preserved():
    fig, axs = uplt.subplots()
    try:
        ax = axs[0]
        (h1,) = ax.plot([0, 1], [0, 1], label="a")
        (h2,) = ax.plot([0, 1], [1, 0], label="b")
        inner = ax.legend(loc="best")
        outer = ax.legend([h1, h2], loc="bottom")
        assert ax.get_legend() is inner
        assert outer is not inner
        assert len(ax._legend_dict) == 2
    finally:
        uplt.close(fig)


def test_multi_section_seaborn_legend_order_and_no_double_permutation():
    df = _sample_df()

    # Baseline Matplotlib multi-section scatterplot legend order
    mfig, max_ = plt.subplots()
    try:
        sns.scatterplot(
            data=df, x="x", y="y", hue="cat", size="size", style="style", ax=max_
        )
        mpl_labels = [t.get_text() for t in max_.get_legend().get_texts()]
    finally:
        plt.close(mfig)

    # UltraPlot must match Matplotlib order initially, after move_legend, and on native rebuild
    ufig, uaxs = uplt.subplots()
    try:
        ax = uaxs[0]
        sns.scatterplot(
            data=df, x="x", y="y", hue="cat", size="size", style="style", ax=ax
        )
        leg_init = ax.get_legend()
        assert leg_init._ncols == 1
        assert [t.get_text() for t in leg_init.get_texts()] == mpl_labels

        sns.move_legend(ax, "upper left")
        leg_moved = ax.get_legend()
        assert leg_moved._ncols == 1
        assert [t.get_text() for t in leg_moved.get_texts()] == mpl_labels

        # Multi-column move_legend preserves logical Matplotlib order without C-order transpose
        sns.move_legend(ax, "lower right", ncols=2)
        leg_2col = ax.get_legend()
        assert leg_2col._ncols == 2
        assert [t.get_text() for t in leg_2col.get_texts()] == mpl_labels

        # Outer panel reuse preserves multi-section order and single-column layout
        rebuilt = ax.legend(loc="r")
        assert rebuilt._ncols == 1
        assert [t.get_text() for t in rebuilt.get_texts()] == mpl_labels
    finally:
        uplt.close(ufig)

    # Continuous hue legend preserves ascending numeric order (not ncols=3 scrambled)
    mfig2, max2 = plt.subplots()
    ufig2, uaxs2 = uplt.subplots()
    try:
        sns.scatterplot(data=df, x="x", y="y", hue="cont_hue", ax=max2)
        sns.scatterplot(data=df, x="x", y="y", hue="cont_hue", ax=uaxs2[0])
        assert [t.get_text() for t in uaxs2[0].get_legend().get_texts()] == [
            t.get_text() for t in max2.get_legend().get_texts()
        ]
    finally:
        plt.close(mfig2)
        uplt.close(ufig2)


def test_fig_legend_positional_axes_and_subplotgrid():
    df = _sample_df()

    # Positional single Axes with seaborn scatterplot, histplot, and kdeplot
    for plot_fn in (
        lambda ax: sns.scatterplot(data=df, x="x", y="y", hue="cat", ax=ax),
        lambda ax: sns.histplot(data=df, x="x", hue="cat", ax=ax),
        lambda ax: sns.kdeplot(data=df, x="x", hue="cat", ax=ax),
    ):
        fig, axs = uplt.subplots()
        try:
            plot_fn(axs[0])
            expected = [t.get_text() for t in axs[0].get_legend().get_texts()]
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                leg = fig.legend(axs[0])
            bad = [
                str(w.message)
                for w in caught
                if "does not support handles" in str(w.message)
            ]
            assert bad == []
            assert [t.get_text() for t in leg.get_texts()] == expected
        finally:
            uplt.close(fig)

    # Positional SubplotGrid spanning multiple subplots
    fig2, axs2 = uplt.subplots(ncols=2)
    try:
        axs2[0].plot([0, 1], [0, 1], label="Left")
        axs2[1].plot([0, 1], [1, 0], label="Right")
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            leg = fig2.legend(axs2, loc="b")
        bad = [
            str(w.message)
            for w in caught
            if "does not support handles" in str(w.message)
        ]
        assert bad == []
        assert [t.get_text() for t in leg.get_texts()] == ["Left", "Right"]
    finally:
        uplt.close(fig2)


def test_repeated_bare_legend_rebuild_and_late_seaborn_external():
    """Repeated bare ax.legend() preserves proxy entries; late seaborn works in external()."""
    dfh = pd.DataFrame({"x": [0, 1, 2, 3, 4, 5], "h": ["A", "A", "A", "B", "B", "B"]})
    fig, axs = uplt.subplots()
    try:
        sns.histplot(data=dfh, x="x", hue="h", ax=axs[0])
        l1 = axs[0].legend()
        assert [t.get_text() for t in l1.get_texts()] == ["A", "B"]
        l2 = axs[0].legend()
        assert [t.get_text() for t in l2.get_texts()] == ["A", "B"]
        lf = fig.legend(axs[0], loc="b")
        assert [t.get_text() for t in lf.get_texts()] == ["A", "B"]
    finally:
        uplt.close(fig)

    code = """
import json
import pandas as pd
import ultraplot as uplt
fig, axs = uplt.subplots()
import seaborn as sns
df = pd.DataFrame({"x": [0, 1, 2, 3], "y": [0, 1, 0, 1], "h": ["a", "a", "b", "b"]})
with axs.external():
    sns.scatterplot(data=df, x="x", y="y", hue="h", ax=axs)
sns.move_legend(axs, "upper right")
leg = axs[0].get_legend()
print(json.dumps({"labels": [t.get_text() for t in leg.get_texts()] if leg else []}))
uplt.close(fig)
"""
    out = json.loads(_run_subprocess(code))
    assert out["labels"] == ["a", "b"]
