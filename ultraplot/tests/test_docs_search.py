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


def test_versioned_docs_links_stay_under_the_selected_version(tmp_path):
    _import_rst_to_md()
    import check_links

    (tmp_path / "guide").mkdir()
    (tmp_path / "logo.svg").write_text("<svg/>", encoding="utf-8")
    (tmp_path / "index.html").write_text(
        '<a href="/en/latest/guide/?q=wcs#format">Guide</a>', encoding="utf-8"
    )
    guide = tmp_path / "guide" / "index.html"
    guide.write_text(
        '<h1 id="format">Format</h1><a href="#format">Anchor</a>'
        '<a href="../">Home</a><a href="/en/latest">Home</a>'
        '<img src="../logo.svg"><a href="//example.org/info">Elsewhere</a>',
        encoding="utf-8",
    )
    report = check_links.check_site(tmp_path, base_path="/en/latest/")
    assert not report.has_internal_errors

    # These targets exist inside the build but resolve outside the published site.
    guide.write_text(
        '<a href="/guide/#format">Missing prefix</a>'
        '<a href="/en/latest2/guide/">Wrong version</a>'
        '<img src="/logo.svg"><a href="../../guide/">Outside</a>',
        encoding="utf-8",
    )
    report = check_links.check_site(tmp_path, base_path="/en/latest")
    assert [item[1] for item in report.broken_links] == [
        "/guide/#format",
        "/en/latest2/guide/",
        "../../guide/",
    ]
    assert [item[2] for item in report.broken_assets] == ["/logo.svg"]


def test_external_roles_resolve_to_the_right_reference_page():
    ctx = _import_rst_to_md().LinkContext()
    base = "https://matplotlib.org/stable/api/"
    for name, suffix in {
        "ticker.ScalarFormatter": "ticker_api.html#matplotlib.ticker.ScalarFormatter",
        "transforms.Bbox": "transformations.html#matplotlib.transforms.Bbox",
        "projections.PolarAxes": "projections/polar.html#matplotlib.projections.polar.PolarAxes",
        "axes.Axes.plot": "_as_gen/matplotlib.axes.Axes.plot.html",
        "axis.Axis.get_tick_space": "_as_gen/matplotlib.axis.Axis.get_tick_space.html",
        "colors.Colormap.set_under": "_as_gen/matplotlib.colors.Colormap.html#matplotlib.colors.Colormap.set_under",
    }.items():
        url, label = ctx.resolve_py_symbol("~matplotlib." + name)
        assert url == base + suffix
        assert label == name.split(".")[-1]
    assert ctx.resolve_py_symbol("numpy.pi")[0].endswith("constants.html#numpy.pi")
    for package in ("xarray", "pandas"):
        assert ctx.resolve_py_symbol(package)[0].endswith("/stable/")


def test_note_after_see_also_does_not_make_sentence_links():
    ctx = _import_rst_to_md().LinkContext()
    import build_api

    doc = """Summary.

See Also
--------
matplotlib.ticker.Formatter

Note
----
`matplotlib.ticker.ScalarFormatter` determines the number of digits.
"""
    parsed = build_api._parse_docstring_structured(doc, ctx)
    assert len(parsed["see_also"]) == 1
    assert "determines the number of digits" in parsed["notes"]
    assert "ticker_api.html#matplotlib.ticker.ScalarFormatter" in parsed["notes"]


def test_external_checks_share_one_request_for_source_line_links(tmp_path, monkeypatch):
    _import_rst_to_md()
    import check_links

    url = "https://example.org/source.py"
    (tmp_path / "index.html").write_text(
        f'<a href="{url}#L10">A</a><a href="{url}#L20">B</a>', encoding="utf-8"
    )
    calls = []

    def fail(url, timeout):
        calls.append(url)
        return False, "HTTP 404"

    monkeypatch.setattr(check_links, "_check_single_external_url", fail)
    report = check_links.check_site(tmp_path, check_external=True)
    assert calls == [url]
    assert report.broken_external == [(url, "HTTP 404", ["/"])]


def test_resolve_jobs_handles_auto_and_explicit_values(monkeypatch):
    _import_rst_to_md()
    import env_setup

    monkeypatch.delenv("READTHEDOCS", raising=False)
    assert env_setup.resolve_jobs(1) == 1
    assert env_setup.resolve_jobs(4) == 4
    auto_jobs = env_setup.resolve_jobs(0)
    assert 1 <= auto_jobs <= 8
    assert env_setup.resolve_jobs(None) == auto_jobs

    monkeypatch.setenv("READTHEDOCS", "True")
    assert 1 <= env_setup.resolve_jobs(0) <= 2
    assert env_setup.resolve_jobs(4) == 4


def test_build_guides_parallel_and_strict_mode(monkeypatch, tmp_path):
    import pytest

    rst_to_md = _import_rst_to_md()
    import build_guides

    nb_dir = tmp_path / "notebooks"
    content_dir = tmp_path / "content_guides"
    gen_data_dir = tmp_path / "gen_data"
    gen_public_dir = tmp_path / "gen_public"
    cache_dir = tmp_path / "cache"
    for d in (nb_dir, content_dir, gen_data_dir, gen_public_dir, cache_dir):
        d.mkdir(parents=True)

    (nb_dir / "alpha.py").write_text(
        "# %% [raw]\n"
        "# Alpha Guide\n"
        "# ===========\n"
        "#\n"
        "# Intro text.\n"
        "# %%\n"
        "import ultraplot as uplt\n"
        "fig, ax = uplt.subplots()\n"
        "ax.plot([0, 1], [0, 1])\n",
        encoding="utf-8",
    )
    (nb_dir / "beta.py").write_text(
        "# %% [raw]\n"
        "# Beta Guide\n"
        "# ==========\n"
        "#\n"
        "# Second guide.\n"
        "# %%\n"
        "import ultraplot as uplt\n"
        "fig, ax = uplt.subplots()\n"
        "ax.plot([0, 1], [1, 0])\n",
        encoding="utf-8",
    )

    manifest = [
        {
            "slug": "alpha",
            "section": "Guides",
            "order": 10,
            "title": "Alpha",
            "description": "First test guide.",
        },
        {
            "slug": "beta",
            "section": "Guides",
            "order": 20,
            "title": "Beta",
            "description": "Second test guide.",
        },
    ]

    monkeypatch.setattr(build_guides, "GUIDE_MANIFEST", manifest)
    monkeypatch.setattr(build_guides, "NOTEBOOKS_DIR", nb_dir)
    monkeypatch.setattr(build_guides, "CONTENT_GUIDES_DIR", content_dir)
    monkeypatch.setattr(build_guides, "GENERATED_DATA_DIR", gen_data_dir)
    monkeypatch.setattr(build_guides, "GENERATED_PUBLIC_DIR", gen_public_dir)
    monkeypatch.setattr(build_guides, "CACHE_DIR", cache_dir)
    monkeypatch.setattr(build_guides, "ensure_dirs", lambda: None)

    out = build_guides.build_guides(
        rst_to_md.LinkContext(),
        force_execute=True,
        execute=True,
        allow_ipynb_fallback=False,
        jobs=2,
        strict=True,
    )
    assert [entry["slug"] for entry in out] == ["alpha", "beta"]
    assert all(entry["figure_count"] == 1 for entry in out)
    assert (content_dir / "alpha.mdx").is_file()
    assert (content_dir / "beta.mdx").is_file()
    alpha_mdx = (content_dir / "alpha.mdx").read_text(encoding="utf-8")
    assert '<details class="uplt-code-details">' in alpha_mdx
    assert "<summary>Show code (" in alpha_mdx
    assert "```python\n" in alpha_mdx

    # Strict mode raises when a guide cell fails
    (nb_dir / "beta.py").write_text(
        "# %% [raw]\n"
        "# Beta Guide\n"
        "# ==========\n"
        "# %%\n"
        "raise ValueError('intentional doc failure')\n",
        encoding="utf-8",
    )
    with pytest.raises(RuntimeError, match="intentional doc failure"):
        build_guides.build_guides(
            rst_to_md.LinkContext(),
            force_execute=True,
            execute=True,
            allow_ipynb_fallback=False,
            jobs=2,
            strict=True,
        )


def test_build_gallery_parallel_and_strict_mode(monkeypatch, tmp_path):
    import pytest

    rst_to_md = _import_rst_to_md()
    import build_gallery

    examples_dir = tmp_path / "examples"
    cat_dir = examples_dir / "layouts"
    gen_data_dir = tmp_path / "gen_data"
    gen_public_dir = tmp_path / "gen_public"
    cache_dir = tmp_path / "cache"
    for d in (cat_dir, gen_data_dir, gen_public_dir, cache_dir):
        d.mkdir(parents=True)

    (cat_dir / "01_first.py").write_text(
        '"""\nFirst Example\n=============\n\nSummary one.\n"""\n'
        "import ultraplot as uplt\n"
        "fig, ax = uplt.subplots()\n"
        "ax.plot([0, 1], [0, 1])\n",
        encoding="utf-8",
    )
    (cat_dir / "02_second.py").write_text(
        '"""\nSecond Example\n==============\n\nSummary two.\n"""\n'
        "import ultraplot as uplt\n"
        "fig, ax = uplt.subplots()\n"
        "ax.plot([0, 1], [1, 0])\n",
        encoding="utf-8",
    )

    categories = [
        {"id": "layouts", "title": "Layouts", "description": "Test category."}
    ]
    monkeypatch.setattr(build_gallery, "GALLERY_CATEGORIES", categories)
    monkeypatch.setattr(build_gallery, "EXAMPLES_DIR", examples_dir)
    monkeypatch.setattr(build_gallery, "GENERATED_DATA_DIR", gen_data_dir)
    monkeypatch.setattr(build_gallery, "GENERATED_PUBLIC_DIR", gen_public_dir)
    monkeypatch.setattr(build_gallery, "CACHE_DIR", cache_dir)
    monkeypatch.setattr(build_gallery, "ensure_dirs", lambda: None)

    payload = build_gallery.build_gallery(
        rst_to_md.LinkContext(),
        force_execute=True,
        execute=True,
        allow_legacy_fallback=False,
        jobs=2,
        strict=True,
    )
    assert [item["slug"] for item in payload["items"]] == ["01_first", "02_second"]
    assert all(len(item["figures"]) == 1 for item in payload["items"])

    # Strict mode raises when an example fails
    (cat_dir / "02_second.py").write_text(
        '"""\nBroken Example\n==============\n"""\n'
        "raise RuntimeError('gallery boom')\n",
        encoding="utf-8",
    )
    with pytest.raises(RuntimeError, match="gallery boom"):
        build_gallery.build_gallery(
            rst_to_md.LinkContext(),
            force_execute=True,
            execute=True,
            allow_legacy_fallback=False,
            jobs=2,
            strict=True,
        )


def test_guide_reuses_only_available_notebook_outputs(tmp_path, monkeypatch):
    import json

    monkeypatch.syspath_prepend(str(DOCS_SCRIPTS))
    import build_guides as guides

    cache = tmp_path / "cache"
    monkeypatch.setattr(guides, "DOCS_DIR", tmp_path)
    monkeypatch.setattr(guides, "CACHE_DIR", cache)
    source = tmp_path / "example.py"
    code = "raise ImportError('optional dependency')"
    source.write_text(f"# %%\n{code}\n", encoding="utf-8")
    dest = tmp_path / "plots"
    task = ("example", source, dest, cache, False)
    run = guides._process_guide_execution
    assert run((*task, False, True))[2] == "skipped"
    assert run((*task, True, True))[2] == "partial"

    output = {"output_type": "display_data", "data": {"image/svg+xml": "<svg/>"}}
    cell = {"cell_type": "code", "source": code, "outputs": [output]}
    notebook = cache / "ipynb" / "example.ipynb"
    notebook.parent.mkdir(parents=True)
    notebook.write_text(json.dumps({"cells": [cell]}), encoding="utf-8")
    _, cells, mode, errors = run((*task, True, True))
    assert mode == "hybrid" and not errors
    image = dest / Path(cells[0].outputs[0]["src"]).name
    assert image.read_text(encoding="utf-8") == "<svg/>"
    image.unlink()
    assert run((*task, False, False))[2] == "cached"
    assert image.read_text(encoding="utf-8") == "<svg/>"

    # One restored cell cannot resolve an unrelated failure.
    source.write_text(f"# %%\n{code}\n# %%\nraise ValueError('second cell')\n")
    _, _, mode, errors = run((*task, True, True))
    assert mode == "partial" and len(errors) == 1
    assert "second cell" in errors[0]
    assert run((*task, False, False))[2] == "skipped"

    # Moving the failed cell to the first position must not attach the old plot.
    source.write_text("# %%\nraise ValueError('second cell')\n")
    _, cells, mode, errors = run((*task, True, True))
    assert mode == "partial" and errors and not cells[0].outputs

    # A plot produced before a notebook error is not a successful rerun.
    cell["outputs"].append({"output_type": "error"})
    notebook.write_text(json.dumps({"cells": [cell]}), encoding="utf-8")
    source.write_text(f"# %%\n{code}\n")
    _, cells, mode, errors = run(("example", source, dest, cache, True, True, True))
    assert mode == "partial" and errors and not cells[0].outputs


def test_gallery_fallback_distinguishes_skipped_failed_and_harvested(
    tmp_path, monkeypatch
):
    monkeypatch.syspath_prepend(str(DOCS_SCRIPTS))
    import build_gallery as gallery

    cache = tmp_path / "cache"
    monkeypatch.setattr(gallery, "DOCS_DIR", tmp_path)
    monkeypatch.setattr(gallery, "CACHE_DIR", cache)
    source = tmp_path / "example.py"
    source.write_text("raise ImportError('missing module')\n")
    dest = tmp_path / "plots"
    task = ("geo", source, dest, cache, False)
    run = gallery._process_gallery_execution
    assert run((*task, False, True))[3:] == ("skipped", None)
    assert run((*task, True, True))[3:] == ("failed", "ImportError: missing module")

    legacy = tmp_path / "gallery" / "geo" / "images"
    legacy.mkdir(parents=True)
    (legacy / "sphx_glr_example_001.png").write_bytes(b"example")
    _, _, figures, mode, err = run((*task, True, True))
    assert mode == "harvested" and err is None
    image = dest / Path(figures[0]["src"]).name
    image.unlink()
    assert run((*task, False, False))[3:] == ("cached", None)
    assert image.read_bytes() == b"example"


def test_comparison_plot_fallback_respects_errors_and_forced_reruns(
    tmp_path, monkeypatch
):
    monkeypatch.syspath_prepend(str(DOCS_SCRIPTS))
    import build_extras as extras

    monkeypatch.setattr(extras, "DOCS_DIR", tmp_path)
    monkeypatch.setattr(extras, "CACHE_DIR", tmp_path / "cache")
    dest = tmp_path / "plots"
    render = extras._render_why_plot_result
    code = "raise ValueError('bad plot')"
    assert render(code, 1, dest) == ("", "ValueError: bad plot")
    assert render("pass", 2, dest) == ("", "Snippet produced no matplotlib figures")

    legacy = tmp_path / "_build" / "html" / "_images"
    legacy.mkdir(parents=True)
    (legacy / "why-1.svg").write_text("<svg/>")
    url, error = render(code, 1, dest)
    assert url.endswith("why_01.svg") and error is None
    assert (dest / Path(url).name).read_text() == "<svg/>"
    assert render(code, 1, dest, force_execute=True, allow_fallback=False) == (
        "",
        "ValueError: bad plot",
    )


def test_source_github_url_ignores_checkout_local_virtualenv(monkeypatch):
    monkeypatch.syspath_prepend(str(DOCS_SCRIPTS))
    import build_api
    import ultraplot as uplt

    url, rel = build_api._source_github_url(uplt.Figure)
    assert url is not None
    assert rel is not None
    assert rel.startswith("ultraplot/figure.py:")
    assert url.startswith(f"{build_api.GITHUB_BLOB_BASE}/ultraplot/figure.py#L")

    venv_source = (
        build_api.REPO_ROOT
        / ".venv-docs"
        / "lib"
        / "python3.12"
        / "site-packages"
        / "matplotlib"
        / "artist.py"
    )
    monkeypatch.setattr(
        build_api.inspect, "getsourcefile", lambda _obj: str(venv_source)
    )
    monkeypatch.setattr(
        build_api.inspect, "getsourcelines", lambda _obj: (["class Artist:\n"], 1)
    )
    assert build_api._source_github_url(object()) == (None, None)

    monkeypatch.setattr(build_api.inspect, "getsourcefile", lambda _obj: None)
    assert build_api._source_github_url(object()) == (None, None)


def test_ensure_writable_config_env_parallel_and_fallback_subfolders(
    monkeypatch, tmp_path
):
    import os
    from concurrent.futures import ThreadPoolExecutor

    _import_rst_to_md()
    import env_setup

    # Concurrent calls on a writable XDG directory must not collide on probe files
    # and falsely fall back to /tmp/ultraplot-docs-env.
    writable_xdg = tmp_path / "writable_xdg"
    writable_mpl = tmp_path / "writable_mpl"
    monkeypatch.setenv("XDG_CONFIG_HOME", str(writable_xdg))
    monkeypatch.setenv("MPLCONFIGDIR", str(writable_mpl))

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [
            pool.submit(env_setup.ensure_writable_config_env) for _ in range(32)
        ]
        for fut in futures:
            fut.result()

    assert os.environ["XDG_CONFIG_HOME"] == str(writable_xdg)
    assert os.environ["MPLCONFIGDIR"] == str(writable_mpl)

    # When XDG_CONFIG_HOME is not writable, fallback creates ultraplot subfolders.
    blocker = tmp_path / "not_a_dir"
    blocker.write_text("file", encoding="utf-8")
    fallback_tmp = tmp_path / "fallback_tmp"
    fallback_tmp.mkdir()
    monkeypatch.setenv("XDG_CONFIG_HOME", str(blocker))
    monkeypatch.setattr(env_setup.tempfile, "gettempdir", lambda: str(fallback_tmp))

    env_setup.ensure_writable_config_env()

    xdg_fallback = fallback_tmp / "ultraplot-docs-env" / "xdg"
    assert os.environ["XDG_CONFIG_HOME"] == str(xdg_fallback)
    for sub in ("cmaps", "cycles", "colors", "fonts"):
        assert (xdg_fallback / "ultraplot" / sub).is_dir()
