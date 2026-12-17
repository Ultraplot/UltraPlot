"""Generate non-notebook dynamic data and prose pages for UltraPlot's Astro docs.

Covers:
1. ``rc_settings.json`` + downloadable ``ultraplotrc`` from ``ultraplot.config.rc``
2. ``plot_types.json`` + thumbnails from ``tools/cheatsheet/docs_index.py``
3. ``cheatsheets.json`` + decoded draw.io XMLs from ``tools/cheatsheet/ultraplot_cheatsheet.drawio``
4. ``aliases.json`` (with canonical persistent source ``src/data/aliases_source.json``)
5. ``why_comparisons.json`` + executed Matplotlib vs UltraPlot side-by-side SVGs/PNGs
6. ``whats_new.json`` (online GitHub releases fetch + offline seed fallback)
7. Static prose pages converted to native Markdown in ``docs/src/content/docs/``
"""

from __future__ import annotations

import base64
import concurrent.futures
import contextlib
import hashlib
import io
import json
import re
import shutil
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path
from typing import Any

from env_setup import (
    CACHE_DIR,
    CONTENT_DOCS_DIR,
    DATA_DIR,
    DOCS_DIR,
    GENERATED_DATA_DIR,
    GENERATED_PUBLIC_DIR,
    GITHUB_BLOB_BASE,
    PUBLIC_DIR,
    REPO_ROOT,
    configure_transparent_plotting,
    ensure_dirs,
    ensure_writable_config_env,
    resolve_jobs,
)
from rst_to_md import (
    LinkContext,
    collect_rst_anchors,
    convert_inline_rst,
    rst_to_markdown,
)

CHEATSHEET_PAGES: list[dict[str, str]] = [
    {
        "id": "overview",
        "title": "General Overview",
        "page": "UltraPlot cheatsheet",
        "png": "ultraplot_cheatsheet.png",
        "description": "Bird's-eye overview of UltraPlot's figure, layout, formatting, and plotting model.",
    },
    {
        "id": "recipes",
        "title": "Everyday Recipes",
        "page": "UltraPlot code recipes",
        "png": "ultraplot_cheatsheet-code.png",
        "description": "Runnable Python recipes paired with their rendered multi-panel results.",
    },
    {
        "id": "quick-reference",
        "title": "Quick Reference",
        "page": "UltraPlot quick reference",
        "png": "ultraplot_cheatsheet-reference.png",
        "description": "Five-column reference covering figure anatomy, scales, locators, formatters, guides, and units.",
    },
    {
        "id": "beginners",
        "title": "Beginners",
        "page": "Beginner · start here",
        "png": "ultraplot_cheatsheet-beginner.png",
        "description": "Core concepts and six everyday tasks for starting smoothly from Matplotlib.",
    },
    {
        "id": "intermediate",
        "title": "Intermediate",
        "page": "Intermediate · layout & guides",
        "png": "ultraplot_cheatsheet-intermediate.png",
        "description": "Multi-panel grids, shared axes, outer legends, and figure-level colorbars.",
    },
    {
        "id": "expert",
        "title": "Expert",
        "page": "Advanced · specialist tools",
        "png": "ultraplot_cheatsheet-advanced.png",
        "description": "Specialized distributions, flows, polar and diagnostic plots, path annotations, and fine-grained tuning.",
    },
]

ALIAS_API_TARGETS: dict[str, str] = {
    "figure.init": "/api/ultraplot.figure.Figure",
    "figure.format": "/api/ultraplot.figure.Figure#format",
    "axes.format": "/api/ultraplot.axes.Axes#format",
    "cartesian.format": "/api/ultraplot.axes.CartesianAxes#format",
    "geo.format": "/api/ultraplot.axes.GeoAxes#format",
    "polar.format": "/api/ultraplot.axes.PolarAxes#format",
    "taylor.format": "/api/ultraplot.axes.TaylorAxes#format",
    "colorbar": "/api/ultraplot.axes.Axes#colorbar",
    "legend": "/api/ultraplot.axes.Axes#legend",
    "gridspec": "/api/ultraplot.gridspec.GridSpec",
    "subplot": "/api/ultraplot.ui.subplots",
    "inset": "/api/ultraplot.axes.Axes#inset",
    "cycle": "/api/ultraplot.constructor.Cycle",
    "projection": "/api/ultraplot.constructor.Proj",
    "scale.log": "/api/ultraplot.scale.LogScale",
    "scale.symlog": "/api/ultraplot.scale.SymmetricalLogScale",
    "plot.labels": "/api/ultraplot.axes.PlotAxes",
    "plot.text": "/api/ultraplot.axes.Axes#text",
    "plot.contour_labels": "/api/ultraplot.axes.PlotAxes#contour",
    "plot.error_bars": "/api/ultraplot.axes.PlotAxes#plot",
    "plot.error_shading": "/api/ultraplot.axes.PlotAxes#plot",
    "plot.colormap": "/api/ultraplot.axes.PlotAxes#contour",
    "plot.levels": "/api/ultraplot.axes.PlotAxes#contour",
    "plot.stacked": "/api/ultraplot.axes.PlotAxes#bar",
    "plot.statistics": "/api/ultraplot.axes.PlotAxes#boxplot",
    "plot.boxplot": "/api/ultraplot.axes.PlotAxes#boxplot",
    "plot.violinplot": "/api/ultraplot.axes.PlotAxes#violinplot",
    "plot.hist": "/api/ultraplot.axes.PlotAxes#hist",
    "plot.pie": "/api/ultraplot.axes.PlotAxes#pie",
    "style.rgba": "/api#colors",
    "style.hsla": "/api#colors",
    "style.patch": "/api/ultraplot.axes.PlotAxes#bar",
    "style.line": "/api/ultraplot.axes.PlotAxes#plot",
    "style.collection": "/api/ultraplot.axes.PlotAxes#scatter",
    "style.text": "/api/ultraplot.axes.Axes#text",
    "rc (dotless)": "/api/ultraplot.config.Configurator",
}

PROSE_MIGRATION_SPECS: list[dict[str, Any]] = [
    {
        "slug": "install",
        "rst_path": REPO_ROOT / "INSTALL.rst",
        "title": "Installation",
        "section": "Getting started",
        "order": 5,
        "description": "Install UltraPlot via pip, conda-forge, or from source, including optional dependencies.",
    },
    {
        "slug": "mcp",
        "rst_path": DOCS_DIR / "mcp.rst",
        "title": "MCP server",
        "section": "Getting started",
        "order": 8,
        "description": "Connect AI coding assistants to UltraPlot's docs, live Python API, and source via MCP.",
    },
    {
        "slug": "usage",
        "rst_path": DOCS_DIR / "usage.rst",
        "title": "Using UltraPlot",
        "section": "Getting started",
        "order": 25,
        "description": "Core mental model, figure and axes classes, format(), constructors, and data-aware workflows.",
    },
    {
        "slug": "keyword-aliases",
        "rst_path": DOCS_DIR / "keyword_aliases.rst",
        "title": "Keyword vocabulary",
        "section": "Reference",
        "order": 210,
        "description": "Canonical keyword spellings recommended across UltraPlot guides and recipes.",
    },
    {
        "slug": "lazy-loading",
        "rst_path": DOCS_DIR / "lazy_loading.rst",
        "title": "Lazy loading",
        "section": "Reference",
        "order": 220,
        "description": "How UltraPlot defers submodule imports for fast startup and how to add new modules.",
    },
    {
        "slug": "external-links",
        "rst_path": DOCS_DIR / "external-links.rst",
        "title": "External links",
        "section": "Reference",
        "order": 230,
        "description": "Related scientific Python packages, colormap libraries, and palette design tools.",
    },
    {
        "slug": "faq",
        "rst_path": DOCS_DIR / "faq.rst",
        "title": "Frequently asked questions",
        "section": "Reference",
        "order": 240,
        "description": "How UltraPlot compares to Seaborn/Matplotlib, design philosophy, and inline figure scaling.",
    },
    {
        "slug": "contributing",
        "rst_path": DOCS_DIR / "contributing.rst",
        "title": "Contributing",
        "section": "Reference",
        "order": 250,
        "description": "Guidelines for bug reports, feature requests, tests, documentation, and pull requests.",
    },
    {
        "slug": "about",
        "rst_path": DOCS_DIR / "about.rst",
        "title": "About UltraPlot",
        "section": "Reference",
        "order": 260,
        "description": "History of UltraPlot, its ProPlot lineage, and acknowledgements.",
    },
]


def collect_prose_anchors() -> dict[str, str]:
    """Scan prose Markdown pages, ``why_source.json``, and any legacy RST sources for anchors."""
    anchors: dict[str, str] = {
        "ug_config": "/configuration",
        "ug_rctable": "/configuration#rc-table",
        "ug_ultraplotrc": "/configuration#the-ultraplotrc-file",
        "ug_rcUltraPlot": "/configuration#ultraplot-settings",
        "rc_UltraPlot": "/configuration#ultraplot-settings",
        "ug_rcmeta": "/configuration#meta-settings",
        "ug_rcmatplotlib": "/configuration#matplotlib-settings",
        "font_table": "/configuration#relative-font-size-table",
        "why": "/why",
        "why_less_typing": "/why#why_less_typing",
        "why_constructor": "/why#why_constructor",
        "why_spacing": "/why#why_spacing",
        "why_redundant": "/why#why_redundant",
        "why_colorbars_legends": "/why#why_colorbars_legends",
        "why_plotting": "/why#why_plotting",
        "why_cartopy_basemap": "/why#why_cartopy_basemap",
        "why_xarray_pandas": "/why#why_xarray_pandas",
        "why_aesthetics": "/why#why_aesthetics",
        "why_colormaps_cycles": "/why#why_colormaps_cycles",
        "why_norm": "/why#why_norm",
        "why_rc": "/why#why_rc",
        "why_dotUltraPlot": "/why#why_dotUltraPlot",
        "plot_types": "/plot-types",
        "whats_new": "/whats-new",
        "api": "/api",
    }
    # Scan migrated native Markdown pages for explicit `<span id="..."></span>` anchors
    for md_path in sorted(CONTENT_DOCS_DIR.glob("*.md")):
        slug = md_path.stem
        if slug in ("configuration-intro", "configuration-rcfile"):
            page_url = "/configuration"
        else:
            page_url = f"/{slug}"
        md_text = md_path.read_text(encoding="utf-8")
        for m in re.finditer(r'<span\s+id="([^"]+)"\s*></span>', md_text):
            label = m.group(1).strip()
            anchors[label] = f"{page_url}#{label}"
            anchors[label.lower()] = f"{page_url}#{label}"

    # Scan structured why_source.json section anchors
    why_source = DATA_DIR / "why_source.json"
    if why_source.is_file():
        for sec in json.loads(why_source.read_text(encoding="utf-8")):
            anc = sec.get("anchor", "").strip()
            if not anc:
                continue
            target = "/why" if sec.get("title") == "__intro__" else f"/why#{anc}"
            anchors[anc] = target
            anchors[anc.lower()] = target

    for spec in PROSE_MIGRATION_SPECS:
        rst_path: Path = spec["rst_path"]
        if rst_path.is_file():
            anchors.update(
                collect_rst_anchors(
                    rst_path.read_text(encoding="utf-8"), f"/{spec['slug']}"
                )
            )
    cfg_rst = DOCS_DIR / "configuration.rst"
    if cfg_rst.is_file():
        anchors.update(
            collect_rst_anchors(cfg_rst.read_text(encoding="utf-8"), "/configuration")
        )
    why_rst = DOCS_DIR / "why.rst"
    if why_rst.is_file():
        anchors.update(collect_rst_anchors(why_rst.read_text(encoding="utf-8"), "/why"))
    return anchors


def build_rc_settings(ctx: LinkContext) -> dict[str, Any]:
    """Extract all UltraPlot rc settings and sample ``ultraplotrc`` from live code."""
    ensure_writable_config_env()
    ensure_dirs()

    from ultraplot.config import rc
    from ultraplot.internals import rcsetup

    rc_file_path = PUBLIC_DIR / "downloads" / "ultraplotrc"
    rc._save_yaml(str(rc_file_path))
    ultraplotrc_text = rc_file_path.read_text(encoding="utf-8")

    entries: list[dict[str, Any]] = []
    categories: dict[str, int] = {}

    for key, (
        default_val,
        _validator,
        description,
    ) in rcsetup._rc_ultraplot_table.items():
        cat = key.split(".")[0] if "." in key else "general"
        categories[cat] = categories.get(cat, 0) + 1
        cleaned_desc = re.sub(
            r"\.\.\s+deprecated::\s*([0-9][^\s]*)\s*",
            r"*Deprecated since version \1:* ",
            description,
        )
        desc_md = convert_inline_rst(cleaned_desc, ctx, mdx_safe=False)
        anchor = "rc-" + re.sub(r"[^a-z0-9]+", "-", key.lower()).strip("-")
        entries.append(
            {
                "key": key,
                "category": cat,
                "default": repr(default_val),
                "description": desc_md,
                "anchor": anchor,
            }
        )

    payload = {
        "total": len(entries),
        "categories": [{"name": k, "count": v} for k, v in sorted(categories.items())],
        "entries": entries,
        "ultraplotrc": ultraplotrc_text,
    }
    (GENERATED_DATA_DIR / "rc_settings.json").write_text(
        json.dumps(payload, indent=2),
        encoding="utf-8",
    )
    print(f"[rc] Exported {len(entries)} rc settings and ultraplotrc sample")
    return payload


FILLED_ICON_PREFIXES = (
    "contourf",
    "heatmap",
    "imshow",
    "matshow",
    "pcolor",
    "pcolormesh",
    "tricontourf",
    "tripcolor",
)


def _write_transparent_dark_icon(
    src_path: Path, dest: Path, *, flood_only: bool
) -> None:
    """Convert an opaque white-canvas plot icon into a transparent dark-surface PNG.

    - Un-mattes white background pixels to true alpha=0 with clean anti-aliased fringe
      unpremultiplication so icons sit directly on dark mineral-slate surfaces.
    - Lifts ONLY neutral dark-ink strokes (black/gray whiskers, spines, arrows,
      dendrograms) to light ink while leaving all colored strokes and colormaps untouched.
    """
    from collections import deque

    import matplotlib.image as mpimg
    import numpy as np

    raw = mpimg.imread(str(src_path))
    arr = raw.astype(np.float32)
    if arr.max() > 1.0:
        arr /= 255.0
    if arr.shape[-1] == 3:
        arr = np.concatenate(
            [arr, np.ones((*arr.shape[:2], 1), dtype=np.float32)], axis=-1
        )

    h, w, _ = arr.shape
    rgb = arr[..., :3].copy()
    alpha = arr[..., 3].copy()

    white_dist = np.max(1.0 - rgb, axis=-1)
    is_near_white = white_dist < 0.04

    # Flood-fill from border to identify exterior white canvas
    bg_mask = np.zeros((h, w), dtype=bool)
    q: deque[tuple[int, int]] = deque()
    for x in range(w):
        for y in (0, h - 1):
            if is_near_white[y, x] and not bg_mask[y, x]:
                bg_mask[y, x] = True
                q.append((y, x))
    for y in range(h):
        for x in (0, w - 1):
            if is_near_white[y, x] and not bg_mask[y, x]:
                bg_mask[y, x] = True
                q.append((y, x))
    while q:
        cy, cx = q.popleft()
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            ny, nx = cy + dy, cx + dx
            if (
                0 <= ny < h
                and 0 <= nx < w
                and not bg_mask[ny, nx]
                and is_near_white[ny, nx]
            ):
                bg_mask[ny, nx] = True
                q.append((ny, nx))

    if not flood_only:
        # For line/box/scatter/map/diagram icons, enclosed pure white is also canvas
        bg_mask |= white_dist < 0.02

    # 2-pixel fringe around transparent canvas for smooth anti-aliased un-matting
    dilated = bg_mask.copy()
    for _ in range(2):
        nxt = dilated.copy()
        nxt[1:, :] |= dilated[:-1, :]
        nxt[:-1, :] |= dilated[1:, :]
        nxt[:, 1:] |= dilated[:, :-1]
        nxt[:, :-1] |= dilated[:, 1:]
        dilated = nxt
    fringe = dilated & (~bg_mask)

    out_rgb = rgb.copy()
    out_alpha = alpha.copy()
    out_alpha[bg_mask] = 0.0

    # Unpremultiply anti-aliased fringe against white (1, 1, 1)
    if np.any(fringe):
        f_rgb = out_rgb[fringe]
        # Minimum alpha needed so foreground channel stays >= 0
        f_alpha = np.clip(np.max(1.0 - f_rgb, axis=-1), 0.0, 1.0)
        safe_a = np.where(f_alpha > 1e-3, f_alpha, 1.0)[..., None]
        unmatted = np.clip((f_rgb - (1.0 - safe_a)) / safe_a, 0.0, 1.0)
        unmatted[f_alpha <= 1e-3] = 0.0
        out_rgb[fringe] = unmatted
        out_alpha[fringe] = f_alpha * out_alpha[fringe]

    # Lift neutral dark ink (low chroma, low luminance) -> light ink for dark surfaces
    dark_rgb = out_rgb.copy()
    chroma = np.max(dark_rgb, axis=-1) - np.min(dark_rgb, axis=-1)
    lum = 0.299 * dark_rgb[..., 0] + 0.587 * dark_rgb[..., 1] + 0.114 * dark_rgb[..., 2]
    neutral_dark = (out_alpha > 0.02) & (chroma < 0.12) & (lum < 0.52)
    if np.any(neutral_dark):
        # Smooth inversion of neutral grayscale strokes for crisp dark-canvas contrast
        lifted = np.clip(0.90 - 0.55 * (lum[neutral_dark] / 0.52), 0.55, 0.92)
        dark_rgb[neutral_dark, 0] = lifted
        dark_rgb[neutral_dark, 1] = lifted + 0.01
        dark_rgb[neutral_dark, 2] = np.clip(lifted + 0.03, 0.0, 1.0)

    dark_rgba = np.concatenate([dark_rgb, out_alpha[..., None]], axis=-1)
    dest.parent.mkdir(parents=True, exist_ok=True)
    mpimg.imsave(str(dest), np.clip(dark_rgba, 0.0, 1.0))


MAX_ICON_SVG_BYTES = 800_000

DARK_SVG_EXACT_MAP: dict[str, str] = {
    "#000000": "#e4eee9",
    "#101720": "#e4eee9",
    "#47535f": "#b5c7bf",
    "#7e8c99": "#95aba2",
    "#c9d2dc": "#566e66",
    "#3b638c": "#6ca8dc",
}


def _map_svg_hex_for_dark(match: re.Match[str]) -> str:
    raw = match.group(0).lower()
    if raw in DARK_SVG_EXACT_MAP:
        return DARK_SVG_EXACT_MAP[raw]
    r = int(raw[1:3], 16) / 255.0
    g = int(raw[3:5], 16) / 255.0
    b = int(raw[5:7], 16) / 255.0
    chroma = max(r, g, b) - min(r, g, b)
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    if chroma < 0.14 and lum < 0.52:
        lifted = min(0.92, max(0.58, 0.90 - 0.52 * (lum / 0.52)))
        nr = int(round(lifted * 255))
        ng = int(round(min(1.0, lifted + 0.015) * 255))
        nb = int(round(min(1.0, lifted + 0.025) * 255))
        return f"#{nr:02x}{ng:02x}{nb:02x}"
    return raw


def _write_transparent_dark_svg(src_svg: Path, dest: Path) -> None:
    """Write a transparent dark-surface vector SVG from a Matplotlib cheatsheet SVG."""
    svg = src_svg.read_text(encoding="utf-8")
    # Remove bulky metadata block
    svg = re.sub(r"<metadata>.*?</metadata>\s*", "", svg, flags=re.S)
    # Strip white Figure canvas patch_1
    svg = re.sub(
        r'(<g id="patch_1">.*?)fill:\s*#ffffff(.*?</g>)',
        r"\1fill: none\2",
        svg,
        count=1,
        flags=re.S,
    )
    # Strip pure-white Axes background patch_2 (without touching colored pie/chord patches)
    svg = re.sub(
        r'(<g id="patch_2">\s*<path[^>]*?)style="fill:\s*#ffffff"([^>]*/>\s*</g>)',
        r'\1style="fill: none"\2',
        svg,
        count=1,
        flags=re.S,
    )
    # For 2D density histograms (hist2d, hexbin), make zero-count white bins transparent
    if src_svg.stem in {"hist2d", "hexbin"}:
        svg = re.sub(
            r"fill:\s*#fff(?:fff|efc|df8|cf5)\b", "fill: none", svg, flags=re.I
        )
        svg = re.sub(
            r"stroke:\s*#fff(?:fff|efc|df8|cf5)\b", "stroke: none", svg, flags=re.I
        )

    # Lift dark neutral ink and dark-steel icon stroke for dark mineral-slate surfaces
    dark_svg = re.sub(r"#[0-9a-fA-F]{6}\b", _map_svg_hex_for_dark, svg)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(dark_svg, encoding="utf-8")


def _render_highdpi_transparent_icon(
    name: str,
    svg_cand: Path | None,
    dest: Path,
    *,
    flood_only: bool,
) -> bool:
    """Rasterize a multi-MB map SVG at 640x640 transparent dark-surface PNG."""
    # Fast path: rasterize the existing vector SVG at 640x640 with transparent canvas
    if svg_cand is not None and shutil.which("rsvg-convert"):
        import subprocess
        import tempfile

        try:
            with tempfile.TemporaryDirectory() as td:
                tmp_dark_svg = Path(td) / "dark.svg"
                _write_transparent_dark_svg(svg_cand, tmp_dark_svg)
                dest.parent.mkdir(parents=True, exist_ok=True)
                subprocess.run(
                    [
                        "rsvg-convert",
                        "-w",
                        "640",
                        "-h",
                        "640",
                        "-o",
                        str(dest),
                        str(tmp_dark_svg),
                    ],
                    check=True,
                )
                return True
        except Exception:
            pass

    try:
        import ultraplot as uplt
        from common import ICON_MARGIN, bare, use_style
        from icons import ICONS, SIZE

        if name not in ICONS:
            return False
        draw, proj, _kind, _mpl, _group = ICONS[name]
        use_style(fontsize=5)
        edge = "0.9mm" if proj is not None else "0.6mm"
        fig, ax = uplt.subplots(
            figwidth=SIZE,
            figheight=SIZE,
            proj=proj,
            tight=False,
            left=edge,
            right=edge,
            top=edge,
            bottom=edge,
        )
        draw(ax)
        if proj is None:
            bare(ax, linewidth=0)
            ax.margins(ICON_MARGIN)
        else:
            ax.format(grid=False, labelsize=0, ticklabelsize=0, title="")
        tmp_png = CACHE_DIR / "plot_types" / f"_hidpi_{dest.name}"
        tmp_png.parent.mkdir(parents=True, exist_ok=True)
        fig.save(str(tmp_png), dpi=520, transparent=True)
        uplt.close(fig)
        _write_transparent_dark_icon(tmp_png, dest, flood_only=flood_only)
        return True
    except Exception:
        return False


def build_plot_types(*, execute: bool = True, strict: bool = False) -> dict[str, Any]:
    """Build visual plot-type index directly from ``tools/cheatsheet/docs_index.py``."""
    ensure_writable_config_env()
    ensure_dirs()

    cheatsheet_dir = REPO_ROOT / "tools" / "cheatsheet"
    if str(cheatsheet_dir) not in sys.path:
        sys.path.insert(0, str(cheatsheet_dir))

    import docs_index

    # Verify all targets still exist on PlotAxes
    docs_index.check_targets({docs_index.method_for(name) for name in docs_index.ICONS})

    # Copy icons from tools/cheatsheet/assets/icons or local cache (or render fresh)
    icon_sources = [
        cheatsheet_dir / "assets" / "icons",
        CACHE_DIR / "plot_types",
        DOCS_DIR / "_static" / "plot_types",
    ]
    out_dir = GENERATED_PUBLIC_DIR / "plot_types"
    # Clean stale outputs and legacy dark/ subfolder
    if out_dir.is_dir():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    wanted_stems = {docs_index.slug(name): name for name in docs_index.ICONS}
    have_all = all(
        any(
            (src / f"{stem}.svg").is_file() or (src / f"{stem}.png").is_file()
            for src in icon_sources
        )
        for stem in wanted_stems
    )
    if execute and not have_all:
        try:
            docs_index.ensure_icons()
        except Exception as exc:
            if strict:
                raise RuntimeError(
                    f"Failed to render missing plot-type icons: {exc}"
                ) from exc
            print(f"[plot-types] Warning: could not render missing icons ({exc})")

    copied_svg = 0
    copied_png = 0
    resolved_files: dict[str, str] = {}

    for stem, orig_name in sorted(wanted_stems.items()):
        flood_only = stem.startswith(FILLED_ICON_PREFIXES)
        svg_cand = next(
            (
                src / f"{stem}.svg"
                for src in icon_sources
                if (src / f"{stem}.svg").is_file()
            ),
            None,
        )
        if svg_cand is not None and svg_cand.stat().st_size <= MAX_ICON_SVG_BYTES:
            fn = f"{stem}.svg"
            _write_transparent_dark_svg(svg_cand, out_dir / fn)
            resolved_files[stem] = fn
            copied_svg += 1
            continue

        # Multi-MB map SVG (e.g. proj-robin): rasterize cleanly to 640x640 transparent PNG
        fn = f"{stem}.png"
        if execute and _render_highdpi_transparent_icon(
            orig_name, svg_cand, out_dir / fn, flood_only=flood_only
        ):
            resolved_files[stem] = fn
            copied_png += 1
            continue

        # Fallback to existing PNG source
        png_cand = next(
            (src / fn for src in icon_sources if (src / fn).is_file()), None
        )
        if png_cand is not None:
            _write_transparent_dark_icon(png_cand, out_dir / fn, flood_only=flood_only)
            resolved_files[stem] = fn
            copied_png += 1
        elif not execute:
            # Emit a minimal transparent placeholder SVG so link/asset checks stay green in --no-execute CI mode
            placeholder_fn = f"{stem}.svg"
            (out_dir / placeholder_fn).write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"></svg>\n',
                encoding="utf-8",
            )
            resolved_files[stem] = placeholder_fn

    examples_map = docs_index.gallery_links()
    groups_out: list[dict[str, Any]] = []
    total_entries = 0

    for group_id, heading, blurb in docs_index.GROUPS:
        entries = [
            (name, spec)
            for name, spec in docs_index.ICONS.items()
            if spec[4] == group_id
        ]
        if not entries:
            continue
        cards: list[dict[str, Any]] = []
        for name, _spec in entries:
            method = docs_index.method_for(name)
            stem = docs_index.slug(name)
            icon_file = resolved_files.get(stem, "")
            shown = name.strip()
            keyword_arg = ""
            if "(" in shown and shown.endswith(")"):
                keyword_arg = shown[shown.index("(") + 1 : -1]
            plain = "(" in name or method is None or method != name.strip()

            api_url = (
                f"/api/ultraplot.axes.PlotAxes#{method}"
                if method
                else "/guides/projections"
            )
            gallery_url = examples_map.get(name, "")
            cards.append(
                {
                    "name": name.strip(),
                    "display": keyword_arg or (method if not plain else shown),
                    "method": method or "",
                    "is_variant": plain,
                    "icon": f"/generated/plot_types/{icon_file}" if icon_file else "",
                    "api_url": api_url,
                    "gallery_url": gallery_url,
                }
            )
            total_entries += 1
        groups_out.append(
            {
                "id": group_id,
                "title": heading,
                "description": blurb,
                "items": cards,
            }
        )

    payload = {"total": total_entries, "groups": groups_out}
    (GENERATED_DATA_DIR / "plot_types.json").write_text(
        json.dumps(payload, indent=2),
        encoding="utf-8",
    )
    print(
        f"[plot-types] Built {total_entries} transparent dark-mode plot-type cards across {len(groups_out)} groups "
        f"({copied_svg} vector SVGs, {copied_png} HiDPI PNG)"
    )
    return payload


def _decode_drawio_diagram(diagram: ET.Element) -> str:
    graph = diagram.find("mxGraphModel")
    if graph is not None:
        return ET.tostring(graph, encoding="unicode")
    encoded = (diagram.text or "").strip()
    if not encoded:
        raise ValueError("Draw.io diagram contains no data")
    compressed = base64.b64decode(encoded)
    inflated = zlib.decompress(compressed, -15).decode("utf-8")
    return urllib.parse.unquote(inflated)


def build_cheatsheets() -> dict[str, Any]:
    """Generate fast, self-contained WebP previews + full-resolution sheets for `/cheatsheet`."""
    ensure_dirs()
    from PIL import Image, features

    cheatsheet_dir = REPO_ROOT / "tools" / "cheatsheet"
    bundled_dir = DOCS_DIR / "src" / "assets" / "cheatsheets"
    out_dir = GENERATED_PUBLIC_DIR / "cheatsheets"
    cache_dir = CACHE_DIR / "cheatsheets"
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_dir.mkdir(parents=True, exist_ok=True)

    # Remove legacy multi-MB decoded draw.io XML directory if present
    legacy_drawio_dir = GENERATED_PUBLIC_DIR / "drawio"
    if legacy_drawio_dir.is_dir():
        shutil.rmtree(legacy_drawio_dir, ignore_errors=True)

    has_webp = features.check("webp")
    ext = "webp" if has_webp else "png"
    source_url = f"{GITHUB_BLOB_BASE}/tools/cheatsheet/ultraplot_cheatsheet.drawio"

    pages_out: list[dict[str, Any]] = []
    for spec in CHEATSHEET_PAGES:
        src_img = cheatsheet_dir / spec["png"]
        if not src_img.is_file():
            bundled_webp = bundled_dir / f"{spec['id']}.webp"
            if bundled_webp.is_file():
                src_img = bundled_webp
            else:
                print(f"[cheatsheets] WARNING: {src_img} and {bundled_webp} not found")
                continue

        digest = hashlib.sha256(src_img.read_bytes()).hexdigest()[:12]
        preview_name = f"{spec['id']}-preview.{ext}"
        full_name = f"{spec['id']}-full.{ext}"
        thumb_name = f"{spec['id']}-thumb.{ext}"

        c_preview = cache_dir / f"{spec['id']}-{digest}-preview.{ext}"
        c_full = cache_dir / f"{spec['id']}-{digest}-full.{ext}"
        c_thumb = cache_dir / f"{spec['id']}-{digest}-thumb.{ext}"

        with Image.open(src_img) as im:
            w, h = im.size
            if not (c_preview.is_file() and c_full.is_file() and c_thumb.is_file()):
                rgb = im.convert("RGB")
                # 1. Full resolution (up to 4320px wide) for sharp 250-350% zooming
                if has_webp and src_img.suffix.lower() == ".webp":
                    shutil.copy2(src_img, c_full)
                elif has_webp:
                    rgb.save(c_full, format="WEBP", quality=88, method=4)
                else:
                    rgb.save(c_full, format="PNG", optimize=True)

                # 2. Fast crisp preview (~1800px wide, ~180 KB) for instant first paint
                pw = min(1800, w)
                ph = max(1, round(h * (pw / w)))
                prev_im = rgb.resize((pw, ph), Image.Resampling.LANCZOS)
                if has_webp:
                    prev_im.save(c_preview, format="WEBP", quality=84, method=4)
                else:
                    prev_im.save(c_preview, format="PNG", optimize=True)

                # 3. Tiny strip thumbnail (~480px wide, ~25 KB) for instant sheet switcher
                tw = min(480, w)
                th = max(1, round(h * (tw / w)))
                thumb_im = rgb.resize((tw, th), Image.Resampling.LANCZOS)
                if has_webp:
                    thumb_im.save(c_thumb, format="WEBP", quality=78, method=4)
                else:
                    thumb_im.save(c_thumb, format="PNG", optimize=True)

        shutil.copy2(c_preview, out_dir / preview_name)
        shutil.copy2(c_full, out_dir / full_name)
        shutil.copy2(c_thumb, out_dir / thumb_name)

        pages_out.append(
            {
                "id": spec["id"],
                "title": spec["title"],
                "page": spec["page"],
                "description": spec["description"],
                "width": w,
                "height": h,
                "preview_url": f"/generated/cheatsheets/{preview_name}",
                "full_url": f"/generated/cheatsheets/{full_name}",
                "thumb_url": f"/generated/cheatsheets/{thumb_name}",
                "source_url": source_url,
            }
        )

    payload = {"pages": pages_out}
    (GENERATED_DATA_DIR / "cheatsheets.json").write_text(
        json.dumps(payload, indent=2),
        encoding="utf-8",
    )
    print(
        f"[cheatsheets] Built {len(pages_out)} fast {ext.upper()} cheat sheets (preview + full + thumb)"
    )
    return payload


def _parse_aliases_rst(path: Path) -> list[dict[str, Any]]:
    """Parse the 3 compatibility alias tables from ``docs/aliases.rst``."""
    text = path.read_text(encoding="utf-8")
    sections_meta = [
        (
            "function-keyword-aliases",
            "Function keyword aliases",
            "These mappings apply only in the listed call context.",
        ),
        (
            "artist-property-aliases",
            "Artist property aliases",
            "Matplotlib artist styling shorthands accepted across plotting methods.",
        ),
        (
            "dotless-rc-aliases",
            "Dotless rc aliases",
            "Shorthand configuration keywords equivalent to dotted rc settings.",
        ),
    ]

    lines = text.splitlines()
    results: list[dict[str, Any]] = []
    current_idx = -1
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        for idx, (_sid, heading, _desc) in enumerate(sections_meta):
            if (
                line == heading
                and i + 1 < len(lines)
                and set(lines[i + 1].strip()) == {"-"}
            ):
                current_idx = idx
                results.append(
                    {
                        "id": sections_meta[idx][0],
                        "title": heading,
                        "description": sections_meta[idx][2],
                        "rows": [],
                    }
                )
                i += 2
                break
        else:
            # Parse RST simple 3-column table (`=== === ===`)
            if current_idx >= 0 and re.match(r"^={3,}\s+={3,}\s+={3,}$", line):
                spans = [(m.start(), m.end()) for m in re.finditer(r"=+", lines[i])]
                i += 1
                # Skip header row and second border
                while i < len(lines) and not re.match(
                    r"^={3,}\s+={3,}\s+={3,}$", lines[i].strip()
                ):
                    i += 1
                i += 1
                while i < len(lines) and not re.match(
                    r"^={3,}\s+={3,}\s+={3,}$", lines[i].strip()
                ):
                    row_line = lines[i]
                    if row_line.strip():
                        c0 = row_line[spans[0][0] : spans[0][1]].strip()
                        c1 = row_line[spans[1][0] : spans[1][1]].strip()
                        c2 = row_line[spans[2][0] :].strip()
                        if c0 and c1 and c2:
                            results[-1]["rows"].append(
                                {
                                    "context": c0,
                                    "accepted": c1,
                                    "canonical": c2,
                                }
                            )
                    i += 1
            i += 1
    return results


def build_aliases() -> dict[str, Any]:
    """Build structured alias explorer data (persisting source JSON once migrated from RST)."""
    ensure_dirs()
    source_json = DATA_DIR / "aliases_source.json"
    legacy_rst = DOCS_DIR / "aliases.rst"

    if legacy_rst.is_file() and not source_json.is_file():
        parsed = _parse_aliases_rst(legacy_rst)
        source_json.write_text(json.dumps(parsed, indent=2), encoding="utf-8")

    sections = (
        json.loads(source_json.read_text(encoding="utf-8"))
        if source_json.is_file()
        else []
    )
    total_rows = 0
    for sec in sections:
        for row in sec["rows"]:
            target = ALIAS_API_TARGETS.get(row["context"], "")
            if target:
                if "#" in target:
                    base, frag = target.split("#", 1)
                    row["api_url"] = (
                        f"{base}?highlight={urllib.parse.quote(row['canonical'])}#{frag}"
                    )
                else:
                    row["api_url"] = (
                        f"{target}?highlight={urllib.parse.quote(row['canonical'])}"
                    )
            else:
                row["api_url"] = ""
            total_rows += 1

    payload = {
        "total": total_rows,
        "api_targets": ALIAS_API_TARGETS,
        "sections": sections,
    }
    (GENERATED_DATA_DIR / "aliases.json").write_text(
        json.dumps(payload, indent=2),
        encoding="utf-8",
    )
    print(
        f"[aliases] Built {total_rows} compatibility alias mappings across {len(sections)} tables"
    )
    return payload


def _parse_why_rst(path: Path) -> list[dict[str, Any]]:
    """Parse ``docs/why.rst`` into structured sections with Matplotlib vs UltraPlot plot pairs."""
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()

    # Collect external link definitions at top
    ext_defs = "\n".join(
        ln for ln in lines if re.match(r"^\.\.\s+_[^:]+:\s+https?://", ln)
    )

    # Split by top-level `===` headings (skipping the first title `Why UltraPlot?`)
    sections: list[dict[str, Any]] = []
    cur_title: str | None = None
    cur_anchor: str = ""
    cur_lines: list[str] = []
    pending_anchor = ""

    i = 0
    while i < len(lines):
        line = lines[i]
        anc_m = re.match(r"^\.\.\s+_([A-Za-z0-9_-]+):\s*$", line)
        if anc_m:
            pending_anchor = anc_m.group(1)
            i += 1
            continue
        if (
            i + 2 < len(lines)
            and set(line.strip()) == {"="}
            and len(line.strip()) >= 5
            and set(lines[i + 2].strip()) == {"="}
        ):
            # Overlined main page title
            cur_title = "__intro__"
            cur_anchor = pending_anchor or "why"
            pending_anchor = ""
            cur_lines = []
            i += 3
            continue
        if (
            i + 1 < len(lines)
            and line.strip()
            and not line.startswith(" ")
            and set(lines[i + 1].strip()) == {"="}
            and len(lines[i + 1].strip()) >= 5
        ):
            if cur_title is not None:
                sections.append(
                    {
                        "title": cur_title,
                        "anchor": cur_anchor,
                        "raw": "\n".join(cur_lines),
                    }
                )
            cur_title = line.strip()
            cur_anchor = pending_anchor or re.sub(
                r"[^a-z0-9]+", "-", cur_title.lower()
            ).strip("-")
            pending_anchor = ""
            cur_lines = []
            i += 2
            continue
        cur_lines.append(line)
        i += 1

    if cur_title is not None:
        sections.append(
            {"title": cur_title, "anchor": cur_anchor, "raw": "\n".join(cur_lines)}
        )

    plot_counter = 0
    structured: list[dict[str, Any]] = []

    for sec in sections:
        raw = sec["raw"]
        # Check for `.. grid::` containing two `.. grid-item-card::` with `.. plot::`
        grid_match = re.search(r"^\.\.\s+grid::", raw, flags=re.MULTILINE)
        comparison: dict[str, Any] | None = None
        prose_before = raw
        prose_after = ""

        if grid_match:
            prose_before = raw[: grid_match.start()].strip()
            rest = raw[grid_match.start() :]
            # Split off `Links\n-----` or unindented text after grid
            after_match = re.search(r"\n(?=[A-Za-z])", rest)
            if after_match:
                grid_block = rest[: after_match.start()]
                prose_after = rest[after_match.start() :].strip()
            else:
                grid_block = rest
                prose_after = ""

            cards_raw = re.split(r"(?m)^\s+\.\.\s+grid-item-card::", grid_block)[1:]
            cards: list[dict[str, Any]] = []
            for card_raw in cards_raw:
                card_lines = card_raw.splitlines()
                label = "UltraPlot" if "uplt-why-uplt" in card_raw else "Matplotlib"
                # Find `.. plot::` inside card
                plot_code_lines: list[str] = []
                caption_lines: list[str] = []
                in_plot = False
                plot_indent = 0
                for cl in card_lines:
                    s = cl.strip()
                    if re.match(r"^:[a-zA-Z0-9_-]+:(?:\s|$)", s) and not in_plot:
                        continue
                    if s in ("**Matplotlib**", "**UltraPlot**"):
                        continue
                    if s.startswith(".. plot::"):
                        in_plot = True
                        plot_indent = len(cl) - len(cl.lstrip(" "))
                        continue
                    if in_plot:
                        if not s:
                            plot_code_lines.append("")
                            continue
                        ind = len(cl) - len(cl.lstrip(" "))
                        if ind <= plot_indent:
                            in_plot = False
                            caption_lines.append(cl)
                        elif s.startswith(":include-source:"):
                            continue
                        else:
                            plot_code_lines.append(cl)
                    else:
                        if s:
                            caption_lines.append(cl)

                # Dedent plot code
                non_empty = [ln for ln in plot_code_lines if ln.strip()]
                min_ind = min(
                    (len(ln) - len(ln.lstrip(" ")) for ln in non_empty), default=0
                )
                code = "\n".join(
                    ln[min_ind:] if len(ln) >= min_ind else "" for ln in plot_code_lines
                ).strip()
                caption = " ".join(ln.strip() for ln in caption_lines).strip()

                plot_counter += 1
                cards.append(
                    {
                        "label": label,
                        "plot_index": plot_counter,
                        "code": code,
                        "caption_rst": caption,
                    }
                )
            if len(cards) == 2:
                comparison = {"matplotlib": cards[0], "ultraplot": cards[1]}

        structured.append(
            {
                "title": sec["title"],
                "anchor": sec["anchor"],
                "ext_defs": ext_defs,
                "before_rst": prose_before,
                "after_rst": prose_after,
                "comparison": comparison,
            }
        )
    return structured


def _render_why_plot_result(
    code: str,
    plot_index: int,
    out_dir: Path,
    *,
    force_execute: bool = False,
    allow_fallback: bool = True,
) -> tuple[str, str | None]:
    """Execute a ``why.rst`` plot snippet, returning ``(image_url, error)``."""
    ensure_writable_config_env()
    import matplotlib.pyplot as plt
    import ultraplot as uplt

    configure_transparent_plotting()
    uplt.rc.reset()
    configure_transparent_plotting()
    plt.close("all")

    out_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(code.encode("utf-8")).hexdigest()[:12]
    cached_png = CACHE_DIR / "why" / f"why_{plot_index:02d}_{digest}.png"
    cached_svg = CACHE_DIR / "why" / f"why_{plot_index:02d}_{digest}.svg"

    if not force_execute and cached_svg.is_file():
        fname = f"why_{plot_index:02d}.svg"
        shutil.copy2(cached_svg, out_dir / fname)
        return f"/generated/why/{fname}", None
    if not force_execute and cached_png.is_file():
        fname = f"why_{plot_index:02d}.png"
        shutil.copy2(cached_png, out_dir / fname)
        return f"/generated/why/{fname}", None

    ns: dict[str, Any] = {"__name__": "__main__"}
    buf = io.StringIO()
    err: str | None = None
    try:
        with contextlib.redirect_stdout(buf):
            exec(compile(code, f"why_plot_{plot_index}.py", "exec"), ns)
        fignums = list(plt.get_fignums())
        if fignums:
            fig = plt.figure(fignums[-1])
            svg_buf = io.BytesIO()
            fig.savefig(svg_buf, format="svg", bbox_inches="tight", transparent=True)
            svg_bytes = svg_buf.getvalue()
            (CACHE_DIR / "why").mkdir(parents=True, exist_ok=True)
            if len(svg_bytes) <= 250_000:
                fname = f"why_{plot_index:02d}.svg"
                (out_dir / fname).write_bytes(svg_bytes)
                cached_svg.write_bytes(svg_bytes)
                plt.close("all")
                return f"/generated/why/{fname}", None
            else:
                fname = f"why_{plot_index:02d}.png"
                fig.savefig(
                    out_dir / fname,
                    format="png",
                    dpi=180,
                    bbox_inches="tight",
                    transparent=True,
                )
                shutil.copy2(out_dir / fname, cached_png)
                plt.close("all")
                return f"/generated/why/{fname}", None
        err = "Snippet produced no matplotlib figures"
    except Exception as exc:
        plt.close("all")
        err = f"{type(exc).__name__}: {exc}"

    if allow_fallback:
        # Fallback to existing rendered image from _build/html/_images if present
        legacy_dir = DOCS_DIR / "_build" / "html" / "_images"
        legacy_svg = legacy_dir / f"why-{plot_index}.svg"
        legacy_png = legacy_dir / f"why-{plot_index}.png"
        (CACHE_DIR / "why").mkdir(parents=True, exist_ok=True)
        if legacy_svg.is_file() and legacy_svg.stat().st_size <= 250_000:
            fname = f"why_{plot_index:02d}.svg"
            shutil.copy2(legacy_svg, out_dir / fname)
            shutil.copy2(legacy_svg, cached_svg)
            return f"/generated/why/{fname}", None
        if legacy_png.is_file():
            fname = f"why_{plot_index:02d}.png"
            shutil.copy2(legacy_png, out_dir / fname)
            shutil.copy2(legacy_png, cached_png)
            return f"/generated/why/{fname}", None
    return "", err


def _render_why_plot(code: str, plot_index: int, out_dir: Path) -> str:
    """Execute a ``why.rst`` plot snippet, or fall back to pre-rendered image."""
    img_url, _ = _render_why_plot_result(code, plot_index, out_dir)
    return img_url


def _render_why_plot_worker(
    task: tuple[int, str, str, int, Path, bool, bool],
) -> tuple[int, str, str, str | None]:
    sec_idx, side, code, plot_index, out_dir, force_execute, allow_fallback = task
    img_url, err = _render_why_plot_result(
        code,
        plot_index,
        out_dir,
        force_execute=force_execute,
        allow_fallback=allow_fallback,
    )
    return sec_idx, side, img_url, err


def build_why_comparisons(
    ctx: LinkContext,
    *,
    execute: bool = True,
    force_execute: bool = False,
    allow_fallback: bool = True,
    jobs: int = 1,
    strict: bool = False,
) -> dict[str, Any]:
    """Build structured Matplotlib vs UltraPlot comparisons for ``/why``."""
    ensure_writable_config_env()
    ensure_dirs()

    source_json = DATA_DIR / "why_source.json"
    legacy_rst = DOCS_DIR / "why.rst"
    if legacy_rst.is_file() and not source_json.is_file():
        parsed = _parse_why_rst(legacy_rst)
        source_json.write_text(json.dumps(parsed, indent=2), encoding="utf-8")

    raw_sections = (
        json.loads(source_json.read_text(encoding="utf-8"))
        if source_json.is_file()
        else []
    )
    out_dir = GENERATED_PUBLIC_DIR / "why"
    sections_out: list[dict[str, Any]] = []
    intro_md = ""
    errors: list[str] = []

    render_results: dict[tuple[int, str], tuple[str, str | None]] = {}
    if execute:
        render_tasks: list[tuple[int, str, str, int, Path, bool, bool]] = []
        for sec_idx, sec in enumerate(raw_sections):
            if sec["title"] == "__intro__" or not sec.get("comparison"):
                continue
            for side in ("matplotlib", "ultraplot"):
                card = sec["comparison"][side]
                render_tasks.append(
                    (
                        sec_idx,
                        side,
                        card["code"],
                        card["plot_index"],
                        out_dir,
                        force_execute,
                        allow_fallback,
                    )
                )

        worker_count = resolve_jobs(jobs)
        if worker_count > 1 and len(render_tasks) > 1:
            max_workers = min(worker_count, len(render_tasks))
            print(
                f"[why] Rendering {len(render_tasks)} comparison plots in parallel ({max_workers} workers)...",
                flush=True,
            )
            with concurrent.futures.ProcessPoolExecutor(
                max_workers=max_workers
            ) as executor:
                for sec_idx, side, img_url, err in executor.map(
                    _render_why_plot_worker, render_tasks
                ):
                    render_results[(sec_idx, side)] = (img_url, err)
        else:
            for task in render_tasks:
                sec_idx, side, img_url, err = _render_why_plot_worker(task)
                render_results[(sec_idx, side)] = (img_url, err)

    for sec_idx, sec in enumerate(raw_sections):
        ext_defs = sec.get("ext_defs", "")
        before_raw = (
            (ext_defs + "\n\n" + sec["before_rst"]).strip() if sec["before_rst"] else ""
        )
        after_raw = (
            (ext_defs + "\n\n" + sec["after_rst"]).strip() if sec["after_rst"] else ""
        )
        before_md, _ = (
            rst_to_markdown(before_raw, ctx, mdx_safe=False)
            if before_raw
            else ("", None)
        )
        after_md, _ = (
            rst_to_markdown(after_raw, ctx, mdx_safe=False) if after_raw else ("", None)
        )

        if sec["title"] == "__intro__":
            intro_md = before_md.strip()
            continue

        comp_out = None
        if sec.get("comparison"):
            comp_out = {}
            for side in ("matplotlib", "ultraplot"):
                card = sec["comparison"][side]
                img_url = ""
                if execute:
                    img_url, err = render_results.get((sec_idx, side), ("", None))
                    if err:
                        msg = f"{sec['title']} ({side}): {err}"
                        errors.append(msg)
                        print(f"[why] ERROR: {msg}", flush=True)
                cap_raw = (
                    (ext_defs + "\n\n" + card["caption_rst"]).strip()
                    if card["caption_rst"]
                    else ""
                )
                cap_md, _ = (
                    rst_to_markdown(cap_raw, ctx, mdx_safe=False)
                    if cap_raw
                    else ("", None)
                )
                comp_out[side] = {
                    "label": card["label"],
                    "code": card["code"],
                    "image": img_url,
                    "caption_md": cap_md.strip(),
                }

        sections_out.append(
            {
                "title": sec["title"],
                "anchor": sec["anchor"],
                "before_md": before_md.strip(),
                "after_md": after_md.strip(),
                "comparison": comp_out,
            }
        )

    payload = {"intro_md": intro_md, "sections": sections_out}
    (GENERATED_DATA_DIR / "why_comparisons.json").write_text(
        json.dumps(payload, indent=2),
        encoding="utf-8",
    )
    print(f"[why] Built {len(sections_out)} comparison sections")
    if strict and errors:
        raise RuntimeError(
            "Why-comparison plot rendering failed in strict mode:\n  - "
            + "\n  - ".join(errors)
        )
    return payload


def _parse_whats_new_rst(path: Path) -> list[dict[str, Any]]:
    """Seed structured release history from existing ``docs/whats_new.rst``."""
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    releases: list[dict[str, Any]] = []
    i = 0
    while i < len(lines):
        if (
            i + 1 < len(lines)
            and lines[i].strip()
            and set(lines[i + 1].strip()) == {"-"}
            and len(lines[i + 1].strip()) >= 5
        ):
            heading = lines[i].strip()
            m = re.match(r"^(.+?)\s*\((\d{4}-\d{2}-\d{2})\)$", heading)
            title = m.group(1).strip() if m else heading
            date = m.group(2) if m else ""
            tag = title.split(":", 1)[0].strip() if ":" in title else title
            i += 2
            html_lines: list[str] = []
            in_raw = False
            while i < len(lines):
                if (
                    i + 1 < len(lines)
                    and lines[i].strip()
                    and set(lines[i + 1].strip()) == {"-"}
                    and len(lines[i + 1].strip()) >= 5
                ):
                    break
                if lines[i].strip() == ".. raw:: html":
                    in_raw = True
                    i += 1
                    continue
                if in_raw:
                    html_lines.append(
                        lines[i][3:] if lines[i].startswith("   ") else lines[i]
                    )
                i += 1
            body_html = "\n".join(html_lines).strip()
            releases.append(
                {
                    "tag": tag,
                    "title": title,
                    "date": date,
                    "url": f"https://github.com/ultraplot/ultraplot/releases/tag/{tag}",
                    "body_html": body_html,
                }
            )
            continue
        i += 1
    return releases


_RELEASE_MD_EXTENSIONS = ("fenced_code", "tables", "attr_list", "md_in_html")
_PR_ATTRIBUTION = re.compile(
    r" by @[\w.\-]+(?:\[bot\])? in (https://github\.com/[^\s]+)"
)
_ATX_HEADING = re.compile(r"^[ ]{0,3}(#{1,5})(?=\s)")


def _downgrade_release_headings(text: str) -> str:
    """Demote Markdown ATX headings outside fenced code blocks by one level."""
    out: list[str] = []
    in_fence = False
    for line in text.splitlines(keepends=True):
        stripped = line.lstrip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            out.append(line)
            continue
        if not in_fence:
            line = _ATX_HEADING.sub(lambda m: "#" + m.group(1), line)
        out.append(line)
    return "".join(out)


def clean_release_markdown(text: str | None) -> str:
    """Clean GitHub release Markdown: strip PR author handles, demote headings, and normalize arrows."""
    cleaned = _PR_ATTRIBUTION.sub(r" (\1)", text or "")
    cleaned = cleaned.replace("→", "->")
    # The v1.57.1 resolver URL returns 404. Keep the DOI text and link the
    # archived release record directly, as in the offline release snapshot.
    cleaned = cleaned.replace(
        "](https://doi.org/10.5281/zenodo.15733565)",
        "](https://zenodo.org/records/15733565)",
    )
    cleaned = _downgrade_release_headings(cleaned)
    return cleaned.strip()


def format_release_body(text: str | None) -> str:
    """Render a GitHub release Markdown body (including HTML blocks like ``<details>``) to HTML."""
    import markdown

    cleaned = clean_release_markdown(text)
    html_body = markdown.markdown(cleaned, extensions=list(_RELEASE_MD_EXTENSIONS))
    return f'<div class="uplt-whats-new-release-body">\n{html_body}\n</div>'


def format_release_title(release: dict[str, Any]) -> str:
    """Build ``"<tag>: <name>"`` without duplicating a leading tag prefix."""
    tag = release["tag_name"]
    name = (release.get("name") or "").strip()
    if name.lower().startswith(tag.lower()):
        name = name[len(tag) :].lstrip(" :-—–")
    return f"{tag}: {name}" if name else tag


def fetch_all_releases() -> list[dict[str, Any]]:
    """Fetch every GitHub release across paginated API responses."""
    releases: list[dict[str, Any]] = []
    page = 1
    while True:
        req = urllib.request.Request(
            f"https://api.github.com/repos/ultraplot/ultraplot/releases?per_page=30&page={page}",
            headers={"User-Agent": "ultraplot-docs-builder"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            batch = json.loads(resp.read().decode("utf-8"))
        if not batch:
            break
        releases.extend(batch)
        page += 1
    return releases


def build_whats_new(*, fetch_online: bool = False) -> dict[str, Any]:
    """Generate release notes JSON from GitHub releases or local seed."""
    ensure_dirs()
    seed_path = DATA_DIR / "whats_new_seed.json"
    legacy_rst = DOCS_DIR / "whats_new.rst"

    if legacy_rst.is_file() and not seed_path.is_file():
        seeded = _parse_whats_new_rst(legacy_rst)
        if seeded:
            seed_path.write_text(json.dumps(seeded, indent=2), encoding="utf-8")

    releases: list[dict[str, Any]] = []
    if fetch_online:
        try:
            for rel in fetch_all_releases():
                tag = rel["tag_name"]
                raw_body = rel.get("body")
                entry: dict[str, Any] = {
                    "tag": tag,
                    "title": format_release_title(rel),
                    "date": (rel.get("published_at") or "")[:10],
                    "url": rel.get("html_url")
                    or f"https://github.com/ultraplot/ultraplot/releases/tag/{tag}",
                    "body_md": clean_release_markdown(raw_body),
                }
                try:
                    entry["body_html"] = format_release_body(raw_body)
                except ImportError:
                    pass
                releases.append(entry)
        except Exception as exc:
            print(f"[whats-new] Online fetch skipped ({exc}); using seed")
            releases = []

    if not releases and seed_path.is_file():
        releases = json.loads(seed_path.read_text(encoding="utf-8"))

    payload = {"total": len(releases), "releases": releases}
    (GENERATED_DATA_DIR / "whats_new.json").write_text(
        json.dumps(payload, indent=2),
        encoding="utf-8",
    )
    print(f"[whats-new] Wrote {len(releases)} releases")
    return payload


def build_prose_pages(ctx: LinkContext) -> None:
    """Convert RST prose documents into native Markdown files in ``docs/src/content/docs/``.

    Only writes a file when its legacy ``.rst`` source still exists (or for ``install``
    which syncs from root ``INSTALL.rst``), so once migrated, Markdown files can be
    edited directly as first-class sources.
    """
    ensure_dirs()
    for spec in PROSE_MIGRATION_SPECS:
        slug = spec["slug"]
        rst_path: Path = spec["rst_path"]
        out_path = CONTENT_DOCS_DIR / f"{slug}.md"

        # Always refresh install.md from root INSTALL.rst; convert others if not yet native MD
        if not rst_path.is_file():
            continue
        if slug != "install" and out_path.is_file():
            continue

        raw = rst_path.read_text(encoding="utf-8")
        body_md, extracted_title = rst_to_markdown(
            raw, ctx, mdx_safe=False, strip_title=True
        )
        title = extracted_title or spec["title"]

        # Update contributing.rst docs build snippet to reflect Astro workflow
        if slug == "contributing":
            body_md = re.sub(
                r"To build the documentation locally, use the following commands:.*?The built documentation should be available in `docs/_build/html`\.",
                (
                    "To build the documentation locally, run the Python generator and Astro build:\n\n"
                    "```bash\n"
                    "cd docs\n"
                    "npm install\n"
                    "npm run build:all\n"
                    "# Or start the live development server\n"
                    "npm run dev\n"
                    "```\n\n"
                    "The built static site is written to `docs/dist/`."
                ),
                body_md,
                flags=re.DOTALL,
            )

        frontmatter = "\n".join(
            [
                "---",
                f"title: {json.dumps(title)}",
                f"description: {json.dumps(spec['description'])}",
                f"section: {json.dumps(spec['section'])}",
                f"order: {spec['order']}",
                "---",
                "",
            ]
        )
        out_path.write_text(frontmatter + body_md.strip() + "\n", encoding="utf-8")
        print(f"[prose] Wrote docs/src/content/docs/{slug}.md")

    # Also emit configuration intro prose cleanly into generated JSON (or Markdown)
    cfg_rst = DOCS_DIR / "configuration.rst"
    cfg_md_path = CONTENT_DOCS_DIR / "configuration-intro.md"
    if cfg_rst.is_file() and not cfg_md_path.is_file():
        raw = cfg_rst.read_text(encoding="utf-8")
        # Split before `.. _ug_rctable:` so the Astro page renders the live searchable table & ultraplotrc
        parts = re.split(r"\.\.\s+_ug_rctable:", raw, maxsplit=1)
        intro_rst = parts[0]
        tail_rst = ""
        if len(parts) > 1:
            rc_parts = re.split(r"\.\.\s+_ug_ultraplotrc:", parts[1], maxsplit=1)
            if len(rc_parts) > 1:
                tail_rst = ".. _ug_ultraplotrc:\n" + re.sub(
                    r"\.\.\s+include::\s+_static/ultraplotrc\s*\n\s*:literal:",
                    "",
                    rc_parts[1],
                )
        intro_md, _ = rst_to_markdown(intro_rst, ctx, mdx_safe=False, strip_title=True)
        tail_md, _ = (
            rst_to_markdown(tail_rst, ctx, mdx_safe=False)
            if tail_rst.strip()
            else ("", None)
        )
        frontmatter = "\n".join(
            [
                "---",
                'title: "Configuring UltraPlot"',
                'description: "Global and local configuration via uplt.rc, meta-settings, searchable rc table, and ultraplotrc files."',
                'section: "Advanced guides"',
                "order: 155",
                "---",
                "",
            ]
        )
        cfg_md_path.write_text(frontmatter + intro_md.strip() + "\n", encoding="utf-8")
        (CONTENT_DOCS_DIR / "configuration-rcfile.md").write_text(
            '---\ntitle: "The ultraplotrc file"\ndescription: "Persistent configuration via ultraplotrc."\nsection: "Hidden"\norder: 999\n---\n\n'
            + tail_md.strip()
            + "\n",
            encoding="utf-8",
        )
        print("[prose] Wrote configuration-intro.md and configuration-rcfile.md")
