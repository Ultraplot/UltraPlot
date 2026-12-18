"""Build UltraPlot's visual Gallery from ``docs/examples/**/*.py`` for Astro.

Replaces ``sphinx-gallery`` with a fast, cached Python runner that keeps every
example script as a standalone executable ``.py`` file, renders transparent figures,
and outputs ``docs/src/data/generated/gallery.json`` plus static images.
"""

from __future__ import annotations

import ast
import concurrent.futures
import contextlib
import hashlib
import io
import json
import re
import shutil
from pathlib import Path
from typing import Any

from env_setup import (
    CACHE_DIR,
    DOCS_DIR,
    EXAMPLES_DIR,
    GENERATED_DATA_DIR,
    GENERATED_PUBLIC_DIR,
    GITHUB_BLOB_BASE,
    configure_transparent_plotting,
    ensure_dirs,
    ensure_writable_config_env,
    resolve_jobs,
)
from rst_to_md import LinkContext, rst_to_markdown

GALLERY_CATEGORIES: list[dict[str, str]] = [
    {
        "id": "layouts",
        "title": "Layouts & Subplots",
        "description": "Multi-panel grids, heterogeneous spans, shared axes, insets, and spanning labels.",
    },
    {
        "id": "legends_colorbars",
        "title": "Legends & Colorbars",
        "description": "Figure-level, panel-aligned, inset, and semantic colorbars and legends.",
    },
    {
        "id": "geo",
        "title": "Projections & Maps",
        "description": "Geographic projections, coastlines, tracks, vector fields, orthographic views, and choropleths.",
    },
    {
        "id": "plot_types",
        "title": "Plot Types",
        "description": "Specialized scientific charts: rainclouds, ridgelines, Taylor diagrams, chord diagrams, treemaps, and more.",
    },
    {
        "id": "colors",
        "title": "Colors & Colormaps",
        "description": "Perceptually uniform sequential, diverging, and cyclic colormaps and property cycles.",
    },
]

MAX_SVG_BYTES = 750_000
GALLERY_RENDER_VERSION = "svg-v2"


def _extract_docstring_and_code(path: Path) -> tuple[str, str, str]:
    """Return ``(title, description_rst, clean_code)`` from an example script."""
    raw = path.read_text(encoding="utf-8")
    doc = ""
    code_start = 0

    try:
        tree = ast.parse(raw)
        if (
            tree.body
            and isinstance(tree.body[0], ast.Expr)
            and isinstance(tree.body[0].value, ast.Constant)
            and isinstance(tree.body[0].value.value, str)
        ):
            doc = tree.body[0].value.value
            code_start = tree.body[0].end_lineno or 0
    except SyntaxError:
        pass

    lines = raw.splitlines()
    code_lines = lines[code_start:]
    # Strip sphinx-gallery metadata comments (e.g. `# sphinx_gallery_thumbnail_number = 2`)
    cleaned_code = "\n".join(
        ln for ln in code_lines if not ln.strip().startswith("# sphinx_gallery_")
    ).strip()

    # Extract title from RST docstring
    doc_lines = doc.strip().splitlines()
    title = path.stem.lstrip("0123456789_").replace("_", " ").title()
    body_lines = doc_lines
    for idx in range(len(doc_lines) - 1):
        cur = doc_lines[idx].strip()
        nxt = doc_lines[idx + 1].strip()
        if cur and len(nxt) >= 3 and len(set(nxt)) == 1 and nxt[0] in "=-~^#*":
            title = cur
            body_lines = doc_lines[:idx] + doc_lines[idx + 2 :]
            break

    return title, "\n".join(body_lines).strip(), cleaned_code


def _extract_summary(desc_md: str) -> str:
    """Return concise plain-text first sentence/paragraph for gallery cards."""
    for para in desc_md.split("\n\n"):
        p = para.strip()
        if (
            not p
            or p.startswith("#")
            or p.startswith("<")
            or p.startswith("*")
            or p.startswith("-")
        ):
            continue
        plain = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", p)
        plain = re.sub(r"`([^`]+)`", r"\1", plain)
        plain = re.sub(r"\*\*([^*]+)\*\*", r"\1", plain)
        plain = re.sub(r"\s+", " ", plain).strip()
        if len(plain) > 160:
            plain = plain[:157].rsplit(" ", 1)[0] + "…"
        return plain
    return ""


def _harvest_existing_gallery(
    category: str, stem: str, out_dir: Path
) -> list[dict[str, str]]:
    """Fallback to pre-rendered or previously cached gallery figures when optional deps are absent."""
    legacy_dirs = [
        DOCS_DIR / "gallery" / category / "images",
        CACHE_DIR / "legacy_gallery" / category / "images",
    ]
    found: list[Path] = []
    for img_dir in legacy_dirs:
        if not img_dir.is_dir():
            continue
        matches = sorted(img_dir.glob(f"sphx_glr_{stem}_*.png"))
        if matches:
            found = matches
            break

    if not found:
        # Also check earlier cached renders for this example (e.g. before render-version bumps)
        cat_cache = CACHE_DIR / "gallery" / category
        if cat_cache.is_dir():
            for d in sorted(cat_cache.glob(f"{stem}_*"), reverse=True):
                if not d.is_dir():
                    continue
                cached_figs = sorted(
                    p
                    for p in d.iterdir()
                    if p.is_file() and p.suffix.lower() in {".svg", ".png"}
                )
                if cached_figs:
                    found = cached_figs
                    break

    if not found:
        return []

    out_dir.mkdir(parents=True, exist_ok=True)
    figures: list[dict[str, str]] = []
    for idx, src in enumerate(found, start=1):
        ext = src.suffix.lower().lstrip(".") or "png"
        fname = f"fig_{idx:02d}.{ext}"
        shutil.copy2(src, out_dir / fname)
        figures.append(
            {
                "src": f"/generated/gallery/{category}/{stem}/{fname}",
                "format": ext,
            }
        )
    return figures


def _execute_example(
    path: Path, category: str, stem: str, out_dir: Path
) -> tuple[list[dict[str, str]], str | None]:
    """Execute a gallery example script and capture rendered figures."""
    import matplotlib.pyplot as plt
    import ultraplot as uplt

    configure_transparent_plotting()
    uplt.rc.reset()
    configure_transparent_plotting()
    plt.close("all")

    code = path.read_text(encoding="utf-8")
    ns: dict[str, Any] = {"__name__": "__main__", "__file__": str(path)}
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            exec(compile(code, str(path), "exec"), ns)
    except Exception as exc:
        plt.close("all")
        return [], f"{type(exc).__name__}: {exc}"

    fignums = list(plt.get_fignums())
    if not fignums:
        plt.close("all")
        return [], "Script produced no matplotlib figures"

    out_dir.mkdir(parents=True, exist_ok=True)
    figures: list[dict[str, str]] = []
    for idx, fignum in enumerate(fignums, start=1):
        fig = plt.figure(fignum)
        # Prefer transparent vector SVG for razor-sharp HiDPI rendering; fall back to
        # high-DPI (280 DPI) transparent PNG only when vector output exceeds MAX_SVG_BYTES.
        svg_name = f"fig_{idx:02d}.svg"
        svg_path = out_dir / svg_name
        use_svg = False
        try:
            fig.savefig(
                svg_path,
                format="svg",
                bbox_inches="tight",
                transparent=True,
            )
            if svg_path.is_file() and svg_path.stat().st_size <= MAX_SVG_BYTES:
                use_svg = True
            elif svg_path.is_file():
                svg_path.unlink()
        except Exception:
            if svg_path.is_file():
                svg_path.unlink()

        if use_svg:
            figures.append(
                {
                    "src": f"/generated/gallery/{category}/{stem}/{svg_name}",
                    "format": "svg",
                }
            )
        else:
            fname = f"fig_{idx:02d}.png"
            fig.savefig(
                out_dir / fname,
                format="png",
                dpi=280,
                bbox_inches="tight",
                transparent=True,
            )
            figures.append(
                {
                    "src": f"/generated/gallery/{category}/{stem}/{fname}",
                    "format": "png",
                }
            )

    plt.close("all")
    return figures, None


def _process_gallery_execution(
    task: tuple[str, Path, Path, Path, bool, bool, bool],
) -> tuple[str, str, list[dict[str, str]], str, str | None]:
    """Execute (or restore from cache) a single gallery example script."""
    (
        cat_id,
        script_path,
        out_dir,
        cache_dir,
        force_execute,
        execute,
        allow_legacy_fallback,
    ) = task
    ensure_writable_config_env()

    stem = script_path.stem
    digest = hashlib.sha256(
        GALLERY_RENDER_VERSION.encode("utf-8") + script_path.read_bytes()
    ).hexdigest()[:16]
    cache_meta = cache_dir / "gallery" / cat_id / f"{stem}_{digest}.json"
    cache_assets = cache_dir / "gallery" / cat_id / f"{stem}_{digest}"

    figures: list[dict[str, str]] = []
    mode = "live"
    err: str | None = None

    if not force_execute and cache_meta.is_file():
        figures = json.loads(cache_meta.read_text(encoding="utf-8"))
        out_dir.mkdir(parents=True, exist_ok=True)
        if cache_assets.is_dir():
            for f in cache_assets.iterdir():
                if f.is_file():
                    shutil.copy2(f, out_dir / f.name)
        mode = "cached"
    elif not execute:
        mode = "skipped"
    else:
        figures, err = _execute_example(script_path, cat_id, stem, out_dir)
        if figures:
            err = None
        elif allow_legacy_fallback:
            figures = _harvest_existing_gallery(cat_id, stem, out_dir)
            if figures:
                mode = "harvested"
                err = None
            else:
                mode = "failed"
        else:
            mode = "failed"

        if figures:
            cache_assets.mkdir(parents=True, exist_ok=True)
            for fig in figures:
                fname = Path(fig["src"]).name
                src_f = out_dir / fname
                if src_f.is_file():
                    shutil.copy2(src_f, cache_assets / fname)
            cache_meta.parent.mkdir(parents=True, exist_ok=True)
            cache_meta.write_text(json.dumps(figures, indent=2), encoding="utf-8")

    return cat_id, stem, figures, mode, err


def build_gallery(
    ctx: LinkContext,
    *,
    force_execute: bool = False,
    execute: bool = True,
    allow_legacy_fallback: bool = True,
    jobs: int = 1,
    strict: bool = False,
) -> dict[str, Any]:
    """Build all gallery categories, figures, and metadata JSON."""
    ensure_writable_config_env()
    ensure_dirs()

    categories_out: list[dict[str, Any]] = []
    all_items: list[dict[str, Any]] = []
    live_count = 0
    harvest_count = 0
    cached_count = 0
    failed_examples: list[str] = []

    category_scripts: list[tuple[dict[str, str], list[Path]]] = []
    tasks: list[tuple[str, Path, Path, Path, bool, bool, bool]] = []
    for cat in GALLERY_CATEGORIES:
        cat_id = cat["id"]
        cat_dir = EXAMPLES_DIR / cat_id
        if not cat_dir.is_dir():
            continue
        scripts = [p for p in sorted(cat_dir.glob("*.py")) if "sgskip" not in p.name]
        category_scripts.append((cat, scripts))
        for script_path in scripts:
            out_dir = GENERATED_PUBLIC_DIR / "gallery" / cat_id / script_path.stem
            tasks.append(
                (
                    cat_id,
                    script_path,
                    out_dir,
                    CACHE_DIR,
                    force_execute,
                    execute,
                    allow_legacy_fallback,
                )
            )

    worker_count = resolve_jobs(jobs)
    use_parallel = worker_count > 1 and len(tasks) > 1 and (execute or force_execute)
    results: dict[tuple[str, str], tuple[list[dict[str, str]], str, str | None]] = {}

    if use_parallel:
        max_workers = min(worker_count, len(tasks))
        print(
            f"[gallery] Building {len(tasks)} examples in parallel ({max_workers} workers)...",
            flush=True,
        )
        with concurrent.futures.ProcessPoolExecutor(
            max_workers=max_workers
        ) as executor:
            future_to_key = {
                executor.submit(_process_gallery_execution, task): (
                    task[0],
                    task[1].stem,
                )
                for task in tasks
            }
            for future in concurrent.futures.as_completed(future_to_key):
                cat_id, stem, figures, mode, err = future.result()
                results[(cat_id, stem)] = (figures, mode, err)
                print(
                    f"[gallery] {cat_id}/{stem:30s} -> {len(figures)} fig ({mode})",
                    flush=True,
                )
    else:
        for task in tasks:
            cat_id, stem, figures, mode, err = _process_gallery_execution(task)
            results[(cat_id, stem)] = (figures, mode, err)

    for cat, scripts in category_scripts:
        cat_id = cat["id"]
        cat_items: list[dict[str, Any]] = []
        for script_path in scripts:
            stem = script_path.stem
            title, desc_rst, code = _extract_docstring_and_code(script_path)
            desc_md, _ = (
                rst_to_markdown(desc_rst, ctx, mdx_safe=False)
                if desc_rst
                else ("", None)
            )
            summary = _extract_summary(desc_md)
            figures, mode, err = results[(cat_id, stem)]

            if mode == "cached":
                cached_count += 1
            elif mode == "live":
                live_count += 1
            elif mode == "harvested":
                harvest_count += 1
            elif mode == "failed":
                msg = f"{cat_id}/{stem}: {err or 'unknown execution error'}"
                failed_examples.append(msg)
                print(f"[gallery] ERROR: {msg}", flush=True)

            # Extract API methods referenced in code or docstring for badges
            referenced_apis = sorted(
                set(
                    re.findall(
                        r"PlotAxes\.([a-z_]+)", script_path.read_text(encoding="utf-8")
                    )
                )
            )

            item = {
                "slug": stem,
                "category": cat_id,
                "category_title": cat["title"],
                "title": title,
                "summary": summary,
                "description_md": desc_md.strip(),
                "code": code,
                "figures": figures,
                "thumbnail": figures[0]["src"] if figures else "",
                "source_path": f"docs/examples/{cat_id}/{script_path.name}",
                "source_url": f"{GITHUB_BLOB_BASE}/docs/examples/{cat_id}/{script_path.name}",
                "url": f"/gallery/{cat_id}/{stem}",
                "apis": referenced_apis,
                "mode": mode,
            }
            cat_items.append(item)
            all_items.append(item)
            if not use_parallel:
                print(
                    f"[gallery] {cat_id}/{stem:30s} -> {len(figures)} fig ({mode})",
                    flush=True,
                )

        categories_out.append(
            {
                **cat,
                "count": len(cat_items),
                "items": cat_items,
            }
        )

    payload = {
        "total": len(all_items),
        "categories": categories_out,
        "items": all_items,
    }
    (GENERATED_DATA_DIR / "gallery.json").write_text(
        json.dumps(payload, indent=2),
        encoding="utf-8",
    )
    print(
        f"[gallery] Built {len(all_items)} examples across {len(categories_out)} categories "
        f"(live={live_count}, harvested={harvest_count}, cached={cached_count})"
    )
    if strict and failed_examples:
        raise RuntimeError(
            "Gallery execution failed in strict mode:\n  - "
            + "\n  - ".join(failed_examples)
        )
    return payload
