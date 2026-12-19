"""Shared paths, environment setup, and helpers for the UltraPlot Astro docs pipeline."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

DOCS_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = DOCS_DIR.parent
SCRIPTS_DIR = DOCS_DIR / "scripts"
NOTEBOOKS_DIR = DOCS_DIR / "notebooks"
EXAMPLES_DIR = DOCS_DIR / "examples"
SRC_DIR = DOCS_DIR / "src"
CONTENT_DOCS_DIR = SRC_DIR / "content" / "docs"
CONTENT_GUIDES_DIR = SRC_DIR / "content" / "guides"
DATA_DIR = SRC_DIR / "data"
GENERATED_DATA_DIR = DATA_DIR / "generated"
PUBLIC_DIR = DOCS_DIR / "public"
GENERATED_PUBLIC_DIR = PUBLIC_DIR / "generated"
CACHE_DIR = DOCS_DIR / ".cache" / "docs-build"

GITHUB_REPO = "ultraplot/ultraplot"
# PRs can move the source files before the new paths exist on main.
GITHUB_REVISION = (
    os.getenv("READTHEDOCS_GIT_COMMIT_HASH") or os.getenv("GITHUB_SHA") or "main"
)
GITHUB_BLOB_BASE = f"https://github.com/{GITHUB_REPO}/blob/{GITHUB_REVISION}"


def ensure_writable_config_env() -> None:
    """Ensure Matplotlib and UltraPlot have writable config/cache directories."""
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))

    tmp_root = Path(tempfile.gettempdir()) / "ultraplot-docs-env"
    mpl_dir = tmp_root / "matplotlib"
    xdg_dir = tmp_root / "xdg"
    uplt_dir = xdg_dir / "ultraplot"

    def _is_writable_dir(path: Path) -> bool:
        try:
            path.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                dir=path,
                prefix=".uplt_docs_write_probe_",
                mode="w",
                encoding="utf-8",
                delete=True,
            ) as probe:
                probe.write("ok")
            return True
        except OSError:
            return False

    cur_mpl = (
        Path(os.environ["MPLCONFIGDIR"])
        if os.environ.get("MPLCONFIGDIR")
        else Path.home() / ".config" / "matplotlib"
    )
    if not _is_writable_dir(cur_mpl):
        mpl_dir.mkdir(parents=True, exist_ok=True)
        os.environ["MPLCONFIGDIR"] = str(mpl_dir)

    cur_xdg = (
        Path(os.environ["XDG_CONFIG_HOME"])
        if os.environ.get("XDG_CONFIG_HOME")
        else Path.home() / ".config"
    )
    if not _is_writable_dir(cur_xdg):
        for subfolder in ("", "cmaps", "cycles", "colors", "fonts"):
            (uplt_dir / subfolder).mkdir(parents=True, exist_ok=True)
        os.environ["XDG_CONFIG_HOME"] = str(xdg_dir)

    os.environ.setdefault("MPLBACKEND", "Agg")
    os.environ.setdefault("PYTHONWARNINGS", "ignore")


def configure_transparent_plotting() -> None:
    """Apply transparent figure/axes defaults so docs figures adapt to light/dark themes."""
    import logging
    import warnings

    import matplotlib as mpl

    for logger_name in ("matplotlib", "matplotlib.font_manager"):
        logger = logging.getLogger(logger_name)
        logger.setLevel(logging.ERROR)
        logger.propagate = False

    warnings.filterwarnings("ignore")

    mpl.rcParams["figure.facecolor"] = "none"
    mpl.rcParams["axes.facecolor"] = "none"
    mpl.rcParams["savefig.facecolor"] = "none"
    mpl.rcParams["savefig.edgecolor"] = "none"
    mpl.rcParams["docstring.hardcopy"] = True


def resolve_jobs(jobs: int | None = None) -> int:
    """Resolve worker count for parallel documentation execution.

    ``None`` or ``<= 0`` auto-detects the available CPU count (capped at 2 on
    Read the Docs' 2-vCPU/3 GB containers, and at 8 elsewhere to avoid
    excessive memory usage from concurrent Matplotlib workers).
    """
    if jobs is None or jobs <= 0:
        cap = 2 if os.environ.get("READTHEDOCS") == "True" else 8
        return max(1, min(os.cpu_count() or 1, cap))
    return max(1, int(jobs))


def ensure_dirs() -> None:
    """Create generated output directories."""
    for path in (
        CONTENT_DOCS_DIR,
        CONTENT_GUIDES_DIR,
        GENERATED_DATA_DIR,
        GENERATED_DATA_DIR / "api",
        GENERATED_PUBLIC_DIR / "guides",
        GENERATED_PUBLIC_DIR / "gallery",
        GENERATED_PUBLIC_DIR / "plot_types",
        GENERATED_PUBLIC_DIR / "drawio",
        GENERATED_PUBLIC_DIR / "why",
        PUBLIC_DIR / "downloads",
        CACHE_DIR,
    ):
        path.mkdir(parents=True, exist_ok=True)
