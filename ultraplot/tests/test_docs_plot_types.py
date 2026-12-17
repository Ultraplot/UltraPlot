"""Regression tests for the documentation thumbnails."""

from pathlib import Path
from xml.etree import ElementTree

import matplotlib.image as mpimg
import matplotlib.pyplot as plt
import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def icon_tools(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(ROOT / "docs" / "scripts"))
    monkeypatch.syspath_prepend(str(ROOT / "tools" / "cheatsheet" / "parts"))
    import build_extras
    import icons

    monkeypatch.setattr(build_extras, "CACHE_DIR", tmp_path / "cache")
    return build_extras, icons


def test_dark_thumbnail_preserves_the_vector_master(tmp_path, icon_tools):
    extras, icons = icon_tools
    master = tmp_path / "step.svg"
    preview = tmp_path / "preview.svg"
    fig = icons.draw_icon("step")
    fig.save(str(master), transparent=False)
    plt.close(fig)
    original = master.read_bytes()
    extras._write_transparent_dark_svg(master, preview)

    assert master.read_bytes() == original
    root = ElementTree.parse(preview)
    canvas = root.find(".//*[@id='patch_1']/{*}path")
    assert "fill: none" in canvas.get("style", "")
    assert root.find(".//{*}image") is None
    assert b"#3b638c" in original and "#fdbf68" in preview.read_text()


def test_png_fallback_is_transparent_and_closes_the_figure(tmp_path, icon_tools):
    extras, _ = icon_tools
    preview = tmp_path / "plot.png"
    assert extras._render_highdpi_transparent_icon(
        "plot", None, preview, flood_only=False
    )
    pixels = mpimg.imread(preview)
    assert pixels.shape == (640, 640, 4)
    assert pixels[0, 0, 3] == 0 and pixels[:, :, 3].max() == 1
    assert not plt.get_fignums()
