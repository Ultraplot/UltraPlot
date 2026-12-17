"""Convert UltraPlot reStructuredText prose to clean, MDX-safe Markdown.

Handles UltraPlot's custom roles (:rc:, :rcraw:, :mpltype:), Sphinx cross-references
(:ref:, :doc:, :class:, :meth:, :func:, :obj:, :mod:, :attr:, :data:, :pr:, :issue:,
:commit:, :kbd:, :math:), directives (note, warning, important, tip, admonition,
code-block, code, list-table, image, rubric, raw), simple underline tables,
external hyperlink targets, and section anchors.
"""

from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# External project documentation roots (replaces Sphinx intersphinx)
EXTERNAL_DOCS: dict[str, str] = {
    "matplotlib": "https://matplotlib.org/stable/api/",
    "numpy": "https://numpy.org/doc/stable/reference/",
    "scipy": "https://docs.scipy.org/doc/scipy/reference/",
    "pandas": "https://pandas.pydata.org/pandas-docs/stable/reference/api/",
    "xarray": "https://docs.xarray.dev/en/stable/generated/",
    "cartopy": "https://cartopy.readthedocs.io/stable/reference/",
    "basemap": "https://matplotlib.org/basemap/stable/",
    "pint": "https://pint.readthedocs.io/en/stable/",
    "networkx": "https://networkx.org/documentation/stable/reference/",
    "cycler": "https://matplotlib.org/cycler/",
    "python": "https://docs.python.org/3/library/",
}


def _matplotlib_url(name: str) -> str:
    """Follow Matplotlib's stable Sphinx inventory without a network fetch."""
    base = EXTERNAL_DOCS["matplotlib"]
    name = {
        "matplotlib.artist.Artists": "matplotlib.artist.Artist",
        "matplotlib.axes._axes.Axes": "matplotlib.axes.Axes",
        "matplotlib.axes.set_aspect": "matplotlib.axes.Axes.set_aspect",
        "matplotlib.colorbar.ColorbarBase.minorticks_on": "matplotlib.colorbar.Colorbar.minorticks_on",
        "matplotlib.projections.PolarAxes": "matplotlib.projections.polar.PolarAxes",
    }.get(name, name)
    if name == "matplotlib":
        return base
    if name in {"matplotlib.rcParams", "matplotlib.RcParams"}:
        return f"{base}matplotlib_configuration_api.html#{name}"
    if name == "matplotlib.pyplot":
        return f"{base}pyplot_summary.html"
    if name in {
        "matplotlib.figure.Figure.transFigure",
        "matplotlib.figure.Figure.transSubfigure",
    }:
        return "https://matplotlib.org/stable/users/explain/artists/transforms_tutorial.html"

    # Some modules put objects on a single page. Others generate a page
    # per class or method (including most Axes, Axis and Artist methods).
    for module, page in (
        ("matplotlib.projections.polar", "projections/polar"),
        ("matplotlib.transforms", "transformations"),
        ("matplotlib.backends.backend_pdf", "backend_pdf_api"),
    ):
        if name == module or name.startswith(module + "."):
            fragment = "" if name == module else f"#{name}"
            return f"{base}{page}.html{fragment}"
    parts = name.split(".")
    mod = parts[1]
    if len(parts) == 2:
        return f"{base}{mod}_api.html"
    if mod in {
        "backend_bases",
        "cm",
        "collections",
        "colorbar",
        "colorizer",
        "container",
        "contour",
        "dates",
        "font_manager",
        "image",
        "legend",
        "mlab",
        "path",
        "rcsetup",
        "sankey",
        "scale",
        "spines",
        "style",
        "text",
        "ticker",
        "tri",
        "units",
    } or (mod in {"artist", "axis"} and len(parts) == 3):
        return f"{base}{mod}_api.html#{name}"
    if len(parts) == 4 and mod in {"animation", "colors"}:
        return f"{base}_as_gen/{name.rsplit('.', 1)[0]}.html#{name}"
    return f"{base}_as_gen/{name}.html"


# Canonical doc slug -> Astro route mapping
DOC_ROUTES: dict[str, str] = {
    "index": "/",
    "install": "/install",
    "mcp": "/mcp",
    "usage": "/usage",
    "why": "/why",
    "why_ultraplot": "/guides/why_ultraplot",
    "first_figure": "/guides/first_figure",
    "recipes": "/guides/recipes",
    "basics": "/guides/basics",
    "subplots": "/guides/subplots",
    "cartesian": "/guides/cartesian",
    "data_aware": "/guides/data_aware",
    "networks": "/guides/networks",
    "colorbars_legends": "/guides/colorbars_legends",
    "colormaps": "/guides/colormaps",
    "1dplots": "/guides/1dplots",
    "2dplots": "/guides/2dplots",
    "projections": "/guides/projections",
    "insets_panels": "/guides/insets_panels",
    "stats": "/guides/stats",
    "fonts": "/guides/fonts",
    "cycles": "/guides/cycles",
    "colors": "/guides/colors",
    "configuration": "/configuration",
    "aliases": "/aliases",
    "keyword_aliases": "/keyword-aliases",
    "lazy_loading": "/lazy-loading",
    "external-links": "/external-links",
    "faq": "/faq",
    "contributing": "/contributing",
    "about": "/about",
    "whats_new": "/whats-new",
    "cheatsheet": "/cheatsheet",
    "plot_types": "/plot-types",
    "api": "/api",
    "gallery/index": "/gallery",
}

HEADING_CHARS = set("=-~^#*+`\"':._")
ALLOWED_HTML_TAGS = {
    "a",
    "aside",
    "br",
    "code",
    "details",
    "div",
    "em",
    "figcaption",
    "figure",
    "img",
    "kbd",
    "li",
    "ol",
    "p",
    "pre",
    "section",
    "span",
    "strong",
    "sub",
    "summary",
    "sup",
    "table",
    "tbody",
    "td",
    "th",
    "thead",
    "tr",
    "ul",
}


def slugify_heading(text: str) -> str:
    """Create a GitHub/Astro-compatible heading anchor slug."""
    cleaned = re.sub(r"`([^`]+)`", r"\1", text)
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"<[^>]+>", "", cleaned)
    cleaned = cleaned.lower().strip()
    cleaned = re.sub(r"[^a-z0-9\s-]", "", cleaned)
    cleaned = re.sub(r"[\s-]+", "-", cleaned).strip("-")
    return cleaned or "section"


@dataclass
class LinkContext:
    """Shared cross-reference context across all documentation pages."""

    symbol_index: dict[str, dict[str, Any]] = field(default_factory=dict)
    ref_anchors: dict[str, str] = field(default_factory=dict)
    rc_defaults: dict[str, Any] = field(default_factory=dict)
    mpl_rc_keys: set[str] = field(default_factory=set)
    rc_ultraplot_keys: set[str] = field(default_factory=set)
    rc_nodots: dict[str, str] = field(default_factory=dict)
    mpl_rc_keys_lower: dict[str, str] = field(default_factory=dict)
    _symbol_index_lower: dict[str, dict[str, Any]] = field(
        default_factory=dict, init=False, repr=False
    )

    def __post_init__(self) -> None:
        if not self.mpl_rc_keys_lower and self.mpl_rc_keys:
            self.mpl_rc_keys_lower = {k.lower(): k for k in self.mpl_rc_keys}
        self._symbol_index_lower = {k.lower(): v for k, v in self.symbol_index.items()}

    @classmethod
    def from_runtime(
        cls,
        symbol_index_path: Path | None = None,
        ref_anchors: dict[str, str] | None = None,
    ) -> "LinkContext":
        symbol_index: dict[str, dict[str, Any]] = {}
        if symbol_index_path and symbol_index_path.is_file():
            symbol_index = json.loads(symbol_index_path.read_text(encoding="utf-8"))

        rc_defaults: dict[str, Any] = {}
        mpl_rc_keys: set[str] = set()
        rc_ultraplot_keys: set[str] = set()
        rc_nodots: dict[str, str] = {}
        try:
            from matplotlib import rcParams
            from ultraplot.internals import rcsetup

            mpl_rc_keys = set(rcParams.keys())
            rc_ultraplot_keys = set(rcsetup._rc_ultraplot_table.keys())
            rc_nodots = dict(rcsetup._rc_nodots)
            for key in rcsetup._rc_ultraplot_default:
                rc_defaults[key] = rcsetup._rc_ultraplot_default[key]
            for key, val in rcParams.items():
                rc_defaults.setdefault(key, val)
        except Exception:
            pass

        return cls(
            symbol_index=symbol_index,
            ref_anchors=dict(ref_anchors or {}),
            rc_defaults=rc_defaults,
            mpl_rc_keys=mpl_rc_keys,
            rc_ultraplot_keys=rc_ultraplot_keys,
            rc_nodots=rc_nodots,
        )

    def resolve_doc(self, target: str) -> str:
        clean = target.strip().lstrip("/")
        if clean.endswith(".rst") or clean.endswith(".py"):
            clean = clean.rsplit(".", 1)[0]
        if clean in DOC_ROUTES:
            return DOC_ROUTES[clean]
        if clean.startswith("users/explain/"):
            # Inherited Matplotlib docs, including RcParams in 3.11.
            return f"https://matplotlib.org/stable/{clean}.html"
        if clean == "07_sankey":
            return "/gallery/plot_types/07_sankey"
        if clean.startswith("gallery/"):
            parts = clean.split("/")
            uplt_cats = {"layouts", "legends_colorbars", "geo", "plot_types", "colors"}
            if len(parts) >= 2 and (parts[1] in uplt_cats or parts[1] == "index"):
                return "/" + clean.removesuffix("/index")
            # Inherited Matplotlib docstring pointing to Matplotlib's gallery
            return f"https://matplotlib.org/stable/{clean}.html"
        return "/" + clean.replace("_", "-")

    def resolve_ref(self, target: str) -> tuple[str | None, str]:
        key = target.strip()
        lower = key.lower()
        if key in self.ref_anchors:
            return self.ref_anchors[key], key
        if lower in self.ref_anchors:
            return self.ref_anchors[lower], key
        if key in DOC_ROUTES:
            return DOC_ROUTES[key], key
        # Sphinx-Gallery auto-generated example anchors, e.g. sphx_glr_gallery_plot_types_13_raincloud.py
        glr_m = re.match(
            r"^sphx_glr_gallery_(layouts|legends_colorbars|geo|plot_types|colors)_(.+?)(?:\.py)?$",
            key,
        )
        if glr_m:
            cat, slug = glr_m.group(1), glr_m.group(2)
            label = re.sub(r"^\d+_", "", slug).replace("_", " ").capitalize()
            return f"/gallery/{cat}/{slug}", label
        if lower in ("api reference", "api"):
            return "/api", "API reference"
        if lower in ("whats_new", "what's new"):
            return "/whats-new", "What's New"
        if lower in ("usage",):
            return "/usage", "Usage"
        return None, key

    def resolve_py_symbol(self, target: str) -> tuple[str | None, str]:
        raw = target.strip()
        short = raw.startswith("~")
        qualname = raw.lstrip("~").lstrip(".")
        display = qualname.split(".")[-1] if short else qualname

        # Exact match in UltraPlot symbol index
        entry = self.symbol_index.get(qualname)
        if entry:
            return entry["url"], display

        # Try top-level alias `ultraplot.<name>`
        if (
            not qualname.startswith("ultraplot.")
            and f"ultraplot.{qualname}" in self.symbol_index
        ):
            entry = self.symbol_index[f"ultraplot.{qualname}"]
            return entry["url"], display

        # Case-insensitive exact match (e.g. `ultraplot.ticker.Simpleformatter`, `ultraplot.config.rc_UltraPlot`)
        ci_entry = self._symbol_index_lower.get(qualname.lower())
        if ci_entry:
            return ci_entry["url"], display

        if qualname.startswith("ultraplot."):
            parts = qualname.split(".")
            leaf = parts[-1]
            # Handle methods documented on PlotAxes referenced via `ultraplot.axes.Axes.<method>`
            if qualname.startswith("ultraplot.axes.Axes."):
                plot_entry = self.symbol_index.get(f"ultraplot.axes.PlotAxes.{leaf}")
                if plot_entry:
                    return plot_entry["url"], display
            # Handle moved/top-level symbols like `ultraplot.scale.Scale` -> `ultraplot.constructor.Scale`
            # or `ultraplot.axes.Axes.GeoAxes` -> `ultraplot.axes.GeoAxes`
            if leaf and not leaf.startswith("_") and leaf[0].isupper():
                top_entry = self.symbol_index.get(
                    f"ultraplot.{leaf}"
                ) or self._symbol_index_lower.get(f"ultraplot.{leaf}".lower())
                if top_entry:
                    return top_entry["url"], display

        # External packages
        root = qualname.split(".")[0]
        if root == "matplotlib":
            return _matplotlib_url(qualname), display
        if qualname == "numpy.pi":
            return (
                "https://numpy.org/doc/stable/reference/constants.html#numpy.pi",
                display,
            )
        if qualname == "pandas":
            return "https://pandas.pydata.org/pandas-docs/stable/", display
        if qualname == "xarray":
            return "https://docs.xarray.dev/en/stable/", display
        if root == "numpy":
            return (
                f"https://numpy.org/doc/stable/reference/generated/{qualname}.html",
                display,
            )
        elif root == "pandas":
            return (
                f"https://pandas.pydata.org/pandas-docs/stable/reference/api/{qualname}.html",
                display,
            )
        elif root == "xarray":
            return (
                f"https://docs.xarray.dev/en/stable/generated/{qualname}.html",
                display,
            )
        elif root == "cartopy":
            return (
                EXTERNAL_DOCS["cartopy"] + "projections.html",
                display,
            )
        elif root == "scipy":
            return (
                f"https://docs.scipy.org/doc/scipy/reference/generated/{qualname}.html",
                display,
            )
        elif root == "networkx":
            return "https://networkx.org/documentation/stable/reference/", display
        elif root == "python":
            return "https://docs.python.org/3/library/", display

        return None, display

    def resolve_rc(self, key: str, with_default: bool = False) -> str:
        clean = key.strip()
        label = f"rc[{clean!r}]" if "." in clean else f"rc.{clean}"
        canonical = self.rc_nodots.get(clean, clean)
        mpl_key = (
            canonical
            if canonical in self.mpl_rc_keys
            else self.mpl_rc_keys_lower.get(canonical.lower())
        )
        if mpl_key is not None:
            href: str | None = (
                "https://matplotlib.org/stable/users/explain/customizing.html"
                f"?highlight={mpl_key}#the-matplotlibrc-file"
            )
        elif not self.rc_ultraplot_keys or canonical in self.rc_ultraplot_keys:
            href = f"/configuration#rc-{re.sub(r'[^a-z0-9]+', '-', canonical.lower()).strip('-')}"
        else:
            href = None

        rendered = f"[`{label}`]({href})" if href else f"`{label}`"
        if with_default:
            default = self.rc_defaults.get(
                canonical, self.rc_defaults.get(clean, _MISSING)
            )
            if default is _MISSING:
                try:
                    from ultraplot.internals import rcsetup

                    default = rcsetup._get_default_param(canonical)
                except Exception:
                    default = _MISSING
            if default is not _MISSING:
                rendered += f" = `{default!r}`"
        return rendered


_MISSING = object()


def collect_rst_anchors(text: str, page_url: str) -> dict[str, str]:
    """Scan RST text for `.. _label:` anchors and map them to page_url#heading."""
    anchors: dict[str, str] = {}
    lines = text.splitlines()
    pending: list[str] = []
    seen_first_heading = False

    i = 0
    while i < len(lines):
        line = lines[i]
        m = re.match(r"^\.\.\s+_([A-Za-z0-9_.\- ]+):\s*$", line)
        if m:
            pending.append(m.group(1).strip())
            i += 1
            continue

        # External link target `.. _name: https://...` is NOT a section anchor
        if re.match(r"^\.\.\s+_[^:]+:\s+\S+", line):
            i += 1
            continue

        # Detect RST heading
        if (
            i + 1 < len(lines)
            and line.strip()
            and not line.startswith(" ")
            and _is_heading_underline(lines[i + 1], len(line.strip()))
        ):
            heading_text = line.strip()
            # Handle overline + title + underline
            if (
                _is_heading_underline(line.strip(), 3)
                and i + 2 < len(lines)
                and _is_heading_underline(lines[i + 2], len(lines[i + 1].strip()))
            ):
                heading_text = lines[i + 1].strip()
                i += 3
            else:
                i += 2

            slug = slugify_heading(heading_text)
            if pending:
                for label in pending:
                    if not seen_first_heading:
                        anchors[label] = page_url
                    else:
                        anchors[label] = f"{page_url}#{slug}"
                pending.clear()
            seen_first_heading = True
            continue

        if line.strip() and not line.startswith(".."):
            if pending:
                for label in pending:
                    anchors[label] = f"{page_url}#{slugify_heading(label)}"
                pending.clear()
        i += 1

    for label in pending:
        anchors[label] = page_url
    return anchors


def _is_heading_underline(line: str, min_len: int = 3) -> bool:
    s = line.strip()
    if len(s) < max(3, min_len - 2):
        return False
    return len(set(s)) == 1 and s[0] in HEADING_CHARS


def _parse_role_target(body: str) -> tuple[str | None, str]:
    """Parse `Label <target>` or `target` inside an RST role."""
    m = re.match(r"^(.+?)\s*<([^<>]+)>\s*$", body.strip(), flags=re.DOTALL)
    if m:
        label = " ".join(m.group(1).split())
        target = " ".join(m.group(2).split())
        return label, target
    return None, " ".join(body.split())


def convert_inline_rst(
    text: str,
    ctx: LinkContext,
    ext_targets: dict[str, str] | None = None,
    *,
    mdx_safe: bool = True,
) -> str:
    """Convert RST inline markup (roles, literals, links, math, emphasis) to Markdown."""
    ext_targets = ext_targets or {}

    # Protect inline code spans ``...`` first
    code_placeholders: list[str] = []

    def _stash_code(m: re.Match[str]) -> str:
        val = m.group(1)
        idx = len(code_placeholders)
        # Use double backticks if content contains a backtick
        if "`" in val:
            code_placeholders.append(f"`` {val} ``")
        else:
            code_placeholders.append(f"`{val}`")
        return f"\x00CODE{idx}\x00"

    text = re.sub(r"``(.+?)``", _stash_code, text, flags=re.DOTALL)

    # Protect inline math :math:`...`
    math_placeholders: list[str] = []

    def _stash_math(m: re.Match[str]) -> str:
        expr = m.group(1).strip()
        idx = len(math_placeholders)
        math_placeholders.append(f"${expr}$")
        return f"\x00MATH{idx}\x00"

    text = re.sub(r":math:`([^`]+)`", _stash_math, text, flags=re.DOTALL)

    # Handle RST roles :role:`body` — stash results so later regexes never double-wrap them
    role_placeholders: list[str] = []
    role_pattern = re.compile(r":([a-zA-Z0-9_:-]+):`([^`]+)`", flags=re.DOTALL)

    def _stash_role(rendered: str) -> str:
        idx = len(role_placeholders)
        role_placeholders.append(rendered)
        return f"\x00ROLE{idx}\x00"

    def _replace_role(m: re.Match[str]) -> str:
        role = m.group(1).lower()
        body = m.group(2)
        explicit_label, target = _parse_role_target(body)

        if role == "rcraw":
            return _stash_role(ctx.resolve_rc(target, with_default=False))
        if role == "rc":
            return _stash_role(ctx.resolve_rc(target, with_default=True))
        if role == "doc":
            url = ctx.resolve_doc(target)
            label = explicit_label or target.split("/")[-1].replace("_", " ").title()
            return _stash_role(f"[{label}]({url})")
        if role == "ref":
            url, fallback = ctx.resolve_ref(target)
            label = explicit_label or fallback.replace("_", " ")
            return _stash_role(f"[{label}]({url})" if url else f"**{label}**")
        if role in ("pr", "issue"):
            num = target.strip()
            kind = "pull" if role == "pr" else "issues"
            label = explicit_label or f"GH#{num}"
            return _stash_role(
                f"[{label}](https://github.com/ultraplot/ultraplot/{kind}/{num})"
            )
        if role == "commit":
            sha = target.strip()
            label = explicit_label or f"@{sha[:7]}"
            return _stash_role(
                f"[{label}](https://github.com/ultraplot/ultraplot/commit/{sha})"
            )
        if role == "kbd":
            return _stash_role(f"<kbd>{html.escape(target)}</kbd>")
        if role == "mpltype":
            return _stash_role(f"`{target}`")
        if role == "term":
            label = explicit_label or target
            return _stash_role(f"`{label}`")
        if role in (
            "class",
            "meth",
            "func",
            "obj",
            "mod",
            "attr",
            "data",
            "exc",
            "py:class",
            "py:meth",
            "py:func",
            "py:obj",
            "py:mod",
            "py:attr",
            "py:data",
        ):
            url, display = ctx.resolve_py_symbol(target)
            label = explicit_label or display
            if url:
                return _stash_role(f"[`{label}`]({url})")
            return _stash_role(f"`{label}`")

        return _stash_role(f"`{explicit_label or target}`")

    text = role_pattern.sub(_replace_role, text)

    # External inline links: `Label <https://...>`_ or `__` or `Label <ref_>`_
    def _replace_ext_link(m: re.Match[str]) -> str:
        label = " ".join(m.group(1).split())
        target = m.group(2).strip()
        if target.endswith("_"):
            ref_key = target[:-1].lower()
            href = ext_targets.get(ref_key)
            if href:
                return _stash_role(f"[{label}]({href})")
            return label
        return _stash_role(f"[{label}]({target})")

    text = re.sub(
        r"`([^`<>]+?)\s*<([^<>]+)>`__?",
        _replace_ext_link,
        text,
        flags=re.DOTALL,
    )

    # Named link references: `Label`_ or `Label`__
    def _replace_named_ref(m: re.Match[str]) -> str:
        label = " ".join(m.group(1).split())
        href = ext_targets.get(label.lower())
        if href:
            return _stash_role(f"[{label}]({href})")
        return label

    text = re.sub(r"`([^`]+)`__?", _replace_named_ref, text, flags=re.DOTALL)

    # Footnote references `[1]_` -> `<sup>[1]</sup>`
    text = re.sub(
        r"\[(\d+)\]_", lambda m: _stash_role(f"<sup>[{m.group(1)}]</sup>"), text
    )

    # Default role backticks (`symbol` without :role:) -> inline code or symbol link
    def _replace_default_role(m: re.Match[str]) -> str:
        raw = m.group(1).strip()
        if not raw:
            return m.group(0)
        if re.match(r"^[~.]?[A-Za-z_][A-Za-z0-9_.]*$", raw):
            url, display = ctx.resolve_py_symbol(raw)
            if url:
                return _stash_role(f"[`{display}`]({url})")
            return _stash_role(f"`{display}`")
        return _stash_role(f"`{raw}`")

    text = re.sub(r"(?<!`)`([^`\n]+?)`(?!`)", _replace_default_role, text)

    # Unescape RST escaped trailing space/characters like `\ s` -> `s`
    text = re.sub(r"\\(\s+)", "", text)

    # MDX-safe escaping outside code/math/markdown links
    if mdx_safe:
        text = _escape_mdx_inline(text)

    # Restore role, math, and code placeholders
    for idx, val in enumerate(role_placeholders):
        text = text.replace(f"\x00ROLE{idx}\x00", val)
    for idx, val in enumerate(math_placeholders):
        text = text.replace(f"\x00MATH{idx}\x00", val)
    for idx, val in enumerate(code_placeholders):
        text = text.replace(f"\x00CODE{idx}\x00", val)

    return text


def _escape_mdx_inline(text: str) -> str:
    """Escape `{`, `}`, and unknown `<...` outside HTML tags and code spans."""
    # Escape curly braces (MDX interprets them as JS expressions)
    text = text.replace("{", "&#123;").replace("}", "&#125;")

    # Escape `<` unless it begins an allowed HTML tag or closing tag
    def _check_lt(m: re.Match[str]) -> str:
        full = m.group(0)
        tag_m = re.match(r"^</?([a-zA-Z][a-zA-Z0-9-]*)\b", full)
        if tag_m and tag_m.group(1).lower() in ALLOWED_HTML_TAGS:
            return full
        return "&lt;" + full[1:]

    text = re.sub(r"<[^>]*>?", _check_lt, text)
    return text


def _collect_indented_block(
    lines: list[str], start: int, base_indent: int
) -> tuple[list[str], int]:
    """Collect lines indented more than base_indent (preserving internal blank lines)."""
    block: list[str] = []
    i = start
    min_indent: int | None = None
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            block.append("")
            i += 1
            continue
        indent = len(line) - len(line.lstrip(" "))
        if indent <= base_indent:
            break
        if min_indent is None or indent < min_indent:
            min_indent = indent
        block.append(line)
        i += 1

    # Strip trailing empty lines
    while block and not block[-1].strip():
        block.pop()

    if min_indent is None:
        return [], i

    dedented = [ln[min_indent:] if len(ln) >= min_indent else "" for ln in block]
    return dedented, i


def _parse_list_table(
    block_lines: list[str],
    ctx: LinkContext,
    ext_targets: dict[str, str],
    mdx_safe: bool,
) -> str:
    """Convert RST `.. list-table::` block to a GFM Markdown table."""
    header_rows = 0
    rows: list[list[str]] = []
    cur_row: list[str] | None = None
    cur_cell: list[str] = []

    i = 0
    while i < len(block_lines):
        line = block_lines[i]
        stripped = line.strip()
        if stripped.startswith(":header-rows:"):
            try:
                header_rows = int(stripped.split(":", 2)[2].strip())
            except ValueError:
                header_rows = 1
            i += 1
            continue
        if re.match(r"^:[a-zA-Z0-9_-]+:(?:\s|$)", stripped):
            i += 1
            continue

        if re.match(r"^\*\s+-\s*", stripped):
            if cur_row is not None:
                cur_row.append(" ".join(cur_cell).strip())
                rows.append(cur_row)
            cur_row = []
            cur_cell = [re.sub(r"^\*\s+-\s*", "", stripped)]
            i += 1
            continue

        if re.match(r"^-\s+", stripped) and cur_row is not None:
            cur_row.append(" ".join(cur_cell).strip())
            cur_cell = [re.sub(r"^-\s+", "", stripped)]
            i += 1
            continue

        if cur_row is not None and stripped:
            cur_cell.append(stripped)
        i += 1

    if cur_row is not None:
        cur_row.append(" ".join(cur_cell).strip())
        rows.append(cur_row)

    if not rows:
        return ""

    ncols = max(len(r) for r in rows)
    norm_rows = [
        [
            convert_inline_rst(cell, ctx, ext_targets, mdx_safe=mdx_safe).replace(
                "|", "\\|"
            )
            for cell in (r + [""] * (ncols - len(r)))
        ]
        for r in rows
    ]

    out: list[str] = []
    if header_rows >= 1:
        out.append("| " + " | ".join(norm_rows[0]) + " |")
        out.append("| " + " | ".join(["---"] * ncols) + " |")
        body_rows = norm_rows[1:]
    else:
        out.append("| " + " | ".join([""] * ncols) + " |")
        out.append("| " + " | ".join(["---"] * ncols) + " |")
        body_rows = norm_rows

    for r in body_rows:
        out.append("| " + " | ".join(r) + " |")
    return "\n".join(out)


def _is_simple_table_border(line: str) -> bool:
    s = line.strip()
    if not s or "=" not in s:
        return False
    return bool(re.match(r"^={2,}(?:\s+={2,})+$", s))


def _parse_simple_table(
    lines: list[str],
    start: int,
    ctx: LinkContext,
    ext_targets: dict[str, str],
    mdx_safe: bool,
) -> tuple[str, int]:
    """Convert RST simple table (=== ===) to a GFM Markdown table."""
    border = lines[start]
    col_spans = [(m.start(), m.end()) for m in re.finditer(r"=+", border)]

    i = start + 1
    header_cells = [""] * len(col_spans)
    body_rows: list[list[str]] = []
    in_header = True

    while i < len(lines):
        line = lines[i]
        if _is_simple_table_border(line):
            if in_header:
                in_header = False
                i += 1
                continue
            else:
                i += 1
                break
        if not line.strip():
            i += 1
            continue

        # Prefer splitting by runs of 2+ spaces when cell text overflows column borders
        parts = re.split(r" {2,}", line.strip())
        if len(parts) == len(col_spans):
            row_vals = parts
        else:
            row_vals = []
            for idx, (s_pos, e_pos) in enumerate(col_spans):
                if idx == len(col_spans) - 1:
                    cell = line[s_pos:].strip() if s_pos < len(line) else ""
                else:
                    cell = line[s_pos:e_pos].strip() if s_pos < len(line) else ""
                row_vals.append(cell)

        if in_header:
            header_cells = [
                (a + " " + b).strip() for a, b in zip(header_cells, row_vals)
            ]
        else:
            body_rows.append(row_vals)
        i += 1

    def _fmt(val: str) -> str:
        return convert_inline_rst(val, ctx, ext_targets, mdx_safe=mdx_safe).replace(
            "|", "\\|"
        )

    out = [
        "| " + " | ".join(_fmt(c) for c in header_cells) + " |",
        "| " + " | ".join(["---"] * len(col_spans)) + " |",
    ]
    for r in body_rows:
        out.append("| " + " | ".join(_fmt(c) for c in r) + " |")
    return "\n".join(out), i


_EXT_TARGET_RE = re.compile(r"^\.\.\s+_(?:`([^`]+)`|([^:]+)):\s+(https?://\S+)\s*$")
_INDENTED_EXT_TARGET_RE = re.compile(
    r"^\s*\.\.\s+_(?:`([^`]+)`|([^:]+)):\s+(https?://\S+)\s*$"
)


def extract_rst_ext_targets(text: str) -> dict[str, str]:
    """Collect RST external hyperlink targets (``.. _name: https://...``)."""
    targets: dict[str, str] = {}
    for line in text.splitlines():
        m = _INDENTED_EXT_TARGET_RE.match(line)
        if m:
            key = (m.group(1) or m.group(2)).strip().lower()
            targets[key] = m.group(3).strip()
    return targets


def rst_to_markdown(
    text: str,
    ctx: LinkContext,
    *,
    ext_targets: dict[str, str] | None = None,
    mdx_safe: bool = True,
    demote_h1: bool = False,
    strip_title: bool = False,
    heading_levels: dict[tuple[str, bool], int] | None = None,
) -> tuple[str, str | None]:
    """Convert a full RST document or cell into Markdown.

    Returns ``(markdown_text, extracted_title)``.
    """
    lines = text.splitlines()

    # First pass: collect external hyperlink targets `.. _name: https://...`
    ext_targets = dict(ext_targets or {})
    cleaned_lines: list[str] = []
    for line in lines:
        m = _EXT_TARGET_RE.match(line)
        if m:
            key = (m.group(1) or m.group(2)).strip().lower()
            ext_targets[key] = m.group(3).strip()
            continue
        cleaned_lines.append(line)

    lines = cleaned_lines
    out: list[str] = []
    if heading_levels is None:
        heading_levels = {}
    extracted_title: str | None = None
    pending_anchors: list[str] = []
    footnotes: list[tuple[str, str]] = []

    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # Blank line
        if not stripped:
            out.append("")
            i += 1
            continue

        # RST anchor label `.. _anchor_name:`
        anchor_m = re.match(r"^\s*\.\.\s+_([A-Za-z0-9_.\- ]+):\s*$", line)
        if anchor_m:
            pending_anchors.append(anchor_m.group(1).strip())
            i += 1
            continue

        # RST footnote definition `.. [1] ...`
        fn_m = re.match(r"^\.\.\s+\[(\d+)\]\s+(.*)$", line)
        if fn_m:
            fn_num = fn_m.group(1)
            fn_lines = [fn_m.group(2)]
            block, next_i = _collect_indented_block(lines, i + 1, 0)
            fn_lines.extend(block)
            footnotes.append(
                (
                    fn_num,
                    convert_inline_rst(
                        " ".join(fn_lines), ctx, ext_targets, mdx_safe=mdx_safe
                    ),
                )
            )
            i = next_i
            continue

        # RST comment block (`..` alone or `.. comment`)
        if stripped == ".." or (
            line.startswith(".. ")
            and not re.match(r"^\.\.\s+[a-zA-Z0-9_-]+::", line)
            and not line.startswith(".. _")
            and not line.startswith(".. [")
        ):
            _, next_i = _collect_indented_block(lines, i + 1, 0)
            i = next_i
            continue

        # RST directives `.. directive:: arg`
        dir_m = re.match(r"^(\s*)\.\.\s+([a-zA-Z0-9_-]+)::\s*(.*)$", line)
        if dir_m:
            base_indent = len(dir_m.group(1))
            directive = dir_m.group(2).lower()
            arg = dir_m.group(3).strip()
            block, next_i = _collect_indented_block(lines, i + 1, base_indent)

            if directive in (
                "notoc",
                "toctree",
                "automodule",
                "automodsumm",
                "rst-class",
            ):
                i = next_i
                continue

            if directive in ("code", "code-block"):
                lang = arg.split()[0] if arg else "python"
                if lang in ("ipython", "ipython3", "pycon"):
                    lang = "python"
                # Drop directive options like :caption: or :linenos:
                code_lines = []
                in_opts = True
                for bl in block:
                    if in_opts and re.match(r"^:[a-zA-Z0-9_-]+:(?:\s|$)", bl):
                        continue
                    if in_opts and not bl.strip():
                        in_opts = False
                        continue
                    in_opts = False
                    code_lines.append(bl)
                out.append(f"```{lang}")
                out.extend(code_lines)
                out.append("```")
                out.append("")
                i = next_i
                continue

            if directive in (
                "note",
                "warning",
                "important",
                "tip",
                "hint",
                "caution",
                "admonition",
            ):
                kind = "tip" if directive in ("admonition", "hint") else directive
                title = (
                    arg if directive == "admonition" and arg else directive.capitalize()
                )
                body_lines = []
                for bl in block:
                    if bl.startswith(":class:"):
                        cls_val = bl.split(":", 2)[2].strip().lower()
                        if cls_val in (
                            "note",
                            "warning",
                            "important",
                            "tip",
                            "caution",
                        ):
                            kind = cls_val
                        continue
                    body_lines.append(bl)
                body_md, _ = rst_to_markdown(
                    "\n".join(body_lines),
                    ctx,
                    ext_targets=ext_targets,
                    mdx_safe=mdx_safe,
                )
                out.append(f'<aside class="uplt-callout uplt-callout-{kind}">')
                out.append(f'<p class="uplt-callout-title">{html.escape(title)}</p>')
                out.append("")
                out.append(body_md.strip())
                out.append("")
                out.append("</aside>")
                out.append("")
                i = next_i
                continue

            if directive in ("deprecated", "versionadded", "versionchanged"):
                kind = "warning" if directive == "deprecated" else "note"
                title_map = {
                    "deprecated": (
                        f"Deprecated since version {arg}" if arg else "Deprecated"
                    ),
                    "versionadded": f"New in version {arg}" if arg else "New",
                    "versionchanged": f"Changed in version {arg}" if arg else "Changed",
                }
                body_md, _ = (
                    rst_to_markdown(
                        "\n".join(block),
                        ctx,
                        ext_targets=ext_targets,
                        mdx_safe=mdx_safe,
                    )
                    if block
                    else ("", None)
                )
                out.append(f'<aside class="uplt-callout uplt-callout-{kind}">')
                out.append(
                    f'<p class="uplt-callout-title">{html.escape(title_map[directive])}</p>'
                )
                if body_md.strip():
                    out.append("")
                    out.append(body_md.strip())
                out.append("")
                out.append("</aside>")
                out.append("")
                i = next_i
                continue

            if directive == "list-table":
                if pending_anchors:
                    for anc in pending_anchors:
                        out.append(f'<span id="{html.escape(anc)}"></span>')
                    out.append("")
                    pending_anchors.clear()
                table_md = _parse_list_table(block, ctx, ext_targets, mdx_safe)
                if table_md:
                    out.append(table_md)
                    out.append("")
                i = next_i
                continue

            if directive == "rubric":
                title_md = convert_inline_rst(arg, ctx, ext_targets, mdx_safe=mdx_safe)
                out.append(f"#### {title_md}")
                out.append("")
                i = next_i
                continue

            if directive == "image":
                clean_src = arg.lstrip("/")
                if clean_src.startswith("_static/"):
                    fname = clean_src.removeprefix("_static/")
                    if (
                        Path(__file__).resolve().parent.parent
                        / "public"
                        / "images"
                        / fname
                    ).is_file():
                        src = f"/images/{fname}"
                    else:
                        src = f"https://matplotlib.org/stable/{clean_src}"
                else:
                    src = arg
                out.append(f"![{Path(clean_src).stem}]({src})")
                out.append("")
                i = next_i
                continue

            if directive == "raw" and arg == "html":
                if not mdx_safe:
                    out.extend(block)
                    out.append("")
                i = next_i
                continue

            if directive == "math":
                math_body = "\n".join(block).strip() or arg
                out.append("$$")
                out.append(math_body)
                out.append("$$")
                out.append("")
                i = next_i
                continue

            i = next_i
            continue

        # RST Simple Table
        if _is_simple_table_border(line):
            if pending_anchors:
                for anc in pending_anchors:
                    out.append(f'<span id="{html.escape(anc)}"></span>')
                out.append("")
                pending_anchors.clear()
            table_md, next_i = _parse_simple_table(lines, i, ctx, ext_targets, mdx_safe)
            out.append(table_md)
            out.append("")
            i = next_i
            continue

        # Overline + Title + Underline heading
        if (
            _is_heading_underline(stripped, 3)
            and i + 2 < len(lines)
            and lines[i + 1].strip()
            and _is_heading_underline(lines[i + 2].strip(), len(lines[i + 1].strip()))
        ):
            char = stripped[0]
            key = (char, True)
            if key not in heading_levels:
                heading_levels[key] = len(heading_levels) + 1
            level = heading_levels[key]
            raw_title = lines[i + 1].strip()
            title_md = convert_inline_rst(
                raw_title, ctx, ext_targets, mdx_safe=mdx_safe
            )
            if extracted_title is None and level == 1:
                extracted_title = raw_title
                if strip_title:
                    pending_anchors.clear()
                    i += 3
                    continue
            actual_level = min(6, level + (1 if demote_h1 else 0))
            if pending_anchors:
                for anc in pending_anchors:
                    out.append(f'<span id="{html.escape(anc)}"></span>')
                pending_anchors.clear()
            out.append(f"{'#' * actual_level} {title_md}")
            out.append("")
            i += 3
            continue

        # Title + Underline heading
        if (
            not line.startswith(" ")
            and i + 1 < len(lines)
            and _is_heading_underline(lines[i + 1].strip(), len(stripped))
        ):
            char = lines[i + 1].strip()[0]
            key = (char, False)
            if key not in heading_levels:
                heading_levels[key] = len(heading_levels) + 1
            level = heading_levels[key]
            raw_title = stripped
            title_md = convert_inline_rst(
                raw_title, ctx, ext_targets, mdx_safe=mdx_safe
            )
            if extracted_title is None and level == 1:
                extracted_title = raw_title
                if strip_title:
                    pending_anchors.clear()
                    i += 2
                    continue
            actual_level = min(6, level + (1 if demote_h1 else 0))
            if pending_anchors:
                for anc in pending_anchors:
                    out.append(f'<span id="{html.escape(anc)}"></span>')
                pending_anchors.clear()
            out.append(f"{'#' * actual_level} {title_md}")
            out.append("")
            i += 2
            continue

        # Emit any pending anchors before paragraph/list
        if pending_anchors:
            for anc in pending_anchors:
                out.append(f'<span id="{html.escape(anc)}"></span>')
            out.append("")
            pending_anchors.clear()

        # RST literal block suffix `::` on a paragraph
        if stripped.endswith("::") and not stripped.startswith(".."):
            para_text = stripped[:-1] if stripped != "::" else ""
            if para_text.endswith(":"):
                para_text = para_text[:-1] + ":"
            if para_text:
                out.append(
                    convert_inline_rst(para_text, ctx, ext_targets, mdx_safe=mdx_safe)
                )
                out.append("")
            block, next_i = _collect_indented_block(lines, i + 1, 0)
            if block:
                out.append("```python")
                out.extend(block)
                out.append("```")
                out.append("")
            i = next_i
            continue

        # Convert RST numbered lists `#. ` -> `1. `
        if re.match(r"^\s*#\.\s+", line):
            line = re.sub(r"^(\s*)#\.\s+", r"\g<1>1. ", line)

        # Collect multi-line paragraph or list item cleanly
        if re.match(r"^(\s*)([-*+]|\d+\.)\s+", line):
            list_lines = [line]
            i += 1
            while i < len(lines):
                nxt = lines[i]
                if not nxt.strip():
                    break
                if re.match(r"^(\s*)([-*+]|\d+\.|#\.)\s+", nxt) or nxt.startswith(".."):
                    break
                if nxt.startswith(" "):
                    list_lines.append(nxt.strip())
                    i += 1
                else:
                    break
            joined = list_lines[0] + (
                " " + " ".join(list_lines[1:]) if len(list_lines) > 1 else ""
            )
            m_prefix = re.match(r"^(\s*(?:[-*+]|\d+\.)\s+)(.*)$", joined)
            if m_prefix:
                prefix, body = m_prefix.group(1), m_prefix.group(2)
                out.append(
                    prefix
                    + convert_inline_rst(body, ctx, ext_targets, mdx_safe=mdx_safe)
                )
            else:
                out.append(
                    convert_inline_rst(joined, ctx, ext_targets, mdx_safe=mdx_safe)
                )
            continue

        # Regular paragraph: join wrapped lines until blank/heading/directive/list
        para = [line.strip()]
        i += 1
        while i < len(lines):
            nxt = lines[i]
            ns = nxt.strip()
            if not ns:
                break
            if ns.startswith("..") or _is_simple_table_border(nxt):
                break
            if re.match(r"^(\s*)([-*+]|\d+\.|#\.)\s+", nxt):
                break
            if i + 1 < len(lines) and _is_heading_underline(
                lines[i + 1].strip(), len(ns)
            ):
                break
            if _is_heading_underline(ns, 3):
                break
            para.append(ns)
            i += 1
        joined_para = " ".join(para)
        if joined_para.endswith("::"):
            trimmed = joined_para[:-1]
            out.append(convert_inline_rst(trimmed, ctx, ext_targets, mdx_safe=mdx_safe))
            out.append("")
            block, next_i = _collect_indented_block(lines, i, 0)
            if block:
                out.append("```python")
                out.extend(block)
                out.append("```")
                out.append("")
            i = next_i
        else:
            out.append(
                convert_inline_rst(joined_para, ctx, ext_targets, mdx_safe=mdx_safe)
            )

    if footnotes:
        out.append("")
        out.append("---")
        out.append("")
        for num, body in footnotes:
            out.append(f"<sup>[{num}]</sup> {body}")
            out.append("")

    result = "\n".join(out)
    result = re.sub(r"\n{3,}", "\n\n", result).strip() + "\n"
    return result, extracted_title
