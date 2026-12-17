"""Tests for UltraPlot's Astro release notes builder in ``docs/scripts/build_extras.py``."""

from __future__ import annotations

import json
import sys
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS_SCRIPTS = ROOT / "docs" / "scripts"


def _load_module():
    if str(DOCS_SCRIPTS) not in sys.path:
        sys.path.insert(0, str(DOCS_SCRIPTS))
    import build_extras

    return build_extras


def _configure_temp_dirs(module, monkeypatch, tmp_path: Path):
    data_dir = tmp_path / "data"
    generated_dir = data_dir / "generated"
    generated_dir.mkdir(parents=True)
    monkeypatch.setattr(module, "DOCS_DIR", tmp_path)
    monkeypatch.setattr(module, "DATA_DIR", data_dir)
    monkeypatch.setattr(module, "GENERATED_DATA_DIR", generated_dir)
    monkeypatch.setattr(module, "ensure_dirs", lambda: None)
    return data_dir, generated_dir


def test_format_release_body_renders_html():
    module = _load_module()
    body = """
# UltraPlot v9.9.9

Highlights
----------

* Fix a regression by @cvanelteren in https://github.com/Ultraplot/UltraPlot/pull/123
* Replace arrows → with ASCII

```python
# keep code comment intact
print("ok")
```
"""
    rendered = module.format_release_body(body)

    assert '<div class="uplt-whats-new-release-body">' in rendered
    assert "<h2>UltraPlot v9.9.9</h2>" in rendered
    assert "by @cvanelteren in" not in rendered
    assert "->" in unescape(rendered)
    assert '<code class="language-python">' in rendered
    assert "# keep code comment intact" in rendered
    assert "## keep code comment intact" not in rendered


def test_build_whats_new_formats_titles_and_writes_json(monkeypatch, tmp_path):
    module = _load_module()
    _, generated_dir = _configure_temp_dirs(module, monkeypatch, tmp_path)
    monkeypatch.setattr(
        module,
        "fetch_all_releases",
        lambda: [
            {
                "tag_name": "v1.2.3",
                "name": "v1.2.3: Release title",
                "published_at": "2026-04-02T10:00:00Z",
                "body": "Hello world",
            }
        ],
    )

    payload = module.build_whats_new(fetch_online=True)

    assert payload["total"] == 1
    release = payload["releases"][0]
    assert release["tag"] == "v1.2.3"
    assert release["title"] == "v1.2.3: Release title"
    assert release["date"] == "2026-04-02"
    assert '<div class="uplt-whats-new-release-body">' in release["body_html"]
    assert "<p>Hello world</p>" in release["body_html"]

    written = json.loads((generated_dir / "whats_new.json").read_text(encoding="utf-8"))
    assert written == payload


def test_format_release_body_preserves_code_inside_details():
    """Fenced code blocks nested inside ``<details>`` must turn into proper
    ``<pre><code>`` HTML rather than literal backticks."""
    module = _load_module()
    body = (
        "# v9.9.9\n\n"
        "<details><summary>snippet</summary>\n\n"
        "```python\n"
        "import ultraplot as uplt\n"
        "fig, ax = uplt.subplots()\n"
        "```\n\n"
        "</details>\n"
    )

    rendered = module.format_release_body(body)

    assert "<details><summary>snippet</summary>" in rendered
    assert '<pre><code class="language-python">' in rendered
    assert "import ultraplot as uplt" in rendered
    assert "```python" not in rendered


def test_build_whats_new_handles_empty_body(monkeypatch, tmp_path):
    """A release with an empty body must not crash and must still emit metadata."""
    module = _load_module()
    _configure_temp_dirs(module, monkeypatch, tmp_path)
    monkeypatch.setattr(
        module,
        "fetch_all_releases",
        lambda: [
            {
                "tag_name": "v0.0.1",
                "name": "v0.0.1",
                "published_at": "2026-01-01T00:00:00Z",
                "body": None,
            }
        ],
    )

    payload = module.build_whats_new(fetch_online=True)

    assert payload["total"] == 1
    release = payload["releases"][0]
    assert release["title"] == "v0.0.1"
    assert release["date"] == "2026-01-01"
    assert '<div class="uplt-whats-new-release-body">' in release["body_html"]


def test_build_whats_new_falls_back_to_seed_when_api_returns_nothing(
    monkeypatch, tmp_path
):
    module = _load_module()
    data_dir, _ = _configure_temp_dirs(module, monkeypatch, tmp_path)
    monkeypatch.setattr(module, "fetch_all_releases", lambda: [])

    empty_payload = module.build_whats_new(fetch_online=True)
    assert empty_payload == {"total": 0, "releases": []}

    seeded = [{"tag": "v0.1.0", "title": "v0.1.0", "date": "2026-01-01", "url": ""}]
    (data_dir / "whats_new_seed.json").write_text(json.dumps(seeded), encoding="utf-8")
    fallback_payload = module.build_whats_new(fetch_online=True)
    assert fallback_payload == {"total": 1, "releases": seeded}


def test_format_release_body_recognises_indented_atx_headings():
    """Some GitHub release bodies indent whole sections by two spaces in the
    source Markdown; leading indentation up to three spaces must still parse
    as an ATX heading."""
    module = _load_module()
    body = (
        "  ### Layout, Rendering, and Geo Improvements\n\n"
        "  - Bullet one\n"
        "  - Bullet two\n"
    )

    rendered = module.format_release_body(body)

    assert "<h4>Layout, Rendering, and Geo Improvements</h4>" in rendered
    assert "### Layout" not in rendered
    assert "<p>### " not in rendered


def test_format_release_body_strips_bot_attribution():
    """``@dependabot[bot]`` and ``@pre-commit-ci[bot]`` style handles must be
    stripped along with regular ``@user`` ones; only the PR URL should
    remain."""
    module = _load_module()
    body = (
        "* Bump deps by @dependabot[bot] in "
        "https://github.com/Ultraplot/UltraPlot/pull/671\n"
        "* Autoupdate by @pre-commit-ci[bot] in "
        "https://github.com/Ultraplot/UltraPlot/pull/674\n"
        "* Real fix by @cvanelteren in "
        "https://github.com/Ultraplot/UltraPlot/pull/696\n"
    )

    rendered = module.format_release_body(body)

    assert "@dependabot" not in rendered
    assert "@pre-commit-ci" not in rendered
    assert "@cvanelteren" not in rendered
    assert "https://github.com/Ultraplot/UltraPlot/pull/671" in rendered
    assert "https://github.com/Ultraplot/UltraPlot/pull/696" in rendered


def test_archived_release_links_to_the_versioned_record():
    module = _load_module()
    doi = "https://doi.org/10.5281/zenodo.15733565"
    assert module.clean_release_markdown(f"[{doi}]({doi})") == (
        f"[{doi}](https://zenodo.org/records/15733565)"
    )
