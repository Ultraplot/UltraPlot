"""Tests for UltraPlot's Astro documentation generator and search utilities."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS_SCRIPTS = ROOT / "docs" / "scripts"


def _import_rst_to_md():
    if str(DOCS_SCRIPTS) not in sys.path:
        sys.path.insert(0, str(DOCS_SCRIPTS))
    import rst_to_md

    return rst_to_md


def test_rst_role_resolution_avoids_double_wrapping_and_resolves_api_links():
    rst_to_md = _import_rst_to_md()
    ctx = rst_to_md.LinkContext(
        symbol_index={
            "ultraplot.axes.Axes.format": {
                "url": "/api/ultraplot.axes.Axes#format",
                "label": "Axes.format",
                "kind": "member",
            },
            "ultraplot.axes.PlotAxes": {
                "url": "/api/ultraplot.axes.PlotAxes",
                "label": "PlotAxes",
                "kind": "class",
            },
        },
        ref_anchors={"ug_basics": "/guides/basics"},
        rc_defaults={"title.loc": "center"},
    )

    md, _ = rst_to_md.rst_to_markdown(
        "Use :meth:`~ultraplot.axes.Axes.format`, :class:`~ultraplot.axes.PlotAxes`, "
        ":rc:`title.loc`, and :ref:`the basics <ug_basics>`.",
        ctx,
        mdx_safe=True,
    )

    assert "[`format`](/api/ultraplot.axes.Axes#format)" in md
    assert "[`PlotAxes`](/api/ultraplot.axes.PlotAxes)" in md
    assert "[[`PlotAxes`]" not in md
    assert "[`rc['title.loc']`](/configuration#rc-title-loc) = `'center'`" in md
    assert "[the basics](/guides/basics)" in md


def test_search_modal_boosts_api_pages_for_symbol_queries():
    modal_source = (
        ROOT / "docs" / "src" / "components" / "SearchModal.astro"
    ).read_text(encoding="utf-8")
    assert "pagefind.js" in modal_source
    assert "isApiQuery" in modal_source
    assert '"/api/"' in modal_source
