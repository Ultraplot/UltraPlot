#!/usr/bin/env python3
"""
Regression tests for UltraPlot x Seaborn plotting API compatibility (Cluster A).
"""

import io
import warnings

import matplotlib.colors as mcolors
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest

import ultraplot as uplt

sns = pytest.importorskip("seaborn")


def _legend_labels(ax):
    leg = ax.get_legend()
    if leg is None:
        return None
    return [t.get_text() for t in leg.get_texts()]


# ---------------------------------------------------------------------------
# 1. barplot / countplot(orient="h") — native barh(y, width, height) semantics
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("use_external", [False, True])
@pytest.mark.parametrize(
    "name,fn,extra_kw",
    [
        (
            "barplot",
            sns.barplot,
            {"x": "val", "y": "cat", "hue": "hue", "orient": "h", "seed": 0},
        ),
        ("countplot", sns.countplot, {"y": "cat", "hue": "hue", "orient": "h"}),
    ],
)
def test_seaborn_horizontal_bar_and_count_geometry(use_external, name, fn, extra_kw):
    rng = np.random.default_rng(42)
    df = pd.DataFrame(
        {
            "cat": rng.choice(["A", "B", "C"], size=90),
            "val": rng.uniform(10, 30, size=90),
            "hue": rng.choice(["G1", "G2"], size=90),
        }
    )

    mfig, max_ = plt.subplots()
    fn(data=df, ax=max_, **extra_kw)
    mfig.canvas.draw()

    ufig, uaxs = uplt.subplots(span=False)
    uax = uaxs[0]
    if use_external:
        with uax.external():
            fn(data=df, ax=uax, **extra_kw)
    else:
        fn(data=df, ax=uax, **extra_kw)
    ufig.canvas.draw()

    assert len(uax.patches) == len(max_.patches)
    for mp, up in zip(max_.patches, uax.patches):
        assert up.get_width() == pytest.approx(mp.get_width(), rel=1e-6, abs=1e-6)
        assert up.get_height() == pytest.approx(mp.get_height(), rel=1e-6, abs=1e-6)
        assert up.get_x() == pytest.approx(mp.get_x(), rel=1e-6, abs=1e-6)
        assert up.get_y() == pytest.approx(mp.get_y(), rel=1e-6, abs=1e-6)

    assert uax.get_xlim() == pytest.approx(max_.get_xlim(), rel=1e-3)
    assert uax.get_ylim() == pytest.approx(max_.get_ylim(), rel=1e-3)
    assert uax.get_xlabel() == max_.get_xlabel()
    assert uax.get_ylabel() == max_.get_ylabel()
    assert set(_legend_labels(uax)) == set(_legend_labels(max_))
    assert len(_legend_labels(uax)) == len(_legend_labels(max_))

    plt.close(mfig)
    uplt.close(ufig)


def test_native_hist_horizontal_and_barh_ultraplot_semantics():
    # Native UltraPlot barh keeps its documented width=thickness (relative) and height=length,
    # and internal redirects like ax.hist(..., orientation="horizontal") work cleanly.
    ufig, uaxs = uplt.subplots(ncols=2)
    try:
        bars_native = uaxs[0].barh(y=[0, 1, 2], height=[5.0, 12.0, 8.0], width=0.5)
        assert [p.get_width() for p in bars_native.patches] == pytest.approx(
            [5.0, 12.0, 8.0]
        )
        assert [p.get_height() for p in bars_native.patches] == pytest.approx(
            [0.5, 0.5, 0.5]
        )

        rng = np.random.default_rng(7)
        vals = rng.normal(size=80)
        counts, bins, patches = uaxs[1].hist(vals, bins=10, orientation="horizontal")
        assert len(patches) == 10
        assert sum(counts) == pytest.approx(80)
    finally:
        uplt.close(ufig)


# ---------------------------------------------------------------------------
# 2. barplot / countplot(native_scale=True) — non-uniform numeric x widths
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("use_external", [False, True])
@pytest.mark.parametrize("log_scale", [False, (True, False)])
def test_seaborn_bar_native_scale_nonuniform_widths(use_external, log_scale):
    rng = np.random.default_rng(42)
    df = pd.DataFrame(
        {
            "x_num": np.repeat([1, 2, 10], 20),
            "val": rng.uniform(10, 25, size=60),
        }
    )

    for fn, kw in [
        (sns.barplot, dict(x="x_num", y="val", native_scale=True, log_scale=log_scale)),
        (sns.countplot, dict(x="x_num", native_scale=True, log_scale=log_scale)),
    ]:
        mfig, max_ = plt.subplots()
        fn(data=df, ax=max_, **kw)
        mfig.canvas.draw()

        ufig, uaxs = uplt.subplots(span=False)
        uax = uaxs[0]
        if use_external:
            with uax.external():
                fn(data=df, ax=uax, **kw)
        else:
            fn(data=df, ax=uax, **kw)
        ufig.canvas.draw()

        mpl_widths = [p.get_width() for p in max_.patches]
        uplt_widths = [p.get_width() for p in uax.patches]
        assert uplt_widths == pytest.approx(mpl_widths, rel=1e-6)
        assert uax.get_xlim() == pytest.approx(max_.get_xlim(), rel=1e-3)

        plt.close(mfig)
        uplt.close(ufig)


def test_seaborn_barplot_native_scale_horizontal():
    rng = np.random.default_rng(7)
    df = pd.DataFrame(
        {
            "y_num": np.repeat([1, 2, 10], 15),
            "val": rng.uniform(5, 20, size=45),
        }
    )
    mfig, max_ = plt.subplots()
    sns.barplot(data=df, x="val", y="y_num", orient="h", native_scale=True, ax=max_)
    mfig.canvas.draw()

    ufig, uaxs = uplt.subplots(span=False)
    sns.barplot(data=df, x="val", y="y_num", orient="h", native_scale=True, ax=uaxs[0])
    ufig.canvas.draw()

    assert [p.get_width() for p in uaxs[0].patches] == pytest.approx(
        [p.get_width() for p in max_.patches], rel=1e-6
    )
    assert [p.get_height() for p in uaxs[0].patches] == pytest.approx(
        [p.get_height() for p in max_.patches], rel=1e-6
    )
    plt.close(mfig)
    uplt.close(ufig)


# ---------------------------------------------------------------------------
# 3. 1D histplot — absolute bar widths across scales, orientations, multiples
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("use_external", [False, True])
@pytest.mark.parametrize(
    "desc,kwargs",
    [
        ("x_big_vert", dict(x="x_big")),
        ("x_big_horiz", dict(y="x_big")),
        ("x_small_vert", dict(x="x_small")),
        ("x_small_horiz", dict(y="x_small")),
        ("log_scale_true", dict(x="x_pos", log_scale=True)),
        ("log_scale_base2", dict(x="x_pos", log_scale=2)),
        ("hue_dodge", dict(x="x_big", hue="cat", multiple="dodge")),
        ("hue_stack", dict(x="x_big", hue="cat", multiple="stack")),
    ],
)
def test_seaborn_1d_histplot_bar_geometries(use_external, desc, kwargs):
    rng = np.random.default_rng(42)
    df = pd.DataFrame(
        {
            "x_big": rng.normal(500.0, 200.0, 120),
            "x_small": rng.normal(0.05, 0.02, 120),
            "x_pos": rng.lognormal(1.0, 0.6, 120),
            "cat": rng.choice(["A", "B", "C"], 120),
        }
    )

    mfig, max_ = plt.subplots()
    sns.histplot(data=df, ax=max_, **kwargs)
    mfig.savefig(io.BytesIO(), format="png")

    ufig, uaxs = uplt.subplots(span=False)
    uax = uaxs[0]
    if use_external:
        with uax.external():
            sns.histplot(data=df, ax=uax, **kwargs)
    else:
        sns.histplot(data=df, ax=uax, **kwargs)
    ufig.savefig(io.BytesIO(), format="png")

    assert len(uax.patches) == len(max_.patches)
    for mp, up in zip(max_.patches, uax.patches):
        assert up.get_width() == pytest.approx(mp.get_width(), rel=1e-6, abs=1e-9)
        assert up.get_height() == pytest.approx(mp.get_height(), rel=1e-6, abs=1e-9)
        assert up.get_x() == pytest.approx(mp.get_x(), rel=1e-6, abs=1e-9)
        assert up.get_y() == pytest.approx(mp.get_y(), rel=1e-6, abs=1e-9)

    assert uax.get_xlim() == pytest.approx(max_.get_xlim(), rel=1e-3, abs=1e-6)
    assert uax.get_ylim() == pytest.approx(max_.get_ylim(), rel=1e-3, abs=1e-6)
    assert uax.get_xlabel() == max_.get_xlabel()
    assert uax.get_ylabel() == max_.get_ylabel()

    plt.close(mfig)
    uplt.close(ufig)


def test_seaborn_1d_histplot_datetime():
    dates = pd.date_range("2024-01-01", periods=60, freq="D")
    df = pd.DataFrame({"date": dates})

    mfig, max_ = plt.subplots()
    sns.histplot(data=df, x="date", ax=max_)
    mfig.canvas.draw()

    ufig, uaxs = uplt.subplots(span=False)
    sns.histplot(data=df, x="date", ax=uaxs[0])
    ufig.canvas.draw()

    assert [p.get_width() for p in uaxs[0].patches] == pytest.approx(
        [p.get_width() for p in max_.patches], rel=1e-6
    )
    assert uaxs[0].get_xlabel() == "date"
    assert uaxs[0].get_ylabel() == "Count"
    plt.close(mfig)
    uplt.close(ufig)


# ---------------------------------------------------------------------------
# 4. heatmap (and 2D histplot) — [0..N] x [0..M] cell edges & continuous Norm
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("use_external", [False, True])
def test_seaborn_heatmap_cell_alignment_and_continuous_norm(use_external):
    mat = pd.DataFrame(
        np.arange(20, dtype=float).reshape(4, 5),
        index=["R0", "R1", "R2", "R3"],
        columns=["C0", "C1", "C2", "C3", "C4"],
    )

    mfig, max_ = plt.subplots()
    sns.heatmap(mat, annot=True, linewidths=1, linecolor="black", ax=max_)
    mfig.canvas.draw()

    ufig, uaxs = uplt.subplots(span=False)
    uax = uaxs[0]
    if use_external:
        with uax.external():
            sns.heatmap(mat, annot=True, linewidths=1, linecolor="black", ax=uax)
    else:
        sns.heatmap(mat, annot=True, linewidths=1, linecolor="black", ax=uax)
    ufig.canvas.draw()

    coords_m = max_.collections[0].get_coordinates()
    coords_u = uax.collections[0].get_coordinates()
    np.testing.assert_allclose(coords_u, coords_m)
    assert coords_u[0, 0].tolist() == [0.0, 0.0]
    assert coords_u[-1, -1].tolist() == [5.0, 4.0]
    assert uax.get_xlim() == pytest.approx((0.0, 5.0))
    assert uax.get_ylim() == pytest.approx((4.0, 0.0))
    np.testing.assert_allclose(uax.get_xticks(), max_.get_xticks())
    np.testing.assert_allclose(uax.get_yticks(), max_.get_yticks())
    assert not isinstance(uax.collections[0].norm, uplt.DiscreteNorm)
    assert isinstance(uax.collections[0].norm, mcolors.Normalize)
    assert uax.collections[0].get_clim() == pytest.approx(
        max_.collections[0].get_clim()
    )

    plt.close(mfig)
    uplt.close(ufig)


def test_seaborn_heatmap_vmin_vmax_robust_center_cmap_mask_norm():
    rng = np.random.default_rng(123)
    mat = pd.DataFrame(rng.normal(0, 2.0, size=(5, 6)))
    mat_outlier = mat.copy()
    mat_outlier.iloc[0, 0] = 500.0
    mat_pos = pd.DataFrame(np.exp(rng.uniform(0, 4, size=(4, 5))))
    mask = np.triu(np.ones_like(mat, dtype=bool))

    cases = [
        ("vmin_vmax", mat, dict(vmin=-3, vmax=3)),
        ("robust", mat_outlier, dict(robust=True)),
        ("center", mat, dict(center=0)),
        ("diverging_cmap_no_center", mat, dict(cmap="coolwarm", vmin=-1, vmax=5)),
        ("qualitative_cmap", mat, dict(cmap="Set2")),
        ("masked", mat, dict(mask=mask)),
        ("log_norm", mat_pos, dict(norm=mcolors.LogNorm())),
    ]

    for desc, data, kw in cases:
        mfig, max_ = plt.subplots()
        sns.heatmap(data, ax=max_, **kw)
        mfig.canvas.draw()

        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            ufig, uaxs = uplt.subplots(span=False)
            sns.heatmap(data, ax=uaxs[0], **kw)
            ufig.canvas.draw()

        uplt_warns = [
            w for w in caught if issubclass(w.category, uplt.warnings.UltraPlotWarning)
        ]
        assert uplt_warns == [], f"Unexpected UltraPlotWarning in {desc}: {uplt_warns}"

        mmesh = max_.collections[0]
        umesh = uaxs[0].collections[0]
        assert type(umesh.norm) is type(mmesh.norm), desc
        assert umesh.get_clim() == pytest.approx(mmesh.get_clim(), rel=1e-6), desc
        np.testing.assert_allclose(umesh.get_coordinates(), mmesh.get_coordinates())
        np.testing.assert_allclose(
            umesh.get_facecolors(), mmesh.get_facecolors(), atol=1e-6
        )

        plt.close(mfig)
        uplt.close(ufig)


def test_seaborn_2d_histplot_uses_continuous_norm():
    rng = np.random.default_rng(42)
    df = pd.DataFrame({"x": rng.normal(size=200), "y": rng.normal(size=200)})

    mfig, max_ = plt.subplots()
    sns.histplot(df, x="x", y="y", ax=max_)
    mfig.canvas.draw()

    ufig, uaxs = uplt.subplots(span=False)
    sns.histplot(df, x="x", y="y", ax=uaxs[0])
    ufig.canvas.draw()

    assert not isinstance(uaxs[0].collections[0].norm, uplt.DiscreteNorm)
    assert type(uaxs[0].collections[0].norm) is type(max_.collections[0].norm)
    assert uaxs[0].collections[0].get_clim() == pytest.approx(
        max_.collections[0].get_clim()
    )
    plt.close(mfig)
    uplt.close(ufig)


def test_native_pcolormesh_preserves_centered_edges_and_discrete_norm():
    data = np.arange(12.0).reshape(3, 4)
    ufig, uaxs = uplt.subplots()
    mesh = uaxs[0].pcolormesh(data)
    ufig.canvas.draw()
    coords = mesh.get_coordinates()
    assert coords[0, 0].tolist() == pytest.approx([-0.5, -0.5])
    assert coords[-1, -1].tolist() == pytest.approx([3.5, 2.5])
    assert isinstance(mesh.norm, uplt.DiscreteNorm)
    uplt.close(ufig)


# ---------------------------------------------------------------------------
# 5. boxplot(orient="h") and bxp — do not autoreverse x-axis
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("use_external", [False, True])
@pytest.mark.parametrize("hue", [None, "grp"])
def test_seaborn_boxplot_orient_h_not_inverted(use_external, hue):
    rng = np.random.default_rng(0)
    df = pd.DataFrame(
        {
            "cat": np.repeat(["A", "B", "C"], 20),
            "val": rng.normal(20, 4, size=60),
            "grp": np.tile(["G1", "G2"], 30),
        }
    )

    mfig, max_ = plt.subplots()
    sns.boxplot(data=df, x="val", y="cat", hue=hue, orient="h", ax=max_)
    mfig.canvas.draw()

    ufig, uaxs = uplt.subplots(span=False)
    uax = uaxs[0]
    if use_external:
        with uax.external():
            sns.boxplot(data=df, x="val", y="cat", hue=hue, orient="h", ax=uax)
    else:
        sns.boxplot(data=df, x="val", y="cat", hue=hue, orient="h", ax=uax)
    ufig.canvas.draw()

    assert not max_.xaxis_inverted()
    assert not uax.xaxis_inverted()
    assert uax.get_xlim() == pytest.approx(max_.get_xlim(), rel=1e-2)
    assert uax.get_xlabel() == max_.get_xlabel()
    assert uax.get_ylabel() == max_.get_ylabel()

    plt.close(mfig)
    uplt.close(ufig)


def test_direct_bxp_horizontal_not_inverted_while_native_plot_autoreverses():
    stats = [
        {
            "med": 20.0,
            "q1": 15.0,
            "q3": 25.0,
            "whislo": 8.0,
            "whishi": 32.0,
            "fliers": [],
        },
        {
            "med": 18.0,
            "q1": 14.0,
            "q3": 23.0,
            "whislo": 9.0,
            "whishi": 30.0,
            "fliers": [],
        },
    ]
    import inspect

    fig, axs = uplt.subplots(ncols=2, share=False)
    bxp_kw = (
        {"orientation": "horizontal"}
        if "orientation" in inspect.signature(plt.Axes.bxp).parameters
        else {"vert": False}
    )
    axs[0].bxp(stats, **bxp_kw)
    axs[1].plot([10, 5, 1], [1, 2, 3])
    fig.canvas.draw()

    assert not axs[0].xaxis_inverted()
    assert axs[1].xaxis_inverted()
    uplt.close(fig)


# ---------------------------------------------------------------------------
# 6. scatterplot / stripplot / swarmplot(hue=None) — RGB/RGBA color handling
# ---------------------------------------------------------------------------


def test_seaborn_scatterplot_rgb_and_rgba_no_warning_or_colormapping():
    # N=20: no spurious *c* UserWarning
    df20 = pd.DataFrame(
        {"x": np.arange(20, dtype=float), "y": np.arange(20, dtype=float)}
    )
    with warnings.catch_warnings(record=True) as wl20:
        warnings.simplefilter("always")
        ufig, uaxs = uplt.subplots()
        sns.scatterplot(data=df20, x="x", y="y", ax=uaxs[0])
        ufig.canvas.draw()
    c_warns = [w for w in wl20 if "*c* argument" in str(w.message)]
    assert c_warns == []
    assert uaxs[0].collections[0].get_array() is None
    uplt.close(ufig)

    # N=3 default RGB & N=4 explicit RGBA: uniform facecolor, array=None, 0 warnings
    for n, extra in [(3, {}), (4, {"color": (0.15, 0.45, 0.75, 0.5)})]:
        df = pd.DataFrame(
            {
                "x": np.arange(1, n + 1, dtype=float),
                "y": np.arange(1, n + 1, dtype=float),
            }
        )
        mfig, max_ = plt.subplots()
        sns.scatterplot(data=df, x="x", y="y", ax=max_, **extra)
        mfig.canvas.draw()

        with warnings.catch_warnings(record=True) as wl:
            warnings.simplefilter("always")
            ufig, uaxs = uplt.subplots()
            sns.scatterplot(data=df, x="x", y="y", ax=uaxs[0], **extra)
            ufig.canvas.draw()

        c_warns = [w for w in wl if "*c* argument" in str(w.message)]
        assert c_warns == []
        ucol = uaxs[0].collections[0]
        mcol = max_.collections[0]
        assert ucol.get_array() is None
        assert len(ucol.get_facecolors()) == len(mcol.get_facecolors())
        if "color" in extra:
            np.testing.assert_allclose(
                ucol.get_facecolors(), mcol.get_facecolors(), atol=1e-6
            )
        else:
            # Uniform single RGB color (not colormapped white/orange/purple)
            assert ucol.get_facecolors().shape == (1, 4)
            assert not np.allclose(ucol.get_facecolors()[0, :3], [1.0, 1.0, 1.0])

        plt.close(mfig)
        uplt.close(ufig)


@pytest.mark.parametrize("fn", [sns.stripplot, sns.swarmplot])
def test_seaborn_strip_and_swarm_rgb_rgba_triplicates_and_quadruplicates(fn):
    df = pd.DataFrame(
        {
            "cat": ["N3"] * 3 + ["N4"] * 4 + ["N5"] * 5,
            "val": [1.0, 2.0, 3.0, 1.0, 2.0, 3.0, 4.0, 1.0, 2.0, 3.0, 4.0, 5.0],
        }
    )

    for extra in [{}, {"color": (0.2, 0.5, 0.8, 0.6)}]:
        with warnings.catch_warnings(record=True) as wl:
            warnings.simplefilter("always")
            ufig, uaxs = uplt.subplots(span=False)
            fn(data=df, x="cat", y="val", ax=uaxs[0], **extra)
            ufig.canvas.draw()

        c_warns = [w for w in wl if "*c* argument" in str(w.message)]
        assert c_warns == []
        for col in uaxs[0].collections:
            assert col.get_array() is None
            fcs = col.get_facecolors()
            assert fcs.shape == (1, 4)
            if "color" in extra:
                np.testing.assert_allclose(fcs[0], extra["color"], atol=1e-6)
        uplt.close(ufig)


def test_direct_scatter_explicit_color_vs_scalar_c():
    fig, axs = uplt.subplots(ncols=2, share=False)
    with warnings.catch_warnings(record=True) as wl:
        warnings.simplefilter("always")
        # Explicit color=(r, g, b) on N=3 must never colormap
        col_rgb = axs[0].scatter([1, 2, 3], [1, 2, 3], color=(0.2, 0.4, 0.6))
        # Explicit c=1D numeric values on N=4 must still colormap
        vals = np.array([0.1, 0.2, 0.3, 0.4])
        col_scalar = axs[1].scatter([1, 2, 3, 4], [1, 2, 3, 4], c=vals, cmap="turbo")
        fig.canvas.draw()

    c_warns = [w for w in wl if "*c* argument" in str(w.message)]
    assert c_warns == []
    assert col_rgb.get_array() is None
    np.testing.assert_allclose(col_rgb.get_facecolors(), [[0.2, 0.4, 0.6, 1.0]])
    np.testing.assert_allclose(col_scalar.get_array(), vals)
    assert "turbo" in col_scalar.get_cmap().name
    uplt.close(fig)


# ---------------------------------------------------------------------------
# 7. autoformat & autolabels metadata leakage suppression (plain & external)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("use_external", [False, True])
def test_seaborn_lineplot_labels_and_legends_no_leakage(use_external):
    rng = np.random.default_rng(42)
    t = np.repeat(np.arange(1, 10), 6)
    df = pd.DataFrame(
        {
            "time_step": t,
            "signal": np.sin(t / 2.0) + rng.normal(0, 0.2, len(t)),
            "cat": np.tile(["A", "B", "C"], len(t) // 3),
        }
    )

    for kw, expected_legend in [
        ({}, None),
        ({"hue": "cat"}, ["A", "B", "C"]),
        ({"hue": "cat", "errorbar": None}, ["A", "B", "C"]),
        ({"hue": "cat", "err_style": "bars"}, ["A", "B", "C"]),
    ]:
        ufig, uaxs = uplt.subplots(span=False)
        uax = uaxs[0]
        if use_external:
            with uax.external():
                sns.lineplot(data=df, x="time_step", y="signal", ax=uax, **kw)
        else:
            sns.lineplot(data=df, x="time_step", y="signal", ax=uax, **kw)
        ufig.canvas.draw()

        assert uax.get_xlabel() == "time_step"
        assert uax.get_ylabel() == "signal"
        labels = _legend_labels(uax)
        if expected_legend is None:
            assert labels is None
        else:
            assert set(labels) == set(expected_legend)
            assert len(labels) == len(expected_legend)
        uplt.close(ufig)


@pytest.mark.parametrize("use_external", [False, True])
def test_seaborn_histplot_and_kdeplot_no_label_or_artist_leakage(use_external):
    rng = np.random.default_rng(42)
    df = pd.DataFrame(
        {
            "foo_x": rng.normal(5, 2, 100),
            "cat": rng.choice(["A", "B", "C"], 100),
        }
    )

    ufig, uaxs = uplt.subplots(ncols=3, span=False, share=False)
    calls = [
        (uaxs[0], sns.histplot, dict(data=df, x="foo_x", hue="cat")),
        (uaxs[1], sns.kdeplot, dict(data=df, x="foo_x", hue="cat", multiple="stack")),
        (uaxs[2], sns.kdeplot, dict(data=df, x="foo_x", hue="cat", multiple="fill")),
    ]
    for ax, fn, kw in calls:
        if use_external:
            with ax.external():
                fn(ax=ax, **kw)
        else:
            fn(ax=ax, **kw)
    ufig.canvas.draw()

    assert uaxs[0].get_xlabel() == "foo_x"
    assert uaxs[0].get_ylabel() == "Count"
    assert uaxs[0].get_legend_handles_labels()[1] == []

    assert uaxs[1].get_xlabel() == "foo_x"
    assert uaxs[1].get_ylabel() == "Density"
    assert uaxs[1].get_legend_handles_labels()[1] == []

    assert uaxs[2].get_xlabel() == "foo_x"
    assert uaxs[2].get_ylabel() == "Density"
    assert uaxs[2].get_legend_handles_labels()[1] == []
    uplt.close(ufig)


@pytest.mark.parametrize("use_external", [False, True])
@pytest.mark.parametrize(
    "name,fn,kw,exp_x,exp_y,has_hue",
    [
        ("strip_nohue", sns.stripplot, dict(x="cat", y="val"), "cat", "val", False),
        (
            "strip_hue",
            sns.stripplot,
            dict(x="cat", y="val", hue="hue", dodge=True),
            "cat",
            "val",
            True,
        ),
        ("swarm_nohue", sns.swarmplot, dict(x="cat", y="val"), "cat", "val", False),
        (
            "swarm_hue",
            sns.swarmplot,
            dict(x="cat", y="val", hue="hue"),
            "cat",
            "val",
            True,
        ),
        ("point_nohue", sns.pointplot, dict(x="cat", y="val"), "cat", "val", False),
        (
            "point_hue",
            sns.pointplot,
            dict(x="cat", y="val", hue="hue"),
            "cat",
            "val",
            True,
        ),
        ("bar_nohue", sns.barplot, dict(x="cat", y="val"), "cat", "val", False),
        ("bar_hue", sns.barplot, dict(x="cat", y="val", hue="hue"), "cat", "val", True),
        ("count_nohue", sns.countplot, dict(x="cat"), "cat", "count", False),
        ("count_hue", sns.countplot, dict(x="cat", hue="hue"), "cat", "count", True),
    ],
)
def test_seaborn_categorical_no_label_hijack_or_legend_pollution(
    use_external, name, fn, kw, exp_x, exp_y, has_hue
):
    rng = np.random.default_rng(42)
    df = pd.DataFrame(
        {
            "cat": rng.choice(["A", "B", "C"], size=60),
            "val": rng.uniform(5, 25, size=60),
            "hue": rng.choice(["G1", "G2"], size=60),
        }
    )

    ufig, uaxs = uplt.subplots(span=False)
    uax = uaxs[0]
    if use_external:
        with uax.external():
            fn(data=df, ax=uax, **kw)
    else:
        fn(data=df, ax=uax, **kw)
    ufig.canvas.draw()

    assert uax.get_xlabel() == exp_x
    assert uax.get_ylabel() == exp_y
    labels = _legend_labels(uax)
    if not has_hue:
        assert labels is None
    else:
        assert set(labels) == {"G1", "G2"}
        assert len(labels) == 2
        assert "y" not in labels
        assert "width" not in labels
    uplt.close(ufig)


def test_native_ultraplot_autoformat_and_autolabels_preserved():
    s = pd.Series(
        [1.0, 3.0, 2.0], index=pd.Index([10, 20, 30], name="Time"), name="Signal"
    )
    fig, ax = uplt.subplots(span=False)
    ax[0].plot(s)
    fig.canvas.draw()

    assert ax[0].get_xlabel() == "Time"
    assert ax[0].get_ylabel() == "Signal"
    _, labels = ax[0].get_legend_handles_labels()
    assert labels == ["Signal"]
    uplt.close(fig)


def test_seaborn_horizontal_lineplot_and_singleton_grid():
    rng = np.random.default_rng(11)
    df = pd.DataFrame(
        {
            "step": np.repeat(np.arange(1, 7), 4),
            "val": rng.normal(10, 2, 24),
            "grp": np.tile(["A", "B"], 12),
            "x_big": rng.normal(500.0, 100.0, 24),
        }
    )

    # Horizontal lineplot (fill_betweenx) should not leak 'x'/'xmin' into legend or labels
    fig1, axs1 = uplt.subplots(span=False)
    sns.lineplot(data=df, x="val", y="step", hue="grp", orient="y", ax=axs1)
    fig1.canvas.draw()
    assert axs1[0].get_xlabel() == "val"
    assert axs1[0].get_ylabel() == "step"
    assert set(_legend_labels(axs1[0])) == {"A", "B"}
    assert len(_legend_labels(axs1[0])) == 2
    uplt.close(fig1)

    # Singleton SubplotGrid passed directly to seaborn barplot(orient='h') & histplot
    mfig, max_ = plt.subplots()
    sns.histplot(data=df, x="x_big", ax=max_)
    mfig.canvas.draw()

    fig2, axs2 = uplt.subplots(span=False)
    sns.histplot(data=df, x="x_big", ax=axs2)
    fig2.canvas.draw()
    assert [p.get_width() for p in axs2[0].patches] == pytest.approx(
        [p.get_width() for p in max_.patches], rel=1e-6
    )
    assert axs2[0].get_xlabel() == "x_big"
    assert axs2[0].get_ylabel() == "Count"
    plt.close(mfig)
    uplt.close(fig2)


def test_scatter_dataframe_numeric_column_not_misread_as_rgb():
    """A 3-row numeric DataFrame column passed via color='col' stays scalar-mapped."""
    df = pd.DataFrame({"x": [0, 1, 2], "y": [0, 1, 2], "value": [0.25, 0.5, 0.75]})
    fig, axs = uplt.subplots()
    try:
        sc = axs[0].scatter(df, x="x", y="y", color="value")
        arr = sc.get_array()
        assert arr is not None
        assert np.allclose(arr, [0.25, 0.5, 0.75])
    finally:
        uplt.close(fig)
