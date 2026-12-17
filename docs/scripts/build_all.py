#!/usr/bin/env python3
"""Master Python-to-Astro documentation build pipeline for UltraPlot.

Runs without Sphinx, docutils, jupytext, or nbsphinx:
1. Introspects all 14 public UltraPlot modules -> JSON API docs + symbol index
2. Collects cross-reference anchors across all guides and prose pages
3. Builds dynamic datasets (rc table, plot types, draw.io cheatsheets, aliases,
   why comparisons, What's New) and converts static prose pages to Markdown
4. Executes & caches all 18 Jupytext guides -> Astro MDX + transparent figures
5. Executes & caches all gallery examples -> gallery JSON + figures
"""

from __future__ import annotations

import argparse
import time

from build_api import build_api
from build_extras import (
    build_aliases,
    build_cheatsheets,
    build_plot_types,
    build_prose_pages,
    build_rc_settings,
    build_whats_new,
    build_why_comparisons,
    collect_prose_anchors,
)
from build_gallery import build_gallery
from build_guides import build_guides, collect_guide_anchors
from env_setup import (
    GENERATED_DATA_DIR,
    ensure_dirs,
    ensure_writable_config_env,
    resolve_jobs,
)
from rst_to_md import LinkContext


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate Astro documentation data for UltraPlot."
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Force fresh Python execution of guides and gallery examples (bypass cache).",
    )
    parser.add_argument(
        "--no-execute",
        action="store_true",
        help="Skip executing plotting code cells, gallery scripts, and figure generators (fast CI/link-check mode).",
    )
    parser.add_argument(
        "--fetch-releases",
        action="store_true",
        help="Fetch latest release notes live from GitHub API.",
    )
    parser.add_argument(
        "--no-fallback",
        action="store_true",
        help="Disable harvesting legacy pre-executed notebook/gallery images on optional-dep failure.",
    )
    parser.add_argument(
        "-j",
        "--jobs",
        type=int,
        default=0,
        help="Parallel worker processes for executing guides, gallery examples, and comparisons (0 = auto, 1 = sequential).",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Fail with a non-zero exit code if any guide cell, gallery example, or comparison plot fails.",
    )
    parser.add_argument(
        "--skip-api", action="store_true", help="Skip API introspection."
    )
    parser.add_argument(
        "--skip-guides", action="store_true", help="Skip notebook guides."
    )
    parser.add_argument(
        "--skip-gallery", action="store_true", help="Skip gallery examples."
    )
    args = parser.parse_args()

    t0 = time.perf_counter()
    ensure_writable_config_env()
    ensure_dirs()

    anchors = {}
    anchors.update(collect_prose_anchors())
    anchors.update(collect_guide_anchors())

    if not args.skip_api:
        _, api_anchors = build_api(ref_anchors=anchors)
        anchors.update(api_anchors)
    else:
        api_anchors_path = GENERATED_DATA_DIR / "api_anchors.json"
        if api_anchors_path.is_file():
            import json

            anchors.update(json.loads(api_anchors_path.read_text(encoding="utf-8")))

    ctx = LinkContext.from_runtime(
        symbol_index_path=GENERATED_DATA_DIR / "symbol_index.json",
        ref_anchors=anchors,
    )

    execute_plots = not args.no_execute
    jobs = resolve_jobs(args.jobs) if execute_plots else 1
    if execute_plots:
        print(f"[build] Executing docs with {jobs} parallel worker(s)", flush=True)
    build_rc_settings(ctx)
    build_plot_types(execute=execute_plots, strict=args.strict)
    build_cheatsheets()
    build_aliases()
    build_why_comparisons(
        ctx,
        execute=execute_plots,
        force_execute=args.execute,
        allow_fallback=not args.no_fallback,
        jobs=jobs,
        strict=args.strict,
    )
    build_whats_new(fetch_online=args.fetch_releases)
    build_prose_pages(ctx)

    if not args.skip_guides:
        build_guides(
            ctx,
            force_execute=args.execute,
            execute=execute_plots,
            allow_ipynb_fallback=not args.no_fallback,
            jobs=jobs,
            strict=args.strict,
        )

    if not args.skip_gallery:
        build_gallery(
            ctx,
            force_execute=args.execute,
            execute=execute_plots,
            allow_legacy_fallback=not args.no_fallback,
            jobs=jobs,
            strict=args.strict,
        )

    elapsed = time.perf_counter() - t0
    print(f"[done] UltraPlot Astro docs data generated in {elapsed:.1f}s")


if __name__ == "__main__":
    main()
