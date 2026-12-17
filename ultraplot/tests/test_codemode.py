"""Tests for UltraPlot's sandboxed Code Mode SDK and execution engine."""

from __future__ import annotations

import base64
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

from ultraplot import _codemode as codemode


@pytest.fixture
def docs(tmp_path, monkeypatch):
    root = tmp_path / "docs"
    root.mkdir()
    (root / "colorbars.rst").write_text(
        "Shared colorbars\nUse a shared colorbar.\nLine 3\nLine 4\n",
        encoding="utf-8",
    )
    (root / "example.py").write_text("# A colorbar example\n", encoding="utf-8")
    (root / "unrelated.md").write_text("Geographic projections\n", encoding="utf-8")
    (root / "whats_new.rst").write_text(
        "Added shared colorbars in version 2.6.\n", encoding="utf-8"
    )
    (root / "changelog.rst").write_text("shared colorbars " * 100, encoding="utf-8")
    monkeypatch.setattr(codemode, "DOCS", root)
    return root


# --- Discovery (`search`) ---------------------------------------------------


def test_search_empty_query_returns_sdk_catalog(docs):
    res = codemode.search()
    assert res["category"] == "all"
    names = [item["name"] for item in res["sdk"]]
    assert any("api.search_docs" in n for n in names)
    assert any("api.inspect_figures" in n for n in names)
    assert any("api.render_figure" in n for n in names)


def test_search_sdk_category_filters_helpers(docs):
    res = codemode.search("colormap", category="sdk")
    assert res["category"] == "sdk"
    assert any("list_colormaps" in item["name"] for item in res["sdk"])


def test_search_federated_all_category(docs):
    res = codemode.search("colorbar", category="all", limit=5)
    assert "sections" in res
    assert "docs" in res["sections"]
    assert res["sections"]["docs"][0]["path"] == "docs/colorbars.rst"
    assert "rc" in res["sections"]
    assert "aliases" in res["sections"]


@pytest.mark.parametrize(
    "category, query",
    [
        ("docs", "shared colorbars"),
        ("release_notes", "shared colorbars"),
        ("api", "subplots"),
        ("rc", "title.loc"),
        ("aliases", "refwidth"),
        ("colormaps", "viridis"),
        ("cycles", "colorblind"),
        ("colors", "blue"),
        ("projections", "aea"),
        ("scales", "log"),
        ("locators", "auto"),
        ("formatters", "sci"),
        ("norms", "div"),
    ],
)
def test_search_individual_categories(docs, category, query):
    res = codemode.search(query, category=category, limit=5)
    assert res["category"] == category
    assert res["results"], f"Expected non-empty results for {category!r} / {query!r}"


def test_search_rejects_unknown_category():
    res = codemode.search("colorbar", category="nonexistent")
    assert "error" in res
    assert "valid_categories" in res


# --- SDK methods (`UltraPlotCodeAPI`) ---------------------------------------


def test_docs_search_ranks_and_excludes_release_notes(docs):
    api = codemode.UltraPlotCodeAPI(docs_root=docs)
    results = api.search_docs("  Shared colorbars  ")
    assert results[0]["path"] == "docs/colorbars.rst"
    assert "Shared colorbars" in results[0]["content"]
    assert all(item["score"] > 0 for item in results)
    assert not any(
        "changelog" in item["path"] or "whats_new" in item["path"] for item in results
    )
    assert api.search_docs("missingword") == []
    assert api.search_docs("   ") == []


@pytest.mark.parametrize("limit, expected", [(-1, 1), (2, 2), (100, 20)])
def test_docs_search_limits_results(docs, limit, expected):
    for i in range(25):
        (docs / f"example{i}.md").write_text("colorbar", encoding="utf-8")
    api = codemode.UltraPlotCodeAPI(docs_root=docs)
    assert len(api.search_docs("colorbar", limit=limit)) == expected


def test_docs_search_centers_excerpt_on_the_densest_group(docs):
    text = "colorbar here" + " " * 2800 + "labels on colorbars" + " " * 3000
    (docs / "layout.md").write_text(text, encoding="utf-8")
    api = codemode.UltraPlotCodeAPI(docs_root=docs)
    hits = api.search_docs("colorbar labels")
    excerpt = next(r["content"] for r in hits if r["path"] == "docs/layout.md")
    assert "labels on colorbars" in excerpt and "colorbar here" not in excerpt
    assert excerpt.startswith("...\n") and excerpt.endswith("\n...")
    # A hit from the file name alone starts at the top of the document.
    assert api.search_docs("layout")[0]["content"].startswith("colorbar here")


def test_release_search_ignores_invalid_or_unrelated_cached_data(tmp_path):
    api = codemode.UltraPlotCodeAPI(docs_root=tmp_path)
    seed = tmp_path / "src/data/whats_new_seed.json"
    seed.parent.mkdir(parents=True)
    seed.write_text("[", encoding="utf-8")
    assert api.search_release_notes("grid") == []
    (tmp_path / "whats_new.rst").write_text("New legends", encoding="utf-8")
    assert api.search_release_notes("   ") == []
    assert api.search_release_notes("grid") == []


def test_missing_documentation(tmp_path):
    api = codemode.UltraPlotCodeAPI(docs_root=tmp_path / "missing")
    assert "not installed" in api.search_docs("colorbar")[0]["error"]
    assert api.search_release_notes("colorbar") == []
    assert api.list_docs() == []


def test_unreadable_documents_are_skipped(docs, monkeypatch):
    original = Path.read_text

    def read(path, *args, **kwargs):
        if path.suffix == ".rst":
            raise OSError("unreadable")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read)
    api = codemode.UltraPlotCodeAPI(docs_root=docs)
    assert api.search_docs("colorbar")[0]["path"] == "docs/example.py"
    assert api.search_release_notes("colorbar") == []


def test_astro_docs_skip_generated_trees(docs):
    for folder in (
        "src/content/docs",
        "node_modules",
        "dist",
        "scripts",
        "public",
        ".astro",
    ):
        directory = docs / folder
        directory.mkdir(parents=True)
        (directory / "guide.mdx").write_text("Shared sky labels", encoding="utf-8")
    api = codemode.UltraPlotCodeAPI(docs_root=docs)
    path = "docs/src/content/docs/guide.mdx"
    assert api.list_docs("guide.mdx") == [path]
    assert [r["path"] for r in api.search_docs("sky")] == [path]


def test_release_notes_supports_rst_and_astro_seed_json(tmp_path):
    # Astro seed JSON fallback when whats_new.rst is absent
    root = tmp_path / "astro_docs"
    seed = root / "src" / "data" / "whats_new_seed.json"
    seed.parent.mkdir(parents=True)
    seed.write_text(
        json.dumps(
            [
                {
                    "tag": "v2.7.0",
                    "title": "v2.7.0: Treemap support",
                    "date": "2026-06-01",
                    "body_md": "Added treemap plotting support.",
                },
                {
                    "tag": "v2.7.3",
                    "title": "Maintenance update",
                    "date": "2026-10-21",
                    "body_html": "<p>Fix <code>colorbars</code> &amp; legends.</p>",
                },
            ]
        ),
        encoding="utf-8",
    )
    api = codemode.UltraPlotCodeAPI(docs_root=root)
    hits = api.search_release_notes("treemap")
    assert len(hits) == 1
    assert hits[0]["tag"] == "v2.7.0"
    assert "treemap" in hits[0]["content"].lower()
    html_hits = api.search_release_notes("colorbars")
    assert [r["tag"] for r in html_hits] == ["v2.7.3"]
    assert "Fix colorbars & legends." in html_hits[0]["content"]
    assert "<code>" not in html_hits[0]["content"]


@pytest.mark.parametrize("suffix", [".py", ".rst", ".md", ".mdx", ".txt"])
def test_read_doc_accepts_supported_files_and_line_ranges(docs, suffix):
    path = docs / ("sample" + suffix)
    path.write_text("Line 1 π\nLine 2\nLine 3\n", encoding="utf-8")
    api = codemode.UltraPlotCodeAPI(docs_root=docs)
    assert api.read_doc(path.name) == "Line 1 π\nLine 2\nLine 3\n"
    assert api.read_doc(" docs/" + path.name + " ") == "Line 1 π\nLine 2\nLine 3\n"
    assert api.read_doc(path.name, start_line=2, end_line=2) == "Line 2"


def test_read_doc_rejects_invalid_and_outside_paths(docs):
    api = codemode.UltraPlotCodeAPI(docs_root=docs)
    with pytest.raises(FileNotFoundError):
        api.read_doc("missing.rst")

    (docs / "image.png").write_bytes(b"image")
    with pytest.raises(ValueError, match="Unsupported"):
        api.read_doc("image.png")

    outside = docs.parent / "secret.txt"
    outside.write_text("private", encoding="utf-8")
    (docs / "link.txt").symlink_to(outside)
    for bad in ("../secret.txt", "docs/../secret.txt", str(outside), "link.txt"):
        with pytest.raises(ValueError, match="inside"):
            api.read_doc(bad)


@pytest.mark.parametrize(
    "symbol",
    ["axes.Axes.format", "ultraplot.axes.Axes.format", " symbol: axes.Axes.format "],
)
def test_get_api_and_source_inspect_live_object(symbol):
    api = codemode.UltraPlotCodeAPI()
    info = api.get_api(symbol)
    assert info["found"]
    assert info["symbol"] == "ultraplot.axes.Axes.format"
    assert info["signature"]
    assert "title" in info["docstring"]
    assert info["source_file"].endswith("base.py")
    assert info["source_line"] > 0

    src = api.get_source(symbol, max_lines=5)
    assert src["found"]
    assert "def format(" in src["source"]
    assert "truncated" in src["source"]


def test_get_api_and_source_edge_cases(monkeypatch):
    api = codemode.UltraPlotCodeAPI()
    assert api.get_api("_no_such_symbol_") == {
        "found": False,
        "symbol": "ultraplot._no_such_symbol_",
    }
    assert api.get_source("_no_such_symbol_") == {
        "found": False,
        "symbol": "ultraplot._no_such_symbol_",
    }

    ver = api.get_api("__version__")
    assert ver["found"]
    assert ver["signature"] is None
    assert ver["source_file"] is None

    def cyclic():
        """Cyclic wrapper."""

    cyclic.__wrapped__ = cyclic
    monkeypatch.setattr(sys.modules["ultraplot"], "cyclic", cyclic, raising=False)
    assert api.get_api("cyclic")["signature"] is None
    assert api.get_source("cyclic")["source"] is None

    monkeypatch.setattr(
        codemode.inspect, "getdoc", Mock(side_effect=RuntimeError("boom"))
    )
    assert api.get_api("cyclic")["docstring"] is None


def test_discovery_matches_qualified_modules_and_members():
    api = codemode.UltraPlotCodeAPI()
    axes = api.list_symbols("axes", query="CartesianAxes", limit=1)
    assert axes == api.list_symbols("ultraplot.axes", query="CartesianAxes", limit=1)
    assert axes[0]["symbol"] == "ultraplot.axes.CartesianAxes"
    assert api.list_symbols("missing_module") == []
    assert api.get_api("symbol: ultraplot.figure")["kind"] == "module"
    assert "format" in api.get_api("figure.Figure")["own_members"]
    source = api.get_source("figure.Figure.format", max_lines=1)["source"]
    assert source.count("\n") == 1 and "more lines truncated" in source


def test_rc_lookup_by_dotless_alias_and_registry_limits():
    api = codemode.UltraPlotCodeAPI()
    key = api.rc_info("legendlinewidth", limit=1)[0]
    assert key["key"] == "legend.linewidth"
    alias = api.aliases("legendlinewidth", scope="rc", limit=1)[0]
    assert alias["canonical"] == key["key"]
    assert "legendlinewidth" in alias["aliases"]
    assert len(api.rc_info(limit=2)) == 2
    cycles = api.list_colormaps(kind="cycle", limit=2)
    assert len(cycles) == 2 and all(r["kind"] == "cycle" for r in cycles)


def test_rc_aliases_and_registries():
    api = codemode.UltraPlotCodeAPI()

    rc_hits = api.rc_info("title.loc")
    assert any(item["key"] == "title.loc" for item in rc_hits)

    alias_hits = api.aliases("refwidth", scope="figure.init")
    assert any(
        item["canonical"] == "refwidth" and "axwidth" in item["aliases"]
        for item in alias_hits
    )

    cmaps = api.list_colormaps("viridis", kind="cmap")
    assert any(item["name"].lower() == "viridis" for item in cmaps)

    projs = api.list_projections("aea")
    assert any(
        item["key"] == "aea" and "Albers Equal Area" in item["name"] for item in projs
    )


# --- Sandbox policy & execution (`execute`) ---------------------------------


@pytest.mark.parametrize(
    "bad_code",
    [
        "import os\nos.listdir('.')",
        "from subprocess import run\nrun(['echo', 'hi'])",
        "import socket",
        "from . import mcp",
        "open('/etc/passwd').read()",
        "eval('1 + 1')",
        "exec('x = 1')",
        "().__class__.__bases__[0].__subclasses__()",
        "getattr(uplt, '__builtins__')",
        "globals()",
    ],
)
def test_sandbox_blocks_dangerous_code(bad_code):
    res = codemode.execute(bad_code)
    assert not res["ok"]
    assert "SandboxViolationError" in res["error"]


def test_worker_socket_restriction_supports_lazy_ssl_import():
    # Import ssl after the worker changes the socket module, as pyproj does.
    code = """
from ultraplot._codemode import _disable_network_sockets
_disable_network_sockets()
import socket
import ssl
try:
    socket.socket()
except PermissionError:
    pass
else:
    raise AssertionError("worker allowed socket creation")
"""
    subprocess.run([sys.executable, "-c", code], check=True, timeout=30)


def test_execute_multi_step_introspection_and_docs(docs):
    code = """
hits = api.search_docs("shared colorbars", limit=2)
doc_line = api.read_doc(hits[0]["path"], start_line=1, end_line=1)
sig = api.get_api("subplots")["signature"]
rc_title = api.rc_info("title.loc", limit=1)[0]["key"]
print("checked", doc_line)
{"doc_line": doc_line, "has_sig": bool(sig), "rc_title": rc_title}
"""
    res = codemode.execute(code, docs_root=docs)
    assert res["ok"], res
    assert res["result"] == {
        "doc_line": "Shared colorbars",
        "has_sig": True,
        "rc_title": "title.loc",
    }
    assert "checked Shared colorbars" in res["stdout"]


def test_execute_live_ultraplot_figure_validation_and_rendering(docs):
    code = """
x = np.linspace(0, 2 * np.pi, 50)
fig, ax = uplt.subplots(refwidth=3)
ax.plot(x, np.sin(x), label="sin")
ax.format(title="Sine Wave", xlabel="x", ylabel="sin(x)")
svg = api.render_figure(fig, fmt="svg")
{"svg_prefix": svg["svg"][:40], "bytes": svg["bytes"]}
"""
    res = codemode.execute(code, docs_root=docs)
    assert res["ok"], res
    assert (
        "<svg" in res["result"]["svg_prefix"] or "<?xml" in res["result"]["svg_prefix"]
    )
    assert len(res["figures"]) == 1
    fig_diag = res["figures"][0]
    assert fig_diag["axes_count"] == 1
    assert fig_diag["axes"][0]["title"] == "Sine Wave"
    assert fig_diag["axes"][0]["xlabel"] == "x"
    assert fig_diag["axes"][0]["lines"] == 1
    assert len(res["images"]) == 1
    assert res["images"][0]["format"] == "svg"


def test_execute_include_images_returns_valid_png_base64(docs):
    code = """
fig, ax = uplt.subplots(refwidth=2.5)
ax.plot([0, 1, 2], [0, 1, 0])
ax.format(title="PNG Check")
"""
    res = codemode.execute(code, include_images=True, docs_root=docs)
    assert res["ok"], res
    assert len(res["figures"]) == 1
    assert len(res["images"]) == 1
    img = res["images"][0]
    assert img["format"] == "png"
    raw = base64.b64decode(img["data_base64"])
    assert raw.startswith(b"\x89PNG\r\n\x1a\n")


def test_execute_blocks_doc_path_traversal_inside_worker(docs):
    outside = docs.parent / "secret.txt"
    outside.write_text("top-secret", encoding="utf-8")
    res = codemode.execute("api.read_doc('../secret.txt')", docs_root=docs)
    assert not res["ok"]
    assert "inside" in res["error"]


def test_execute_enforces_timeout(docs):
    res = codemode.execute("while True:\n    pass", timeout=1.0, docs_root=docs)
    assert not res["ok"]
    assert "TimeoutError" in res["error"]
