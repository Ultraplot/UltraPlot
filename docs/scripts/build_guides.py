"""Convert and execute UltraPlot's Jupytext percent-format (.py) guides into Astro MDX.

Each ``docs/notebooks/<slug>.py`` file remains the single executable source of truth.
This script parses the ``# %%`` cells without requiring jupytext or nbsphinx, executes
code cells with transparent Matplotlib/UltraPlot defaults (with SHA-256 caching and
optional harvest from pre-executed ``.ipynb`` notebooks when optional dependencies are
absent locally), converts RST prose cells to Markdown, and emits Astro MDX pages in
``docs/src/content/guides/<slug>.mdx``.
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
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from env_setup import (
    CACHE_DIR,
    CONTENT_GUIDES_DIR,
    DOCS_DIR,
    GENERATED_DATA_DIR,
    GENERATED_PUBLIC_DIR,
    NOTEBOOKS_DIR,
    configure_transparent_plotting,
    ensure_dirs,
    ensure_writable_config_env,
    resolve_jobs,
)
from rst_to_md import (
    LinkContext,
    collect_rst_anchors,
    extract_rst_ext_targets,
    rst_to_markdown,
    slugify_heading,
)

# Curated ordering and sidebar grouping matching docs/index.rst
GUIDE_MANIFEST: list[dict[str, Any]] = [
    # Getting started
    {
        "slug": "why_ultraplot",
        "section": "Getting started",
        "order": 10,
        "title": "Why UltraPlot?",
        "description": "Side-by-side comparison of Matplotlib and UltraPlot on the same two-panel figure.",
    },
    {
        "slug": "first_figure",
        "section": "Getting started",
        "order": 20,
        "title": "Your first figure",
        "description": "Build, format, label, and export one complete multi-panel scientific figure from scratch.",
    },
    {
        "slug": "recipes",
        "section": "Getting started",
        "order": 30,
        "title": "Everyday recipes",
        "description": "Short, copyable figures using UltraPlot's canonical keyword vocabulary.",
    },
    # Guides
    {
        "slug": "basics",
        "section": "Guides",
        "order": 40,
        "title": "The basics",
        "description": "Creating figures, formatting subplots, automatic spacing, and exporting publication graphics.",
    },
    {
        "slug": "subplots",
        "section": "Guides",
        "order": 50,
        "title": "Subplots and layouts",
        "description": "Arbitrary multi-panel grids, physical sizing, shared axes, spanning labels, and a-b-c labels.",
    },
    {
        "slug": "cartesian",
        "section": "Guides",
        "order": 60,
        "title": "Cartesian plots",
        "description": "Formatting axes, ticks, scales, dates, dual axes, and alternate coordinate frames.",
    },
    {
        "slug": "data_aware",
        "section": "Guides",
        "order": 70,
        "title": "Data-aware plotting",
        "description": "Automatic labels, legends, and coordinates from pandas and xarray data structures.",
    },
    {
        "slug": "networks",
        "section": "Guides",
        "order": 80,
        "title": "Networks and graphs",
        "description": "Visualizing NetworkX graphs directly on UltraPlot axes.",
    },
    {
        "slug": "colorbars_legends",
        "section": "Guides",
        "order": 90,
        "title": "Colorbars and legends",
        "description": "Outer, inset, figure-level, and subplot-aligned colorbars and legends.",
    },
    {
        "slug": "colormaps",
        "section": "Guides",
        "order": 100,
        "title": "Colormaps",
        "description": "Perceptually uniform sequential, diverging, cyclic, and merged colormaps.",
    },
    {
        "slug": "1dplots",
        "section": "Guides",
        "order": 110,
        "title": "1D plotting",
        "description": "Lines, scatter, bars, area, error shading, boxes, violins, and histograms.",
    },
    {
        "slug": "2dplots",
        "section": "Guides",
        "order": 120,
        "title": "2D plotting",
        "description": "Pcolor, contour, heatmaps, discrete normalizers, and vector fields.",
    },
    # Advanced guides
    {
        "slug": "projections",
        "section": "Advanced guides",
        "order": 130,
        "title": "Geographic and polar projections",
        "description": "Cartopy, Basemap, polar, and Taylor diagram projections with concise formatting.",
    },
    {
        "slug": "insets_panels",
        "section": "Advanced guides",
        "order": 140,
        "title": "Insets and panels",
        "description": "Zoomed inset axes and side panels for marginal distributions and annotations.",
    },
    {
        "slug": "stats",
        "section": "Advanced guides",
        "order": 150,
        "title": "Statistical plotting",
        "description": "Distributions, rainclouds, error shading, regressions, and summary statistics.",
    },
    {
        "slug": "fonts",
        "section": "Advanced guides",
        "order": 160,
        "title": "Fonts and text",
        "description": "Bundled TeX Gyre and Fira Math fonts, mathtext, and typography configuration.",
    },
    {
        "slug": "cycles",
        "section": "Advanced guides",
        "order": 170,
        "title": "Property cycles",
        "description": "Color, marker, linestyle, and custom property cycles across plot elements.",
    },
    {
        "slug": "colors",
        "section": "Advanced guides",
        "order": 180,
        "title": "Colors",
        "description": "Named color palettes (Open Color, XKCD, CSS4), luminance, and shading utilities.",
    },
]

# SVG outputs above this size automatically save as crisp 180-DPI transparent PNG
MAX_SVG_BYTES = 350_000


@dataclass
class NotebookCell:
    kind: str  # "rst", "markdown", "code"
    source: str
    code_index: int = -1
    outputs: list[dict[str, Any]] = field(default_factory=list)
    stdout: str = ""
    error: str | None = None


def parse_jupytext_percent(path: Path) -> list[NotebookCell]:
    """Parse a Jupytext ``py:percent`` script into typed cells."""
    lines = path.read_text(encoding="utf-8").splitlines()
    cells: list[NotebookCell] = []

    # Skip YAML frontmatter header (`# ---` ... `# ---`)
    i = 0
    if lines and lines[0].strip() == "# ---":
        i = 1
        while i < len(lines) and lines[i].strip() != "# ---":
            i += 1
        i += 1

    cur_kind: str | None = None
    cur_lines: list[str] = []
    code_idx = 0

    def _flush() -> None:
        nonlocal cur_kind, cur_lines, code_idx
        if cur_kind is None:
            return
        if cur_kind in ("rst", "markdown"):
            uncommented: list[str] = []
            for ln in cur_lines:
                if ln.startswith("# "):
                    uncommented.append(ln[2:])
                elif ln == "#":
                    uncommented.append("")
                elif ln.startswith("#"):
                    uncommented.append(ln[1:])
                else:
                    uncommented.append(ln)
            body = "\n".join(uncommented).strip()
            if body:
                cells.append(NotebookCell(kind=cur_kind, source=body))
        else:
            body = "\n".join(cur_lines).strip()
            if body:
                cells.append(
                    NotebookCell(kind="code", source=body, code_index=code_idx)
                )
                code_idx += 1
        cur_kind = None
        cur_lines = []

    while i < len(lines):
        line = lines[i]
        m = re.match(r"^#\s*%%(.*)$", line)
        if m:
            _flush()
            meta = m.group(1).strip()
            if "[raw]" in meta or "restructuredtext" in meta:
                cur_kind = "rst"
            elif "[markdown]" in meta:
                cur_kind = "markdown"
            else:
                cur_kind = "code"
            i += 1
            continue
        if cur_kind is not None:
            cur_lines.append(line)
        i += 1

    _flush()
    return cells


def collect_guide_anchors() -> dict[str, str]:
    """Scan all Jupytext guides to build the global ``.. _anchor:`` lookup table."""
    anchors: dict[str, str] = {}
    for entry in GUIDE_MANIFEST:
        slug = entry["slug"]
        path = NOTEBOOKS_DIR / f"{slug}.py"
        if not path.is_file():
            continue
        cells = parse_jupytext_percent(path)
        rst_combined = "\n\n".join(c.source for c in cells if c.kind == "rst")
        anchors.update(collect_rst_anchors(rst_combined, f"/guides/{slug}"))
    return anchors


def _harvest_from_ipynb(slug: str, cells: list[NotebookCell], out_dir: Path) -> bool:
    """Harvest pre-rendered outputs from an existing executed ``.ipynb`` if present.

    Used as a clean fallback when optional heavy dependencies (cartopy, basemap,
    xarray, seaborn, networkx, scipy) are unavailable in a local environment.
    """
    candidates = [
        DOCS_DIR / "_build" / "html" / f"{slug}.ipynb",
        CACHE_DIR / "ipynb" / f"{slug}.ipynb",
    ]
    ipynb_path = next((p for p in candidates if p.is_file()), None)
    if ipynb_path is None:
        return False

    try:
        nb = json.loads(ipynb_path.read_text(encoding="utf-8"))
    except Exception:
        return False

    nb_code_cells = [c for c in nb.get("cells", []) if c.get("cell_type") == "code"]
    code_cells = [c for c in cells if c.kind == "code"]

    # Map by normalized source hash first, fallback to positional index
    def _norm(src: Any) -> str:
        text = "".join(src) if isinstance(src, list) else str(src)
        return re.sub(r"\s+", "", text)

    nb_by_src: dict[str, list[dict[str, Any]]] = {}
    for nb_c in nb_code_cells:
        nb_by_src.setdefault(_norm(nb_c.get("source", "")), []).append(nb_c)

    out_dir.mkdir(parents=True, exist_ok=True)
    harvested_any = False

    for pos, cell in enumerate(code_cells):
        key = _norm(cell.source)
        nb_cell = None
        if nb_by_src.get(key):
            nb_cell = nb_by_src[key].pop(0)
        elif pos < len(nb_code_cells):
            nb_cell = nb_code_cells[pos]
        if nb_cell is None:
            continue

        stdout_parts: list[str] = []
        figures: list[dict[str, Any]] = []
        fig_num = 0

        for output in nb_cell.get("outputs", []):
            otype = output.get("output_type")
            if otype == "stream":
                text = "".join(output.get("text", []))
                if text.strip():
                    stdout_parts.append(text)
            elif otype in ("display_data", "execute_result"):
                data = output.get("data", {})
                if "image/svg+xml" in data:
                    svg_raw = "".join(data["image/svg+xml"])
                    if (
                        len(svg_raw.encode("utf-8")) <= MAX_SVG_BYTES
                        or "image/png" not in data
                    ):
                        fname = f"cell_{cell.code_index:02d}_{fig_num:02d}.svg"
                        (out_dir / fname).write_text(svg_raw, encoding="utf-8")
                        figures.append(
                            {
                                "src": f"/generated/guides/{slug}/{fname}",
                                "format": "svg",
                            }
                        )
                        fig_num += 1
                        harvested_any = True
                        continue
                if "image/png" in data:
                    b64 = "".join(data["image/png"]).strip()
                    fname = f"cell_{cell.code_index:02d}_{fig_num:02d}.png"
                    (out_dir / fname).write_bytes(base64.b64decode(b64))
                    figures.append(
                        {"src": f"/generated/guides/{slug}/{fname}", "format": "png"}
                    )
                    fig_num += 1
                    harvested_any = True
                elif "text/plain" in data:
                    txt = "".join(data["text/plain"]).strip()
                    if txt and not txt.startswith("<"):
                        stdout_parts.append(txt)

        cell.outputs = figures
        cell.stdout = "\n".join(stdout_parts).strip()

    return harvested_any


def _execute_guide_cells(slug: str, cells: list[NotebookCell], out_dir: Path) -> bool:
    """Execute all code cells in a guide and save figures to ``out_dir``.

    Returns True if every cell succeeded cleanly, False if any cell failed (e.g.
    due to missing optional dependency).
    """
    import matplotlib.pyplot as plt
    import ultraplot as uplt

    configure_transparent_plotting()
    uplt.rc.reset()
    configure_transparent_plotting()
    plt.close("all")

    out_dir.mkdir(parents=True, exist_ok=True)
    namespace: dict[str, Any] = {"__name__": "__main__"}
    all_ok = True

    for cell in cells:
        if cell.kind != "code":
            continue
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                exec(
                    compile(cell.source, f"{slug}.py:cell_{cell.code_index}", "exec"),
                    namespace,
                )
        except Exception as exc:
            cell.error = f"{type(exc).__name__}: {exc}"
            all_ok = False
            plt.close("all")
            continue

        cell.stdout = buf.getvalue().strip()
        fignums = list(plt.get_fignums())
        figures: list[dict[str, Any]] = []
        for idx, fignum in enumerate(fignums):
            fig = plt.figure(fignum)
            # Avoid slow multi-megabyte SVG serialization on dense figures (e.g. show_cmaps/show_colors/maps)
            num_axes = len(fig.axes)
            num_artists = sum(
                len(ax.collections) + len(ax.images) + len(ax.patches) + len(ax.texts)
                for ax in fig.axes
            )
            svg_bytes = b""
            if num_axes <= 8 and num_artists <= 120:
                svg_buf = io.BytesIO()
                try:
                    fig.savefig(
                        svg_buf, format="svg", bbox_inches="tight", transparent=True
                    )
                    svg_bytes = svg_buf.getvalue()
                except Exception:
                    svg_bytes = b""

            if svg_bytes and len(svg_bytes) <= MAX_SVG_BYTES:
                fname = f"cell_{cell.code_index:02d}_{idx:02d}.svg"
                (out_dir / fname).write_bytes(svg_bytes)
                figures.append(
                    {"src": f"/generated/guides/{slug}/{fname}", "format": "svg"}
                )
            else:
                fname = f"cell_{cell.code_index:02d}_{idx:02d}.png"
                fig.savefig(
                    out_dir / fname,
                    format="png",
                    dpi=160,
                    bbox_inches="tight",
                    transparent=True,
                )
                figures.append(
                    {"src": f"/generated/guides/{slug}/{fname}", "format": "png"}
                )

        plt.close("all")
        cell.outputs = figures

    return all_ok


def _guide_content_hash(cells: list[NotebookCell]) -> str:
    h = hashlib.sha256()
    for c in cells:
        if c.kind == "code":
            h.update(c.source.encode("utf-8"))
            h.update(b"\x00")
    return h.hexdigest()[:16]


def _restore_cached_outputs(
    slug: str,
    digest: str,
    cells: list[NotebookCell],
    out_dir: Path,
    cache_dir: Path = CACHE_DIR,
) -> bool:
    cache_meta = cache_dir / "guides" / slug / f"{digest}.json"
    cache_assets = cache_dir / "guides" / slug / digest
    if not cache_meta.is_file():
        return False
    meta = json.loads(cache_meta.read_text(encoding="utf-8"))
    out_dir.mkdir(parents=True, exist_ok=True)
    if cache_assets.is_dir():
        for f in cache_assets.iterdir():
            if f.is_file():
                shutil.copy2(f, out_dir / f.name)
    code_cells = [c for c in cells if c.kind == "code"]
    for cell in code_cells:
        saved = meta.get(str(cell.code_index), {})
        cell.outputs = saved.get("outputs", [])
        cell.stdout = saved.get("stdout", "")
    return True


def _save_cached_outputs(
    slug: str,
    digest: str,
    cells: list[NotebookCell],
    out_dir: Path,
    cache_dir: Path = CACHE_DIR,
) -> None:
    cache_root = cache_dir / "guides" / slug
    cache_assets = cache_root / digest
    cache_assets.mkdir(parents=True, exist_ok=True)
    meta: dict[str, Any] = {}
    for cell in cells:
        if cell.kind != "code":
            continue
        meta[str(cell.code_index)] = {
            "outputs": cell.outputs,
            "stdout": cell.stdout,
        }
        for fig in cell.outputs:
            fname = Path(fig["src"]).name
            src_file = out_dir / fname
            if src_file.is_file():
                shutil.copy2(src_file, cache_assets / fname)
    (cache_root / f"{digest}.json").write_text(
        json.dumps(meta, indent=2), encoding="utf-8"
    )


def _yaml_escape(val: str) -> str:
    return json.dumps(val, ensure_ascii=False)


def _process_guide_execution(
    task: tuple[str, Path, Path, Path, bool, bool, bool],
) -> tuple[str, list[NotebookCell], str, list[str]]:
    """Parse and execute (or restore from cache) a single Jupytext guide."""
    slug, nb_path, out_dir, cache_dir, force_execute, execute, allow_ipynb_fallback = (
        task
    )
    ensure_writable_config_env()

    cells = parse_jupytext_percent(nb_path)
    digest = _guide_content_hash(cells)
    mode = "live"

    if not force_execute and _restore_cached_outputs(
        slug, digest, cells, out_dir, cache_dir=cache_dir
    ):
        mode = "cached"
    elif not execute:
        mode = "skipped"
    else:
        ok = _execute_guide_cells(slug, cells, out_dir)
        if ok:
            _save_cached_outputs(slug, digest, cells, out_dir, cache_dir=cache_dir)
        elif allow_ipynb_fallback:
            # Try harvesting complete outputs from pre-executed notebook when optional
            # dependencies (cartopy, basemap, xarray, seaborn, etc.) are missing locally
            fallback_cells = parse_jupytext_percent(nb_path)
            if _harvest_from_ipynb(slug, fallback_cells, out_dir):
                # Preserve any freshly executed figures where fallback had none,
                # and fill failed cells from harvested outputs
                for live_c, fb_c in zip(
                    [c for c in cells if c.kind == "code"],
                    [c for c in fallback_cells if c.kind == "code"],
                ):
                    if live_c.error or (not live_c.outputs and fb_c.outputs):
                        live_c.outputs = fb_c.outputs
                        live_c.stdout = fb_c.stdout or live_c.stdout
                        live_c.error = None
                _save_cached_outputs(slug, digest, cells, out_dir, cache_dir=cache_dir)
                mode = "hybrid"
            else:
                mode = "partial"
        else:
            mode = "failed"

    errors = [
        f"{slug} (cell {cell.code_index}): {cell.error}"
        for cell in cells
        if cell.kind == "code" and cell.error
    ]
    return slug, cells, mode, errors


def build_guides(
    ctx: LinkContext,
    *,
    force_execute: bool = False,
    execute: bool = True,
    allow_ipynb_fallback: bool = True,
    jobs: int = 1,
    strict: bool = False,
) -> list[dict[str, Any]]:
    """Build all 18 Jupytext guides into Astro MDX files and generated figure assets."""
    ensure_writable_config_env()
    ensure_dirs()

    manifest_out: list[dict[str, Any]] = []
    executed_live = 0
    harvested = 0
    cached_hits = 0
    all_errors: list[str] = []

    tasks: list[tuple[str, Path, Path, Path, bool, bool, bool]] = []
    present_entries: list[dict[str, Any]] = []
    for entry in GUIDE_MANIFEST:
        slug = entry["slug"]
        nb_path = NOTEBOOKS_DIR / f"{slug}.py"
        if not nb_path.is_file():
            msg = f"missing notebook {nb_path}"
            print(f"[guides] WARNING: {msg}")
            all_errors.append(f"{slug}: {msg}")
            continue
        present_entries.append(entry)
        out_dir = GENERATED_PUBLIC_DIR / "guides" / slug
        tasks.append(
            (
                slug,
                nb_path,
                out_dir,
                CACHE_DIR,
                force_execute,
                execute,
                allow_ipynb_fallback,
            )
        )

    worker_count = resolve_jobs(jobs)
    use_parallel = worker_count > 1 and len(tasks) > 1 and (execute or force_execute)
    results: dict[str, tuple[list[NotebookCell], str, list[str]]] = {}

    if use_parallel:
        max_workers = min(worker_count, len(tasks))
        print(
            f"[guides] Building {len(tasks)} guides in parallel ({max_workers} workers)...",
            flush=True,
        )
        with concurrent.futures.ProcessPoolExecutor(
            max_workers=max_workers
        ) as executor:
            future_to_slug = {
                executor.submit(_process_guide_execution, task): task[0]
                for task in tasks
            }
            for future in concurrent.futures.as_completed(future_to_slug):
                slug = future_to_slug[future]
                _, cells, mode, errors = future.result()
                results[slug] = (cells, mode, errors)
                fig_total = sum(
                    len(c.outputs) for c in cells if c.kind == "code" and c.outputs
                )
                print(
                    f"[guides] {slug:20s} -> {fig_total:2d} figures ({mode})",
                    flush=True,
                )
    else:
        for task in tasks:
            slug, cells, mode, errors = _process_guide_execution(task)
            results[slug] = (cells, mode, errors)

    for entry in present_entries:
        slug = entry["slug"]
        cells, mode, errors = results[slug]

        if mode == "cached":
            cached_hits += 1
        elif mode == "live":
            executed_live += 1
        elif mode == "hybrid":
            harvested += 1
        elif mode == "partial":
            print(f"[guides] {slug}: partial execution (missing optional deps)")
        elif mode == "failed":
            print(f"[guides] {slug}: execution errors occurred")

        for err in errors:
            print(f"[guides] ERROR: {err}", flush=True)
            all_errors.append(err)

        # Assemble MDX document (share heading hierarchy and external targets across cells)
        extracted_title: str | None = None
        heading_levels: dict[tuple[str, bool], int] = {}
        ext_targets = extract_rst_ext_targets(
            "\n\n".join(c.source for c in cells if c.kind == "rst")
        )
        mdx_chunks: list[str] = []
        figure_count = 0

        for cell in cells:
            if cell.kind == "rst":
                md, title = rst_to_markdown(
                    cell.source,
                    ctx,
                    ext_targets=ext_targets,
                    mdx_safe=True,
                    strip_title=(extracted_title is None),
                    heading_levels=heading_levels,
                )
                if extracted_title is None and title:
                    extracted_title = title
                if md.strip():
                    mdx_chunks.append(md.strip())
            elif cell.kind == "markdown":
                mdx_chunks.append(cell.source.strip())
            elif cell.kind == "code":
                # Emit code cell as native Shiki Python fence
                code_fence = f"```python\n{cell.source}\n```"
                mdx_chunks.append(code_fence)
                if cell.stdout:
                    safe_out = cell.stdout.replace("```", "'''")
                    mdx_chunks.append(
                        f'<div class="uplt-cell-stdout">\n\n```text\n{safe_out}\n```\n\n</div>'
                    )
                if cell.outputs:
                    for fig in cell.outputs:
                        figure_count += 1
                        fig_src = fig["src"]
                        fig_fmt = fig["format"]
                        alt = f"Output figure {figure_count} for {extracted_title or entry['title']}"
                        mdx_chunks.append(
                            f"<FigureOutput src={json.dumps(fig_src)} alt={json.dumps(alt)} format={json.dumps(fig_fmt)} />"
                        )

        final_title = extracted_title or entry["title"]
        frontmatter = "\n".join(
            [
                "---",
                f"title: {_yaml_escape(final_title)}",
                f"description: {_yaml_escape(entry['description'])}",
                f"section: {_yaml_escape(entry['section'])}",
                f"order: {entry['order']}",
                f"slug: {_yaml_escape(slug)}",
                f"sourceFile: {_yaml_escape(f'docs/notebooks/{slug}.py')}",
                f"figureCount: {figure_count}",
                "---",
                "",
                'import FigureOutput from "../../components/FigureOutput.astro";',
                "",
                "",
            ]
        )

        mdx_body = frontmatter + "\n\n".join(mdx_chunks) + "\n"
        (CONTENT_GUIDES_DIR / f"{slug}.mdx").write_text(mdx_body, encoding="utf-8")

        manifest_out.append(
            {
                "slug": slug,
                "title": final_title,
                "description": entry["description"],
                "section": entry["section"],
                "order": entry["order"],
                "figure_count": figure_count,
                "mode": mode,
                "url": f"/guides/{slug}",
            }
        )
        if not use_parallel:
            print(
                f"[guides] {slug:20s} -> {figure_count:2d} figures ({mode})", flush=True
            )

    (GENERATED_DATA_DIR / "guides_index.json").write_text(
        json.dumps(manifest_out, indent=2),
        encoding="utf-8",
    )
    print(
        f"[guides] Built {len(manifest_out)} guides "
        f"(live={executed_live}, hybrid/harvest={harvested}, cached={cached_hits})"
    )
    if strict and all_errors:
        raise RuntimeError(
            "Guide execution failed in strict mode:\n  - " + "\n  - ".join(all_errors)
        )
    return manifest_out
