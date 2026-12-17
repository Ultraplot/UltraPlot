"""Regression tests for bookmarks from the Sphinx documentation."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

DOCS = Path(__file__).resolve().parents[2] / "docs"


@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(DOCS / "scripts"))
    import build_redirects

    pages = {
        "api": '<h2 id="axes" data-api-module="ultraplot.axes">Axes</h2>',
        "api/ultraplot.axes.PlotAxes": (
            '<div data-legacy-qualnames="ultraplot.axes.plot.PlotAxes" '
            'id="ultraplot.axes.PlotAxes"></div>'
            '<h2 id="methods">Methods</h2><article id="parametric" data-member-item></article>'
        ),
        "guides/basics": '<h2 id="ug_format">Formatting</h2><h2 id="line-plots">Line plots</h2>',
        "whats-new": '<article id="v2-1-3">Release</article><article id="v1-11">Past release</article>',
        "configuration": '<h2 id="rc-table">Table of settings</h2>',
        "gallery/geo/map": "<h1>A map</h1>",
    }
    for route, body in pages.items():
        dest = tmp_path / route / "index.html"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(body)
    (tmp_path / "index.html").write_text(
        "".join(f'<a href="./{route}/">Link</a>' for route in pages)
        + '<a href="./gallery/geo/map.html">Existing page</a>'
    )
    (tmp_path / "gallery/geo/map.html").write_text("<p>Real file</p>")
    build_redirects.build_redirects(tmp_path)
    return tmp_path


def test_redirects_keep_real_pages_and_are_outside_navigation(site):
    import build_redirects
    import check_links

    assert not check_links.check_site(site).has_internal_errors
    assert (site / "gallery/geo/map.html").read_text() == "<p>Real file</p>"
    for old, new in (
        ("api/ultraplot.axes.PlotAxes", "./ultraplot.axes.PlotAxes/"),
        ("api/ultraplot.axes.plot.PlotAxes", "./ultraplot.axes.PlotAxes/"),
        ("api/ultraplot.axes", "./#axes"),
        ("basics", "./guides/basics/"),
        ("examples/geo/map", "./../../gallery/geo/map/"),
    ):
        stub = (site / f"{old}.html").read_text()
        assert 'name="robots" content="noindex"' in stub
        assert f'rel="canonical" href="{new}"' in stub
        assert f'content="0; url={new}"' in stub
    before = {p: p.read_bytes() for p in site.rglob("*.html")}
    build_redirects.build_redirects(site)
    assert before == {p: p.read_bytes() for p in site.rglob("*.html")}


def test_link_check_still_detects_chains_and_missing_pages(site):
    import build_redirects
    import check_links

    (site / "old.html").write_text(build_redirects.render_redirect("./api.html", {}))
    (site / "bad.html").write_text(build_redirects.render_redirect("./gone/", {}))
    report = check_links.check_site(site)
    assert {route for route, _, _ in report.broken_links} == {"/old.html", "/bad.html"}


def test_missing_api_metadata_is_an_error(site):
    import build_redirects

    (site / "api/index.html").write_text("<h1>API</h1>")
    with pytest.raises(ValueError, match="API module"):
        build_redirects.build_redirects(site)


def test_callable_and_class_attributes_have_real_targets(monkeypatch):
    monkeypatch.syspath_prepend(str(DOCS / "scripts"))
    import build_api
    from rst_to_md import LinkContext

    class Scale:
        __module__ = "ultraplot.scale"
        name = "linear"
        _internal = 123

        def __call__(self, value):
            return value

    ctx = LinkContext()
    methods, attributes = build_api._collect_class_members(Scale, ctx)
    assert [m["name"] for m in methods] == ["__call__"]
    assert [(a["name"], a["value"]) for a in attributes] == [("name", "'linear'")]
    assert ctx.resolve_doc("/users/explain/configuration") == (
        "https://matplotlib.org/stable/users/explain/configuration.html"
    )


@pytest.mark.skipif(not shutil.which("node"), reason="Node runs the Astro page scripts")
def test_sphinx_bookmark_opens_the_method_and_preserves_query(site):
    """Run the same two scripts a browser gets, including a prefixed deployment."""
    page = (DOCS / "src/pages/api/[symbol].astro").read_text()
    script = re.search(r"<script is:inline>(.*?)</script>", page, re.S)[1]
    cases = []
    for old, fragment, new in (
        (
            "api/ultraplot.axes.PlotAxes",
            "ultraplot.axes.PlotAxes.parametric",
            "parametric",
        ),
        ("api/ultraplot.axes.PlotAxes", "PlotAxes%2Eparametric", "parametric"),
        ("api/ultraplot.axes.PlotAxes", "ultraplot.axes.Axes.parametric", "parametric"),
        ("api/ultraplot.axes.PlotAxes", "methods-summary", "methods"),
        ("api/ultraplot.axes.PlotAxes", "parametric", "parametric"),
        ("api/ultraplot.axes.PlotAxes", "Other.parametric", "Other.parametric"),
        ("api/ultraplot.axes.PlotAxes", "%zz", "%zz"),
        ("basics", "ug-format", "ug_format"),
        ("basics", "Formatting", "ug_format"),
        ("basics", "Line-plots", "line-plots"),
        ("whats_new", "v2-1-3-2026-03-11", "v2-1-3"),
        ("whats_new", "v1-11-various-bug-fixes-2025-04-25", "v1-11"),
        ("whats_new", "v9-9-9-unknown", "v9-9-9-unknown"),
        ("configuration", "ug-rctable", "rc-table"),
        ("api", "module-ultraplot.axes", "axes"),
    ):
        stub = (site / f"{old}.html").read_text()
        cases.append(
            {
                "path": old + ".html?view=full#" + fragment,
                "script": re.search(r"<script>(.*?)</script>", stub, re.S)[1],
                "href": re.search(r'rel="canonical" href="([^"]+)"', stub)[1],
                "expected": new,
            }
        )
    harness = """
const {cases, page} = JSON.parse(require("fs").readFileSync(0, "utf8"));
const assert = require("node:assert/strict");
const vm = require("node:vm");
for (const base of ["https://docs.test/", "https://docs.test/en/872/"]) {
  for (const c of cases) {
    const location = new URL(c.path, base);
    location.replace = url => { location.href = url; };
    const canonical = new URL(c.href, location);
    const banner = {id: "ultraplot.axes.PlotAxes", dataset: {
      legacyQualnames: "ultraplot.axes.plot.PlotAxes",
      memberPrefixes: "ultraplot.axes.PlotAxes ultraplot.axes.Axes PlotAxes"
    }};
    const details = {open: false};
    const document = {
      querySelector: s => s.startsWith("link") ? canonical :
        s === "[data-member-prefixes]" ? banner : null,
      getElementById: id => ["methods", "parametric"].includes(id) ? {
        id, hasAttribute: () => id === "parametric",
        querySelector: () => details, scrollIntoView() {}
      } : null,
    };
    vm.runInNewContext(c.script, {location, document, URL});
    if (c.path.includes("PlotAxes")) {
      const window = {location, addEventListener() {},
        history: {replaceState: (_, __, hash) => {location.hash = hash;}}};
      vm.runInNewContext(page, {window, document, URLSearchParams});
      assert.equal(location.href.split("?")[0], base + "api/ultraplot.axes.PlotAxes/");
      if (c.expected === "parametric") assert.ok(details.open);
    }
    assert.equal(location.hash, "#" + c.expected);
    assert.equal(location.search, "?view=full");
  }
}
"""
    subprocess.run(
        ["node", "-e", harness],
        check=True,
        text=True,
        input=json.dumps({"cases": cases, "page": script}),
    )
