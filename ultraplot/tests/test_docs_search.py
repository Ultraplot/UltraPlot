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


def test_proj_docstring_preserves_references_and_table_links():
    rst_to_md = _import_rst_to_md()
    import build_api
    import ultraplot as uplt

    doc = build_api._expand_docstring(uplt.Proj.__doc__)
    parsed = build_api._parse_docstring_structured(doc, rst_to_md.LinkContext())

    name_param = next(p for p in parsed["parameters"] if p["name"] == "name")
    assert (
        "[Albers Equal Area](https://proj.org/operations/projections/aea.html)"
        in name_param["description"]
    )
    assert (
        "[Winkel tripel](https://proj.org/operations/projections/wintri.html)"
        in name_param["description"]
    )
    assert (
        "[wikipedia page](https://en.wikipedia.org/wiki/Map_projection)"
        in parsed["references"]
    )
    assert "[PROJ](https://proj.org)" in parsed["references"]
    assert ".. _aea:" not in parsed["references"]

    api_sections_source = (
        ROOT / "docs" / "src" / "components" / "ApiDocSections.astro"
    ).read_text(encoding="utf-8")
    symbol_page_source = (
        ROOT / "docs" / "src" / "pages" / "api" / "[symbol].astro"
    ).read_text(encoding="utf-8")
    assert "References" in api_sections_source
    assert "references={sym.references}" in symbol_page_source


def test_cartesian_guide_uses_current_matplotlib_links():
    cartesian_source = (ROOT / "docs" / "notebooks" / "cartesian.py").read_text(
        encoding="utf-8"
    )
    assert "gallery/ticks_and_spines/" not in cartesian_source
    assert (
        "https://matplotlib.org/stable/gallery/ticks/tick-locators.html"
        in cartesian_source
    )
    assert (
        "https://matplotlib.org/stable/gallery/ticks/tick-formatters.html"
        in cartesian_source
    )
    assert (
        "https://matplotlib.org/stable/gallery/spines/spines.html" in cartesian_source
    )


def test_proj_docstring_preserves_deprecated_directive_and_table_anchor():
    rst_to_md = _import_rst_to_md()
    import build_api
    import ultraplot as uplt

    doc = build_api._expand_docstring(uplt.Proj.__doc__)
    parsed = build_api._parse_docstring_structured(doc, rst_to_md.LinkContext())

    name_param = next(p for p in parsed["parameters"] if p["name"] == "name")
    backend_param = next(p for p in parsed["parameters"] if p["name"] == "backend")
    assert '<span id="proj_table"></span>' in name_param["description"]
    assert "Deprecated since version 3.0.0" in backend_param["description"]


def test_check_links_detects_broken_links_anchors_assets_orphans_and_leaks(tmp_path):
    _import_rst_to_md()
    import check_links

    (tmp_path / "index.html").write_text(
        """
        <html><body>
          <h1 id="home">Home</h1>
          <a href="/good#section">Good</a>
          <a href="/good#missing-anchor">Bad anchor</a>
          <a href="/does-not-exist">Bad link</a>
          <img src="/assets/missing.png" alt="Missing" />
        </body></html>
        """,
        encoding="utf-8",
    )
    good_dir = tmp_path / "good"
    good_dir.mkdir()
    (good_dir / "index.html").write_text(
        """
        <html><body>
          <h2 id="section">Section</h2>
          <p>Leaked :ref:`something` role.</p>
          <code>:ref:`ignored-inside-code`</code>
        </body></html>
        """,
        encoding="utf-8",
    )
    orphan_dir = tmp_path / "orphan"
    orphan_dir.mkdir()
    (orphan_dir / "index.html").write_text(
        "<html><body><h1>Orphan</h1></body></html>",
        encoding="utf-8",
    )
    (tmp_path / "404.html").write_text(
        "<html><body><h1>Not Found</h1></body></html>",
        encoding="utf-8",
    )

    report = check_links.check_site(tmp_path)
    assert report.total_pages == 4
    assert len(report.broken_links) == 1
    assert report.broken_links[0][1] == "/does-not-exist"
    assert len(report.broken_anchors) == 1
    assert report.broken_anchors[0][3] == "missing-anchor"
    assert len(report.broken_assets) == 1
    assert report.broken_assets[0][2] == "/assets/missing.png"
    assert report.orphan_pages == ["/orphan"]
    assert len(report.rst_leaks) == 1
    assert report.has_internal_errors


def test_check_links_passes_on_clean_site(tmp_path):
    _import_rst_to_md()
    import check_links

    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "logo.svg").write_text("<svg/>", encoding="utf-8")
    (tmp_path / "index.html").write_text(
        """
        <html><body>
          <a href="/guide#intro">Guide</a>
          <img src="/assets/logo.svg" alt="Logo" />
        </body></html>
        """,
        encoding="utf-8",
    )
    (tmp_path / "guide").mkdir()
    (tmp_path / "guide" / "index.html").write_text(
        """
        <html><body>
          <h2 id="intro">Intro</h2>
          <a href="/">Home</a>
        </body></html>
        """,
        encoding="utf-8",
    )
    (tmp_path / "404.html").write_text(
        "<html><body>404</body></html>", encoding="utf-8"
    )

    report = check_links.check_site(tmp_path)
    assert not report.has_internal_errors
    assert report.orphan_pages == []
