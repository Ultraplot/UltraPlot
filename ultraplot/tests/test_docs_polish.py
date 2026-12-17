"""Regression tests for pre-v2.8.0 docs gallery palettes and UI polish."""

from __future__ import annotations

import runpy
from pathlib import Path

import matplotlib.pyplot as plt
import pytest

ROOT = Path(__file__).resolve().parents[2]
DOCS_DIR = ROOT / "docs"

UPDATED_GALLERY_EXAMPLES = [
    (
        "examples/geo/01_robin_tracks.py",
        ("cartopy",),
        ("#163d66", "#b82942", "#d8b48c", "#c5dce2", "coast=True"),
    ),
    (
        "examples/geo/02_orthographic_views.py",
        ("cartopy",),
        ("#b8292f", "#f7f4ec", "#27536b", "#e3c598", "#dce6ea", "coast=True"),
    ),
    (
        "examples/geo/03_projections_features.py",
        ("cartopy",),
        ("#d8b48c", "#c5dce2", "#24354c", "coast=True"),
    ),
    (
        "examples/geo/04_choropleth.py",
        ("cartopy",),
        ("#f4d98c", "#c95b2b", "#1f4e45", "#4b6b88", "#d98a1c"),
    ),
    (
        "examples/plot_types/07_radar.py",
        ("pandas",),
        ("#b82942", "#1f6a6d", "#24354c"),
    ),
    (
        "examples/plot_types/11_topic_ribbon.py",
        ("pandas",),
        (
            "#b8334a",
            "#d97828",
            "#c9a227",
            "#2a7b6f",
            "#1a5678",
            "#4b3b73",
            "#24353c",
            "#1b2723",
        ),
    ),
]


@pytest.mark.parametrize(
    "rel_path,required_deps,expected_tokens", UPDATED_GALLERY_EXAMPLES
)
def test_updated_gallery_examples_render_cleanly(
    rel_path, required_deps, expected_tokens
):
    for dep in required_deps:
        pytest.importorskip(dep)
    script_path = DOCS_DIR / rel_path
    source = script_path.read_text(encoding="utf-8")
    for token in expected_tokens:
        assert token in source, f"Expected {token!r} in {rel_path}"

    plt.close("all")
    try:
        runpy.run_path(str(script_path), run_name="__main__")
        fignums = plt.get_fignums()
        assert fignums, f"Example {rel_path} did not create a figure"
        fig = plt.figure(fignums[-1])
        fig.canvas.draw()
        assert fig.axes, f"Example {rel_path} created a figure with no axes"
    finally:
        plt.close("all")


def test_gallery_preview_plate_and_capabilities_preserved():
    tokens_css = (DOCS_DIR / "src" / "styles" / "tokens.css").read_text(
        encoding="utf-8"
    )
    assert "--plot-preview-bg: #e9efec;" in tokens_css

    index_astro = (DOCS_DIR / "src" / "pages" / "index.astro").read_text(
        encoding="utf-8"
    )
    assert "width: 136px;" in index_astro
    assert "height: 108px;" in index_astro


def test_rtd_switcher_and_hero_carousel_markup_contracts():
    base_layout = (DOCS_DIR / "src" / "layouts" / "BaseLayout.astro").read_text(
        encoding="utf-8"
    )
    assert '<meta name="readthedocs-addons-api-version" content="1" />' in base_layout
    assert "readthedocs-addons-data-ready" in base_layout

    global_css = (DOCS_DIR / "src" / "styles" / "global.css").read_text(
        encoding="utf-8"
    )
    assert "html.uplt-rtd-switcher-ready readthedocs-flyout" in global_css

    header_astro = (DOCS_DIR / "src" / "components" / "Header.astro").read_text(
        encoding="utf-8"
    )
    index_astro = (DOCS_DIR / "src" / "pages" / "index.astro").read_text(
        encoding="utf-8"
    )
    assert "<RtdVersionSwitcher" in header_astro
    assert "<RtdVersionSwitcher" in index_astro

    hero_stage = (DOCS_DIR / "src" / "components" / "HeroIconStage.astro").read_text(
        encoding="utf-8"
    )
    assert 'addEventListener("dblclick"' in hero_stage
    assert "uplt-stage-hint" in hero_stage
