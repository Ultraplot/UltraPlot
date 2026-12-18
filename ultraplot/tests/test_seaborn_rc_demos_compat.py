"""Regression tests for UltraPlot x Seaborn rcParams, themes, demos, and colors."""

from __future__ import annotations

import os
import pathlib
import subprocess
import sys

import cycler
import matplotlib as mpl
import matplotlib.colors as mcolors
import numpy as np
import pandas as pd
import pytest

sns = pytest.importorskip("seaborn")

import ultraplot as uplt


def _run_hermetic_subprocess(code, *, tmp_path, ultraplotrc=None):
    """Run Python snippet in an isolated subprocess without host user config."""
    root = pathlib.Path(__file__).resolve().parents[2]
    home = tmp_path / "home"
    xdg = tmp_path / "xdg"
    mpldir = tmp_path / "mpl"
    work = tmp_path / "work"
    for folder in (home, xdg, mpldir, work):
        folder.mkdir(parents=True, exist_ok=True)
    if ultraplotrc is not None:
        cfg_dir = xdg / "ultraplot"
        cfg_dir.mkdir(parents=True, exist_ok=True)
        (cfg_dir / "ultraplotrc").write_text(ultraplotrc, encoding="utf-8")
    prelude = (
        f"import sys\nsys.path.insert(0, {str(root)!r})\n"
        f"import pathlib\n"
        f"_WORKTREE_ROOT = pathlib.Path({str(root)!r}).resolve()\n"
    )
    env = {
        **os.environ,
        "HOME": str(home),
        "XDG_CONFIG_HOME": str(xdg),
        "MPLCONFIGDIR": str(mpldir),
        "MPLBACKEND": "Agg",
        "PYTHONPATH": str(root),
    }
    return subprocess.run(
        [sys.executable, "-c", prelude + code],
        capture_output=True,
        text=True,
        cwd=str(work),
        env=env,
    )


@pytest.fixture(autouse=True)
def _isolate_ultraplot_rc():
    """Keep every in-process test hermetic regardless of host ~/.config/ultraplot/ultraplotrc."""
    uplt.rc.reset(user=False, local=False)
    yield
    uplt.close("all")
    uplt.rc.reset(user=False, local=False)


# ---------------------------------------------------------------------------
# 1. demos.show_cmaps(*args)
# ---------------------------------------------------------------------------


def test_show_cmaps_accepts_strings_and_seaborn_colormaps():
    """show_cmaps(*args) handles string names, seaborn colormaps, and color lists."""
    mako_cmap = sns.color_palette("mako", as_cmap=True)

    fig1, axs1 = uplt.show_cmaps(mako_cmap)
    assert len(axs1) > 0
    titles1 = [ax.get_title() for ax in axs1 if ax.get_title()]
    assert "Seaborn sequential" in titles1
    uplt.close(fig1)

    fig2, axs2 = uplt.show_cmaps("mako", "Fire", "viridis", N=16)
    titles2 = [ax.get_title() for ax in axs2 if ax.get_title()]
    assert "Seaborn sequential" in titles2
    assert "UltraPlot sequential" in titles2
    assert "Matplotlib sequential" in titles2
    uplt.close(fig2)

    fig3, axs3 = uplt.show_cmaps(uplt.Colormap("IceFire"), ["#000000", "#ffffff"])
    assert len(axs3) > 0
    uplt.close(fig3)


def test_show_cmaps_rejects_discrete_colormap_name():
    """Passing a discrete cycle name to show_cmaps still raises ValueError."""
    with pytest.raises(ValueError, match="Invalid continuous colormap name"):
        uplt.show_cmaps("colorblind")


# ---------------------------------------------------------------------------
# 2. demos.show_cycles(*args)
# ---------------------------------------------------------------------------


def test_show_cycles_accepts_seaborn_palettes_listed_cmaps_and_cycles():
    """show_cycles(*args) handles ListedColormap, _ColorPalette, Cycle, str, and lists."""
    mako_listed = mcolors.ListedColormap(
        sns.color_palette("mako", 12), name="mako_listed"
    )
    pal_cb = sns.color_palette("colorblind")
    pal_pastel = sns.color_palette("pastel")
    uplt_cyc = uplt.Cycle(pal_cb)

    for obj in (
        "seaborn",
        mako_listed,
        pal_cb,
        uplt_cyc,
        uplt.Cycle("colorblind"),
        mpl.rcParams["axes.prop_cycle"],
        ["#e41a1c", "#377eb8", "#4daf4a"],
    ):
        fig, axs = uplt.show_cycles(obj)
        assert len(axs) > 0
        uplt.close(fig)

    # Duplicate unnamed palettes should both be drawn rather than overwriting each other.
    fig_dup, axs_dup = uplt.show_cycles(pal_cb, pal_pastel)
    visible_axes = [ax for ax in axs_dup if ax.get_visible()]
    assert len(visible_axes) == 2
    uplt.close(fig_dup)

    with pytest.raises(KeyError):
        uplt.show_cycles(123)


def test_mpl_rc_context_and_style_context_do_not_leak():
    """Temporary mpl.rc_context and plt.style.context mutations never leak into uplt.rc."""
    orig_font = list(uplt.rc["font.name"])
    orig_cmap = uplt.rc["cmap"]
    orig_tick_color = uplt.rc["tick.color"]

    with mpl.rc_context({"font.family": "serif", "image.cmap": "magma"}):
        assert uplt.rc["font.name"] == ["serif"]
        assert uplt.rc["cmap"] == "magma"
    assert uplt.rc["font.name"] == orig_font
    assert uplt.rc["cmap"] == orig_cmap

    with mpl.style.context("ggplot"):
        assert uplt.rc["tick.color"] == "#555555"
    assert uplt.rc["tick.color"] == orig_tick_color


def test_pre_init_rcparams_do_not_override_ultraplot_defaults(tmp_path):
    """Pre-init matplotlib.rcParams edits do not overwrite UltraPlot defaults."""
    code = """
import matplotlib as mpl
mpl.rcParams["font.size"] = 20
mpl.rcParams["savefig.dpi"] = 72
import ultraplot as uplt
fig, _ = uplt.subplots()
uplt.close(fig)
assert mpl.rcParams["font.size"] == 9.0 or uplt.rc["font.size"] != 20
assert mpl.rcParams["savefig.dpi"] != 72
"""
    res = _run_hermetic_subprocess(code, tmp_path=tmp_path)
    assert res.returncode == 0, res.stderr


def test_repo_defaults_vs_user_ultraplotrc_isolation(tmp_path):
    """When seaborn is not invoked, stock repo defaults and user ultraplotrc work cleanly."""
    code_stock = """
import matplotlib as mpl
import ultraplot as uplt

fig, _ = uplt.subplots()
uplt.close(fig)
assert mpl.rcParams["savefig.format"] == "pdf"
assert mpl.rcParams["savefig.dpi"] == 1000
assert mpl.rcParams["grid.alpha"] == 0.1
assert mpl.rcParams["axes.grid"] is True
assert uplt.rc["grid"] is True
assert uplt.rc["cycle"] == "colorblind"
"""
    res_stock = _run_hermetic_subprocess(code_stock, tmp_path=tmp_path / "stock")
    assert res_stock.returncode == 0, res_stock.stderr

    code_user = """
import matplotlib as mpl
import ultraplot as uplt

fig, _ = uplt.subplots()
uplt.close(fig)
# User ultraplotrc overrides dpi/grid/spines, while repo defaults supply format/grid.alpha
assert mpl.rcParams["savefig.format"] == "pdf"
assert mpl.rcParams["savefig.dpi"] == 300
assert mpl.rcParams["grid.alpha"] == 0.1
assert mpl.rcParams["axes.grid"] is False
assert uplt.rc["grid"] is False
assert mpl.rcParams["axes.spines.top"] is False
assert mpl.rcParams["axes.spines.right"] is False
"""
    res_user = _run_hermetic_subprocess(
        code_user,
        tmp_path=tmp_path / "user",
        ultraplotrc=(
            "savefig.dpi: 300\n"
            "grid: False\n"
            "axes.spines.top: False\n"
            "axes.spines.right: False\n"
        ),
    )
    assert res_user.returncode == 0, res_user.stderr


def test_rc_ultraplot_stays_synced_with_seaborn_setters_and_use_style():
    """rc_ultraplot stays consistent with seaborn set_theme/style/context/palette & use_style."""
    # 1. set_theme with rc overrides propagates to title.size, title.color, abc.size, grid, cycle
    sns.set_theme(
        style="white",
        context="poster",
        palette="pastel",
        rc={"axes.titlesize": 30.0, "text.color": "red"},
    )
    assert uplt.rc["title.size"] == pytest.approx(30.0)
    assert uplt.rc["abc.size"] == pytest.approx(30.0)
    assert uplt.rc["title.color"] == "red"
    assert uplt.rc["grid"] is False
    assert (
        uplt.rc["cycle"].by_key()["color"]
        == mpl.rcParams["axes.prop_cycle"].by_key()["color"]
    )

    fig, axs = uplt.subplots()
    axs[0].plot([0, 1], [0, 1])
    axs[0].format(title="Stock Title", xlabel="X", abc="a.")
    assert axs[0].title.get_fontsize() == pytest.approx(30.0)
    assert axs[0].title.get_color() == "red"
    assert axs[0]._title_dict["abc"].get_fontsize() == pytest.approx(30.0)
    uplt.close(fig)

    # 2. Numeric title.size / abc.size (like user ultraplotrc) are updated by set_context('poster')
    uplt.rc.reset(user=False, local=False)
    uplt.rc["title.size"] = 9.2
    uplt.rc["abc.size"] = 10.0
    sns.set_theme(style="darkgrid", context="poster")
    fig, axs = uplt.subplots()
    axs[0].plot([0, 1], [0, 1])
    axs[0].format(title="Poster Title", xlabel="X", abc="a.")
    assert axs[0].title.get_fontsize() == pytest.approx(24.0)
    assert axs[0]._title_dict["abc"].get_fontsize() == pytest.approx(24.0)
    assert axs[0].xaxis.label.get_fontsize() == pytest.approx(24.0)
    uplt.close(fig)

    # 3. set_context('paper') does not inflate title by stale 'med-large' (1.1x)
    uplt.rc.reset(user=False, local=False)
    sns.set_context("paper")
    fig, axs = uplt.subplots()
    axs[0].format(title="Paper Title")
    assert axs[0].title.get_fontsize() == pytest.approx(mpl.rcParams["axes.titlesize"])
    uplt.close(fig)

    # 4. sns.reset_defaults() syncs cmap, tick.minor, grid, cycle
    uplt.rc.reset(user=False, local=False)
    sns.reset_defaults()
    assert uplt.rc["cmap"] == "viridis"
    assert uplt.rc["tick.minor"] is False
    assert uplt.rc["grid"] is False
    assert (
        uplt.rc["cycle"].by_key()["color"]
        == mpl.rcParams["axes.prop_cycle"].by_key()["color"]
    )

    # 5. uplt.use_style('seaborn') updates style, grid, label.size, title.size, cycle
    uplt.rc.reset(user=False, local=False)
    uplt.rc["grid"] = False
    uplt.use_style("seaborn")
    assert uplt.rc["style"] == "seaborn"
    assert uplt.rc["grid"] is True
    assert uplt.rc["label.size"] == pytest.approx(11.0)
    assert uplt.rc["title.size"] == pytest.approx(12.0)
    assert (
        uplt.rc["cycle"].by_key()["color"]
        == mpl.rcParams["axes.prop_cycle"].by_key()["color"]
    )

    # 6. uplt.rc.context(style='seaborn') restores cleanly on exit
    uplt.rc.reset(user=False, local=False)
    uplt.rc["grid"] = False
    with uplt.rc.context(style="seaborn"):
        assert uplt.rc["style"] == "seaborn"
        assert uplt.rc["grid"] is True
        assert mpl.rcParams["axes.facecolor"] == "#EAEAF2"
    assert uplt.rc["style"] is None
    assert uplt.rc["grid"] is False
    assert uplt.rc["cycle"] == "colorblind"


def test_temporary_rc_context_preserves_independent_overrides_and_nesting():
    """Nested mpl.rc_context exits restore independent UltraPlot overrides cleanly."""
    uplt.rc.reset(user=False, local=False)
    uplt.rc["title.size"] = 9.2
    uplt.rc["abc.size"] = 10.0
    uplt.rc["suptitle.size"] = 16.0

    with mpl.rc_context({"axes.titlesize": 32.0}):
        assert uplt.rc["title.size"] == pytest.approx(32.0)
    assert uplt.rc["title.size"] == pytest.approx(9.2)
    assert uplt.rc["abc.size"] == pytest.approx(10.0)
    assert uplt.rc["suptitle.size"] == pytest.approx(16.0)

    with uplt.rc.context(grid=False):
        with mpl.rc_context({"axes.titlesize": 32.0}):
            assert uplt.rc["title.size"] == pytest.approx(32.0)
    assert uplt.rc["title.size"] == pytest.approx(9.2)
    assert uplt.rc["abc.size"] == pytest.approx(10.0)
    assert uplt.rc["suptitle.size"] == pytest.approx(16.0)
    assert "%(demos.cmaps)s" not in (uplt.show_cmaps.__doc__ or "")
