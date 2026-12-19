#!/usr/bin/env python3
"""Generate the four UltraPlot-rendered sidebar section icons.

Each icon depicts a signature UltraPlot capability in its section accent color
and writes deterministic, transparent SVGs into ``docs/public/images/sidebar/``:

- ``start.svg``    -- Raincloud distribution (Getting started, teal)
- ``guide.svg``    -- Shared x-axis stacked subplots (User guide, amber)
- ``advanced.svg`` -- Curved quiver potential flow around a cylinder (Advanced guides, coral)
- ``ref.svg``      -- Lollipop spectrum over discrete palette swatches (Reference, sky)
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

import ultraplot as uplt

DOCS_DIR = Path(__file__).resolve().parent.parent
OUT_DIR = DOCS_DIR / "public" / "images" / "sidebar"

TEAL = "#5ec2b0"
AMBER = "#ebb35a"
CORAL = "#f09178"
SKY = "#8ab4f8"
INK = "#edf2f0"
MIST = "#8ea39b"
FRAME = "#607a71"
BG = "#0e1513"


def _configure_rc() -> None:
    uplt.rc.update(
        {
            "figure.facecolor": "none",
            "axes.facecolor": "none",
            "grid": False,
            "savefig.transparent": True,
            "svg.fonttype": "path",
            "svg.hashsalt": "ultraplot-sidebar-icons",
        }
    )


def _save_svg(fig: uplt.Figure, name: str) -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / f"{name}.svg"
    fig.savefig(
        path,
        format="svg",
        transparent=True,
        bbox_inches="tight",
        pad_inches=0.03,
        metadata={"Date": None},
    )
    uplt.close(fig)
    return path


def build_start_icon() -> Path:
    """Getting started: horizontal raincloud micro-plot."""
    xs = np.linspace(-2.5, 2.7, 100)
    kde = 0.85 * np.exp(-0.5 * ((xs + 0.3) / 0.72) ** 2) + 0.32 * np.exp(
        -0.5 * ((xs - 1.05) / 0.58) ** 2
    )

    fig, ax = uplt.subplots(refwidth=2.2, refaspect=2.0)
    ax.fill_between(xs, 0.24, 0.24 + kde, color=TEAL, alpha=0.38, lw=0)
    ax.plot(xs, 0.24 + kde, color=TEAL, lw=3.2, solid_capstyle="round")
    ax.plot([-2.45, 2.65], [0.24, 0.24], color=MIST, lw=1.4, alpha=0.7)

    wy = -0.02
    ax.plot([-1.65, -0.80], [wy, wy], color=INK, lw=2.4, solid_capstyle="butt")
    ax.plot([0.85, 1.90], [wy, wy], color=INK, lw=2.4, solid_capstyle="butt")
    ax.plot([-1.65, -1.65], [wy - 0.11, wy + 0.11], color=INK, lw=2.4)
    ax.plot([1.90, 1.90], [wy - 0.11, wy + 0.11], color=INK, lw=2.4)
    ax.fill_between(
        [-0.80, 0.85], wy - 0.14, wy + 0.14, color=TEAL, edgecolor=INK, lw=2.2, zorder=4
    )
    ax.plot([-0.05, -0.05], [wy - 0.14, wy + 0.14], color=INK, lw=2.6, zorder=5)

    pts_x = np.array([-1.75, -1.25, -0.82, -0.45, -0.15, 0.15, 0.48, 0.88, 1.32, 1.82])
    pts_y = np.array(
        [-0.42, -0.58, -0.38, -0.56, -0.40, -0.60, -0.38, -0.54, -0.42, -0.56]
    )
    ax.scatter(pts_x, pts_y, s=68, color=TEAL, alpha=0.92, lw=0, zorder=3)

    ax.format(
        xlim=(-2.6, 2.8),
        ylim=(-0.72, 1.22),
        xticks=[],
        yticks=[],
        xspineloc="neither",
        yspineloc="neither",
    )
    return _save_svg(fig, "start")


def build_guide_icon() -> Path:
    """User guide: stacked subplots sharing one bottom x-axis."""
    x = np.linspace(0, 1, 80)
    y1 = 0.22 + 0.68 * np.sin(np.pi * x) ** 1.6
    y2 = 0.76 - 0.52 * np.exp(-2.8 * x) * np.cos(4.6 * x)

    fig, axs = uplt.subplots(
        nrows=2,
        ncols=1,
        refwidth=2.2,
        refaspect=3.8,
        hspace=0.52,
        sharex=True,
        sharey=False,
    )
    axs[0].fill_between(x, 0, y1, color=AMBER, alpha=0.26, lw=0)
    axs[0].plot(x, y1, color=AMBER, lw=4.0, solid_capstyle="round")
    axs[1].plot(x, y2, color=AMBER, lw=4.0, solid_capstyle="round")
    axs[1].scatter(
        [x[-1]], [y2[-1]], s=75, color=INK, edgecolor=AMBER, lw=2.2, zorder=5
    )

    for ax in axs:
        ax.format(
            xlim=(0, 1.04),
            ylim=(0, 1.12),
            ylocator=[],
            edgecolor=FRAME,
            linewidth=2.0,
        )
    axs[0].format(xlocator=[], xspineloc="both", yspineloc="both")
    axs[1].format(
        xlocator=[0.2, 0.5, 0.8],
        xformatter="none",
        xticklen=6.5,
        xtickwidth=2.6,
        xtickcolor=AMBER,
        xspineloc="both",
        yspineloc="both",
    )
    axs[1].spines["bottom"].set_edgecolor(AMBER)
    axs[1].spines["bottom"].set_linewidth(3.2)
    return _save_svg(fig, "guide")


def build_advanced_icon() -> Path:
    """Advanced guides: curved quiver flow deflecting around a cylinder."""
    x = np.linspace(-2.3, 2.3, 48)
    y = np.linspace(-1.2, 1.2, 28)
    X, Y = np.meshgrid(x, y)
    a = 0.44
    R2 = np.maximum(X**2 + Y**2, a**2)
    U = 1.0 - a**2 * (X**2 - Y**2) / (R2**2)
    V = -2.0 * a**2 * X * Y / (R2**2)
    inside = (X**2 + Y**2) < (a * 0.96) ** 2
    U = np.where(inside, 0.0, U)
    V = np.where(inside, 0.0, V)
    speed = np.hypot(U, V)
    cmap = uplt.Colormap(["#a34d3e", CORAL, "#ffd6bd"], name="uplt_sidebar_coral")

    seeds = np.array(
        [
            [-1.95, 0.72],
            [0.02, 0.80],
            [-1.95, 0.24],
            [0.62, 0.46],
            [-1.95, -0.24],
            [0.62, -0.46],
            [-1.95, -0.72],
            [0.02, -0.80],
        ]
    )
    fig, ax = uplt.subplots(refwidth=2.4, refaspect=2.0)
    ax.curved_quiver(
        X,
        Y,
        U,
        V,
        color=speed,
        cmap=cmap,
        start_points=seeds,
        grains=22,
        scale=12.5,
        linewidth=3.2,
        arrowsize=1.25,
        arrow_at_end=True,
    )
    th = np.linspace(0, 2 * np.pi, 80)
    ax.fill(a * np.cos(th), a * np.sin(th), color=BG, edgecolor=INK, lw=2.4, zorder=6)
    ax.format(
        xlim=(-2.1, 2.1),
        ylim=(-1.05, 1.05),
        xticks=[],
        yticks=[],
        xspineloc="neither",
        yspineloc="neither",
    )
    return _save_svg(fig, "advanced")


def build_ref_icon() -> Path:
    """Reference: lollipop spectrum over discrete perceptual palette swatches."""
    xs = np.array([0, 1, 2, 3, 4])
    ys = np.array([0.48, 0.92, 0.66, 0.84, 0.38])
    alphas = [0.35, 0.52, 0.68, 0.84, 1.0]

    fig, ax = uplt.subplots(refwidth=2.2, refaspect=2.0)
    for x0, a in zip(xs, alphas):
        ax.fill_between([x0 - 0.38, x0 + 0.38], -0.30, -0.08, color=SKY, alpha=a, lw=0)
    for xi, yi in zip(xs, ys):
        ax.plot(
            [xi, xi], [0.02, yi], color=INK, lw=2.8, alpha=0.85, solid_capstyle="round"
        )
    ax.scatter(xs, ys, s=110, color=SKY, edgecolor=INK, lw=1.4, zorder=5)
    ax.format(
        xlim=(-0.6, 4.6),
        ylim=(-0.36, 1.12),
        xticks=[],
        yticks=[],
        xspineloc="neither",
        yspineloc="neither",
    )
    return _save_svg(fig, "ref")


def build_sidebar_icons() -> list[Path]:
    _configure_rc()
    return [
        build_start_icon(),
        build_guide_icon(),
        build_advanced_icon(),
        build_ref_icon(),
    ]


if __name__ == "__main__":
    paths = build_sidebar_icons()
    for p in paths:
        print(f"Wrote {p.relative_to(DOCS_DIR.parent)}")
