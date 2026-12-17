"""Add Sphinx bookmark redirects to an Astro build after indexing.

Read the rendered routes, not a second copy of the API metadata. Relative
targets support both root deployments and versioned Read the Docs previews.
The API page itself resolves qualified member names and opens the details.
"""

from __future__ import annotations

import argparse
import html
import json
import posixpath
import re
from html.parser import HTMLParser
from pathlib import Path

MARKER = '<meta name="ultraplot-legacy-redirect" content="true">'
CONFIG_LABELS = {
    "ug-rctable": "rc-table",
    "ug-ultraplotrc": "the-ultraplotrc-file",
    "ug-rcultraplot": "ultraplot-settings",
    "ug-rcmeta": "meta-settings",
    "ug-rcmatplotlib": "matplotlib-settings",
    "font-table": "relative-font-size-table",
}


class Destination(HTMLParser):
    """Read only the anchors and public aliases present in the built page."""

    def __init__(self, path: Path):
        super().__init__()
        self.ids: set[str] = set()
        self.modules: dict[str, str] = {}
        self.aliases: list[str] = []
        self.headings: dict[str, str] = {}
        self.heading = None
        self.feed(path.read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        anchor = attrs.get("id")
        if anchor:
            self.ids.add(anchor)
            if tag in ("h2", "h3", "h4"):
                self.heading = anchor
                self.headings[anchor] = ""
            if module := attrs.get("data-api-module"):
                self.modules[module] = anchor
            if aliases := attrs.get("data-legacy-qualnames"):
                self.aliases.extend(aliases.split())

    def handle_data(self, data):
        if self.heading:
            self.headings[self.heading] += data

    def handle_endtag(self, tag):
        if tag in ("h2", "h3", "h4"):
            self.heading = None

    def fragments(self, route: str) -> dict[str, str]:
        # Docutils folds case and punctuation in explicit labels (ug_format).
        mapping = {}
        for anchor in sorted(self.ids):
            slug = re.sub(r"[^a-z0-9]+", "-", anchor.lower()).strip("-")
            if slug and "." not in anchor and slug not in self.ids:
                mapping.setdefault(slug, anchor)
        if not route.startswith("api/"):
            # nbsphinx kept capital letters, and Sphinx often used both the
            # heading text and an explicit label for the same section.
            for anchor, title in self.headings.items():
                mapping[anchor] = anchor
                slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
                if slug and slug not in self.ids:
                    mapping.setdefault(slug, anchor)
        if route == "whats-new":
            for anchor in sorted(self.ids):
                if re.fullmatch(r"v\d+-\d+(?:-\d+)?", anchor):
                    mapping[anchor] = anchor
        if route == "configuration":
            for old, new in CONFIG_LABELS.items():
                if new in self.ids and old not in self.ids:
                    mapping.setdefault(old, new)
                if old in mapping and old.replace("-", "_") not in self.ids:
                    mapping[old.replace("-", "_")] = mapping[old]
        for module, anchor in self.modules.items():
            mapping[f"module-{module}"] = mapping[module] = anchor
        return mapping


def render_redirect(target: str, fragments: dict[str, str]) -> str:
    # Only the query and fragment come from the visitor. The relative path
    # always comes from a canonical output directory.
    href = html.escape(target, quote=True)
    data = json.dumps(fragments, separators=(",", ":")).replace("<", r"\u003c")
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="robots" content="noindex">
{MARKER}
<title>Redirecting…</title>
<link rel="canonical" href="{href}">
<noscript><meta http-equiv="refresh" content="0; url={href}"></noscript>
<script>
  const target = new URL(document.querySelector('link[rel="canonical"]').href);
  const fragments = {data};
  target.search = location.search;
  if (location.hash) {{
    let key = location.hash.slice(1);
    try {{ key = decodeURIComponent(key); }} catch {{ /* keep malformed escapes */ }}
    // Old release headings also included the title and date after the tag.
    const tag = key.match(/^v[0-9]+-[0-9]+(?:-[0-9]+)?(?=-)/)?.[0];
    const match = [key, key.toLowerCase(), tag].find(k => k && Object.hasOwn(fragments, k));
    target.hash = match ? fragments[match] : location.hash;
  }}
  location.replace(target.href);
</script>
</head>
<body data-pagefind-ignore><a href="{href}">Continue to the documentation</a></body>
</html>
"""


def build_redirects(site_dir: Path) -> int:
    site_dir = site_dir.resolve()
    if not (site_dir / "index.html").is_file():
        raise FileNotFoundError(f"Missing Astro build in {site_dir}")
    routes = {
        index.parent.relative_to(site_dir).as_posix(): index
        for index in sorted(site_dir.rglob("index.html"))
    }
    written = set()
    for route, index in routes.items():
        page = Destination(index)
        fragments = page.fragments(route)
        paths: dict[str, str] = {}
        if route == ".":
            paths["search"] = ""
        elif route.startswith("guides/"):
            paths[route.removeprefix("guides/")] = ""
        elif route.startswith("gallery/"):
            # Both paths occur in the published Sphinx inventory. The older
            # semantic-legends example also moved between categories.
            paths[route] = ""
            paths[route.replace("gallery/", "examples/", 1)] = ""
            if route == "gallery/legends_colorbars/03_semantic_legends":
                paths["examples/legend_types/01_semantic_legends"] = ""
        elif route.startswith("api/"):
            paths[route] = ""
            for alias in page.aliases:
                if (
                    re.fullmatch(r"ultraplot(?:\.\w+)+", alias)
                    and f"api/{alias}" not in routes
                ):
                    paths[f"api/{alias}"] = ""
        elif route == "api":
            if not page.modules:
                raise ValueError(
                    "Missing API module anchors. Rebuild the Astro site first."
                )
            paths.update(dict.fromkeys(["api", "genindex", "py-modindex"], ""))
            for module, anchor in page.modules.items():
                if (
                    re.fullmatch(r"ultraplot(?:\.\w+)+", module)
                    and f"api/{module}" not in routes
                ):
                    paths[f"api/{module}"] = f"#{anchor}"
        elif "/" not in route:
            paths[route] = ""
            paths[route.replace("-", "_")] = ""

        for stem, default in paths.items():
            path = site_dir / f"{stem}.html"
            if path in written or path.is_symlink():
                continue
            if path.exists() and MARKER not in path.read_text(encoding="utf-8"):
                continue  # Keep real Astro pages, including the home page.
            relative = posixpath.relpath(route, posixpath.dirname(stem) or ".")
            target = "./" if relative == "." else f"./{relative}/"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                render_redirect(target + default, fragments), encoding="utf-8"
            )
            written.add(path)
    return len(written)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--site-dir", type=Path, default=Path(__file__).resolve().parents[1] / "dist"
    )
    count = build_redirects(parser.parse_args().site_dir)
    print(f"[redirects] Wrote {count} legacy Sphinx redirects")
