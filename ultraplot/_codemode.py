"""Code Mode SDK and execution engine for UltraPlot.

This module intentionally has zero dependency on the optional ``mcp`` package so
that both the Code Mode SDK and its subprocess executor can be used
and tested directly in any UltraPlot environment.

When invoked as ``python -m ultraplot._codemode``, it runs as the isolated
worker subprocess for :func:`execute`.
"""

from __future__ import annotations

import ast
import atexit
import base64
import builtins
import contextlib
import importlib
import inspect
import io
import json
import os
import pkgutil
import re
import shutil
import subprocess
import sys
import tempfile
import traceback
import warnings
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

PACKAGE_ROOT = Path(__file__).resolve().parent
REPO = Path(os.environ.get("ULTRAPLOT_REPO", PACKAGE_ROOT.parent)).resolve()
SOURCE_DOCS = REPO / "docs"
PACKAGED_DOCS = PACKAGE_ROOT / "_mcp_docs"


def _resolve_default_docs() -> Path:
    for env_var in ("ULTRAPLOT_CODEMODE_DOCS", "ULTRAPLOT_MCP_DOCS"):
        if env_var in os.environ:
            return Path(os.environ[env_var]).resolve()
    if SOURCE_DOCS.is_dir():
        return SOURCE_DOCS
    if PACKAGED_DOCS.is_dir():
        return PACKAGED_DOCS
    return SOURCE_DOCS


DOCS = _resolve_default_docs()

IGNORED_DOCS = {
    "whats_new.rst",
    "changelog.rst",
    "changes.rst",
}

IGNORED_DOC_DIRS = {
    "node_modules",
    "dist",
    ".astro",
    ".cache",
    ".opencode",
    "scripts",
    "public",
    "results",
    "_build",
    "__pycache__",
}

STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "different",
    "do",
    "does",
    "for",
    "from",
    "how",
    "i",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "per",
    "the",
    "to",
    "use",
    "using",
    "what",
    "when",
    "where",
    "which",
    "with",
}

PUBLIC_MODULES = (
    "ultraplot.ui",
    "ultraplot.figure",
    "ultraplot.gridspec",
    "ultraplot.axes",
    "ultraplot.constructor",
    "ultraplot.config",
    "ultraplot.colors",
    "ultraplot.ticker",
    "ultraplot.scale",
    "ultraplot.proj",
    "ultraplot.demos",
    "ultraplot.animation",
    "ultraplot.textalign",
    "ultraplot.utils",
)

# --- Sandbox policy ---------------------------------------------------------

MAX_CODE_BYTES = 32_768
MAX_STDOUT_CHARS = 32_000
MAX_RESULT_CHARS = 64_000
MAX_IMAGES = 3
MAX_IMAGE_BYTES = 512_000
MIN_TIMEOUT = 0.5
MAX_TIMEOUT = 60.0

ALLOWED_IMPORT_ROOTS = frozenset(
    {
        "ultraplot",
        "numpy",
        "matplotlib",
        "cycler",
        "pandas",
        "xarray",
        "scipy",
        "cartopy",
        "networkx",
        "pint",
        "mpltern",
        "pycirclize",
        "math",
        "cmath",
        "statistics",
        "datetime",
        "re",
        "json",
        "itertools",
        "functools",
        "collections",
        "textwrap",
        "decimal",
        "fractions",
        "random",
        "string",
        "typing",
        "dataclasses",
        "enum",
        "operator",
        "bisect",
        "heapq",
        "copy",
        "numbers",
        "pprint",
    }
)

BLOCKED_CALL_NAMES = frozenset(
    {
        "__import__",
        "breakpoint",
        "compile",
        "delattr",
        "eval",
        "exec",
        "getattr",
        "globals",
        "input",
        "locals",
        "memoryview",
        "open",
        "setattr",
        "vars",
    }
)

BLOCKED_ATTRS = frozenset(
    {
        "__base__",
        "__bases__",
        "__builtins__",
        "__class__",
        "__closure__",
        "__code__",
        "__dict__",
        "__func__",
        "__getattribute__",
        "__globals__",
        "__import__",
        "__init_subclass__",
        "__loader__",
        "__mro__",
        "__reduce__",
        "__reduce_ex__",
        "__self__",
        "__spec__",
        "__subclasses__",
        "__wrapped__",
        "f_back",
        "f_builtins",
        "f_code",
        "f_globals",
        "f_locals",
        "gi_code",
        "gi_frame",
        "cr_code",
        "cr_frame",
        "ag_code",
        "ag_frame",
        "tb_frame",
        "tb_next",
    }
)

SAFE_BUILTIN_NAMES = (
    "abs",
    "all",
    "any",
    "ascii",
    "bin",
    "bool",
    "bytearray",
    "bytes",
    "callable",
    "chr",
    "complex",
    "dict",
    "dir",
    "divmod",
    "enumerate",
    "filter",
    "float",
    "format",
    "frozenset",
    "hasattr",
    "hash",
    "hex",
    "id",
    "int",
    "isinstance",
    "issubclass",
    "iter",
    "len",
    "list",
    "map",
    "max",
    "min",
    "next",
    "object",
    "oct",
    "ord",
    "pow",
    "print",
    "range",
    "repr",
    "reversed",
    "round",
    "set",
    "slice",
    "sorted",
    "str",
    "sum",
    "tuple",
    "type",
    "zip",
    # Common exceptions
    "ArithmeticError",
    "AssertionError",
    "AttributeError",
    "Exception",
    "IndexError",
    "KeyError",
    "LookupError",
    "NotImplementedError",
    "RuntimeError",
    "StopIteration",
    "TypeError",
    "ValueError",
    "ZeroDivisionError",
)

SDK_CATALOG: list[dict[str, Any]] = [
    {
        "name": "api.search_docs(query, limit=8)",
        "category": "docs",
        "summary": "Search UltraPlot guides, docs, and gallery examples (excludes release notes).",
    },
    {
        "name": "api.read_doc(path, start_line=None, end_line=None)",
        "category": "docs",
        "summary": "Read a documentation or example file (optionally sliced by 1-based line range).",
    },
    {
        "name": "api.list_docs(pattern='')",
        "category": "docs",
        "summary": "List searchable documentation and example paths.",
    },
    {
        "name": "api.search_release_notes(query)",
        "category": "release_notes",
        "summary": "Search UltraPlot release notes for version history, changes, and deprecations.",
    },
    {
        "name": "api.get_api(symbol)",
        "category": "api",
        "summary": "Inspect live signature, docstring, source location, and public members of an UltraPlot symbol.",
    },
    {
        "name": "api.get_source(symbol, max_lines=None)",
        "category": "api",
        "summary": "Return Python source code for an UltraPlot symbol.",
    },
    {
        "name": "api.list_symbols(module=None, query='')",
        "category": "api",
        "summary": "List public UltraPlot classes, functions, and objects across modules.",
    },
    {
        "name": "api.rc_info(query='', limit=50)",
        "category": "rc",
        "summary": "Search UltraPlot and Matplotlib rc settings, defaults, descriptions, and dotless aliases.",
    },
    {
        "name": "api.aliases(query='', scope=None)",
        "category": "aliases",
        "summary": "Search canonical UltraPlot keyword aliases and rc dotless aliases.",
    },
    {
        "name": "api.list_colormaps(query='', kind='all', limit=50)",
        "category": "colormaps",
        "summary": "List registered colormaps ('cmap'), color cycles ('cycle'), or both ('all').",
    },
    {
        "name": "api.list_colors(query='', limit=50)",
        "category": "colors",
        "summary": "List registered UltraPlot/OpenColor/XKCD/CSS4 named colors with hex values.",
    },
    {
        "name": "api.list_projections(query='')",
        "category": "projections",
        "summary": "List PROJ projection shorthands, names, and cartopy availability.",
    },
    {
        "name": "api.list_scales(query='')",
        "category": "scales",
        "summary": "List registered axis scales and presets.",
    },
    {
        "name": "api.list_locators(query='')",
        "category": "locators",
        "summary": "List registered tick locators.",
    },
    {
        "name": "api.list_formatters(query='')",
        "category": "formatters",
        "summary": "List registered tick formatters.",
    },
    {
        "name": "api.list_norms(query='')",
        "category": "norms",
        "summary": "List registered colormap normalizers.",
    },
    {
        "name": "api.inspect_figures(fig=None)",
        "category": "plotting",
        "summary": "Return structured diagnostics (size, axes, titles, labels, limits, artists) for open figures.",
    },
    {
        "name": "api.render_figure(fig=None, fmt='png', dpi=100)",
        "category": "plotting",
        "summary": "Render a figure to base64 PNG or SVG text and attach it to the execution output.",
    },
]

SEARCH_CATEGORIES = (
    "all",
    "sdk",
    "docs",
    "release_notes",
    "api",
    "rc",
    "aliases",
    "colormaps",
    "cycles",
    "colors",
    "projections",
    "scales",
    "locators",
    "formatters",
    "norms",
)

# Shared ephemeral config directory reused across worker runs in one server process
# so Matplotlib/UltraPlot font caches are not rebuilt on every execution call.
_SHARED_CONFIG_DIR: Path | None = None


def _get_shared_config_dir() -> Path:
    global _SHARED_CONFIG_DIR
    if _SHARED_CONFIG_DIR is None or not _SHARED_CONFIG_DIR.is_dir():
        _SHARED_CONFIG_DIR = Path(tempfile.mkdtemp(prefix="ultraplot-codemode-cfg-"))
        atexit.register(shutil.rmtree, _SHARED_CONFIG_DIR, True)
    return _SHARED_CONFIG_DIR


# --- Text / documentation helpers ------------------------------------------


def _query_terms(query: str) -> list[str]:
    """Normalize a search query into meaningful terms."""
    terms = re.findall(r"\w+", query.lower())
    filtered = [term for term in terms if term not in STOPWORDS and len(term) > 1]
    return filtered or terms


def _text_files(docs_root: Path | None = None):
    """Yield searchable documentation files under ``docs_root``."""
    root = DOCS if docs_root is None else docs_root
    if not root.is_dir():
        return

    # Prune the Astro build and dependency trees before walking their contents.
    for folder, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in IGNORED_DOC_DIRS)
        for name in sorted(names):
            if name.lower() not in IGNORED_DOCS and name.endswith(
                (".rst", ".md", ".mdx", ".py")
            ):
                yield Path(folder) / name


class _ReleaseText(HTMLParser):
    """Extract the searchable text from a release in the Astro seed."""

    def __init__(self):
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def _release_body(release: dict[str, Any]) -> str:
    if release.get("body_md"):
        return release["body_md"]
    reader = _ReleaseText()
    reader.feed(release.get("body_html") or "")
    reader.close()
    return " ".join(" ".join(reader.parts).split())


def _score_document(
    text: str,
    query: str,
    terms: list[str],
    path: Path,
) -> float:
    """Calculate a simple relevance score."""
    lower = text.lower()
    query_lower = query.lower().strip()
    stem = path.stem.lower()

    score = 0.0
    matched_terms = 0

    if query_lower:
        score += lower.count(query_lower) * 50

    for term in terms:
        matches = re.findall(rf"\b{re.escape(term)}\w*\b", lower)
        occurrences = len(matches)
        if occurrences:
            matched_terms += 1
            score += occurrences
        if term in stem:
            score += 20

    score += matched_terms * 5
    if terms and matched_terms == len(terms):
        score += 20

    return score


def _best_match_position(
    text: str,
    query: str,
    terms: list[str],
) -> int:
    """Find a useful position for the returned snippet."""
    lower = text.lower()
    query_lower = query.lower().strip()

    if query_lower:
        position = lower.find(query_lower)
        if position >= 0:
            return position

    positions: list[int] = []
    for term in terms:
        for match in re.finditer(rf"\b{re.escape(term)}\w*\b", lower):
            positions.append(match.start())

    if not positions:
        return 0

    positions.sort()
    best_position = positions[0]
    best_count = 0
    window = 2000

    for position in positions:
        count = sum(position <= other <= position + window for other in positions)
        if count > best_count:
            best_count = count
            best_position = position

    return best_position


def _snippet(
    text: str,
    query: str,
    terms: list[str],
    *,
    before: int = 600,
    after: int = 2400,
) -> str:
    """Extract a relevant chunk from a documentation file."""
    position = _best_match_position(text, query, terms)
    start = max(0, position - before)
    end = min(len(text), position + after)

    result = text[start:end]
    if start:
        result = "...\n" + result
    if end < len(text):
        result += "\n..."
    return result


def _display_path(path: Path, docs_root: Path | None = None) -> str:
    """Return a stable user-facing documentation path."""
    root = DOCS if docs_root is None else docs_root
    relative = path.relative_to(root)
    return str(Path("docs") / relative)


def _resolve_doc_path(path: str, docs_root: Path | None = None) -> Path:
    """Resolve a user-facing documentation path confined inside ``docs_root``."""
    root = (DOCS if docs_root is None else docs_root).resolve()
    cleaned = path.strip()
    supplied = Path(cleaned)

    if supplied.parts and supplied.parts[0] == "docs":
        supplied = Path(*supplied.parts[1:])

    target = (root / supplied).resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise ValueError("Path must be inside the UltraPlot documentation.") from exc
    return target


def _ensure_ultraplot_initialized():
    """Import ultraplot and trigger lazy setup so registries are populated."""
    import ultraplot as uplt

    # Accessing rc initializes color/cmap/cycle registries cleanly once.
    _ = uplt.rc
    return uplt


def _parse_proj_doc_table() -> list[dict[str, Any]]:
    """Parse projection names and availability from ``ultraplot.Proj.__doc__``."""
    import ultraplot as uplt

    doc = inspect.getdoc(uplt.Proj) or ""
    rows: list[dict[str, Any]] = []
    for line in doc.splitlines():
        m = re.match(
            r"^\s*``'([^']+)'``\s+(.+?)\s{2,}([✓✗](?:\s*\(added\))?)\s{2,}([✓✗])\s*$",
            line,
        )
        if not m:
            continue
        key = m.group(1)
        raw_name = m.group(2).strip()
        name_m = re.match(r"^`([^`<]+?)\s*<[^<>]+>`__?$", raw_name)
        name = name_m.group(1).strip() if name_m else raw_name
        rows.append(
            {
                "key": key,
                "name": name,
                "cartopy": m.group(3).strip(),
                "basemap": m.group(4).strip(),
            }
        )
    return rows


# --- Code Mode SDK ----------------------------------------------------------


class UltraPlotCodeAPI:
    """Typed helper SDK exposed as ``api`` inside Code Mode ``execute`` scripts."""

    def __init__(
        self,
        docs_root: Path | None = None,
        *,
        rendered_images: list[dict[str, Any]] | None = None,
    ) -> None:
        self._docs_root = docs_root
        self._rendered_images = rendered_images if rendered_images is not None else []

    @property
    def _docs(self) -> Path:
        return DOCS if self._docs_root is None else self._docs_root

    def sdk_catalog(self) -> list[dict[str, Any]]:
        """Return the catalog of available Code Mode ``api`` helpers."""
        return [dict(item) for item in SDK_CATALOG]

    # --- Documentation & release notes ---

    def list_docs(self, pattern: str = "") -> list[str]:
        """List searchable documentation and example paths."""
        needle = pattern.strip().lower()
        paths = [_display_path(p, self._docs) for p in _text_files(self._docs)]
        if needle:
            paths = [p for p in paths if needle in p.lower()]
        return paths

    def search_docs(self, query: str, limit: int = 8) -> list[dict[str, Any]]:
        """Search UltraPlot documentation and examples (excluding release notes)."""
        query = query.strip()
        if not query:
            return []
        if not self._docs.is_dir():
            return [
                {
                    "error": "UltraPlot documentation is not installed.",
                    "docs_path": str(self._docs),
                }
            ]

        limit = max(1, min(int(limit), 20))
        terms = _query_terms(query)
        results: list[dict[str, Any]] = []

        for path in _text_files(self._docs):
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            score = _score_document(text, query, terms, path)
            if score <= 0:
                continue
            results.append(
                {
                    "path": _display_path(path, self._docs),
                    "score": score,
                    "content": _snippet(text, query, terms),
                }
            )

        results.sort(key=lambda item: item["score"], reverse=True)
        return results[:limit]

    def read_doc(
        self,
        path: str,
        *,
        start_line: int | None = None,
        end_line: int | None = None,
    ) -> str:
        """Read an UltraPlot documentation or example file inside ``docs/``."""
        target = _resolve_doc_path(path, self._docs)
        if not target.is_file():
            raise FileNotFoundError(path)
        if target.suffix.lower() not in {".py", ".rst", ".md", ".mdx", ".txt"}:
            raise ValueError(f"Unsupported documentation file type: {target.suffix}")

        text = target.read_text(encoding="utf-8", errors="replace")
        if start_line is None and end_line is None:
            return text

        lines = text.splitlines()
        start = max(1, int(start_line or 1)) - 1
        end = len(lines) if end_line is None else max(start, int(end_line))
        return "\n".join(lines[start:end])

    def search_release_notes(self, query: str) -> list[dict[str, Any]]:
        """Search UltraPlot release notes (``whats_new.rst`` or Astro seed JSON)."""
        query = query.strip()
        if not query:
            return []

        terms = _query_terms(query)
        rst_path = self._docs / "whats_new.rst"
        if rst_path.is_file():
            try:
                text = rst_path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                return []
            score = _score_document(text, query, terms, rst_path)
            if score <= 0:
                return []
            return [
                {
                    "path": _display_path(rst_path, self._docs),
                    "score": score,
                    "content": _snippet(text, query, terms, before=900, after=3200),
                }
            ]

        seed_path = self._docs / "src" / "data" / "whats_new_seed.json"
        if seed_path.is_file():
            try:
                releases = json.loads(seed_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                return []
            matches: list[dict[str, Any]] = []
            for rel in releases:
                blob = f"{rel.get('title', '')}\n{rel.get('date', '')}\n{_release_body(rel)}"
                score = _score_document(blob, query, terms, seed_path)
                if score > 0:
                    matches.append(
                        {
                            "path": _display_path(seed_path, self._docs),
                            "tag": rel.get("tag", ""),
                            "title": rel.get("title", ""),
                            "date": rel.get("date", ""),
                            "score": score,
                            "content": _snippet(
                                blob, query, terms, before=300, after=1200
                            ),
                        }
                    )
            matches.sort(key=lambda item: item["score"], reverse=True)
            return matches[:5]

        return []

    # --- Live Python API & source inspection ---

    def _resolve_symbol(self, symbol: str) -> tuple[str, Any]:
        symbol = symbol.strip()
        if symbol.startswith("symbol:"):
            symbol = symbol.removeprefix("symbol:").strip()
        if symbol != "ultraplot" and not symbol.startswith("ultraplot."):
            symbol = f"ultraplot.{symbol}"
        # Import the module before looking up its members. The public figure()
        # function shadows the figure module in older versions of pydoc.locate.
        try:
            return symbol, pkgutil.resolve_name(symbol)
        except (AttributeError, ImportError, ValueError):
            return symbol, None

    def get_api(self, symbol: str) -> dict[str, Any]:
        """Inspect a live UltraPlot Python object."""
        qualname, obj = self._resolve_symbol(symbol)
        if obj is None:
            return {"found": False, "symbol": qualname}

        try:
            unwrapped = inspect.unwrap(obj)
        except ValueError:
            unwrapped = obj

        try:
            signature = str(inspect.signature(unwrapped))
        except (TypeError, ValueError):
            signature = None

        try:
            source_file = inspect.getsourcefile(unwrapped)
        except TypeError:
            source_file = None

        try:
            source_line = inspect.getsourcelines(unwrapped)[1]
        except (OSError, TypeError, ValueError):
            source_line = None

        try:
            docstring = inspect.getdoc(obj)
        except Exception:
            docstring = None

        kind = (
            "class"
            if inspect.isclass(obj)
            else (
                "module"
                if inspect.ismodule(obj)
                else "function" if inspect.isroutine(obj) else "data"
            )
        )

        payload: dict[str, Any] = {
            "found": True,
            "symbol": qualname,
            "kind": kind,
            "signature": signature,
            "docstring": docstring,
            "source_file": source_file,
            "source_line": source_line,
        }
        if inspect.isclass(obj):
            own_methods = sorted(
                name
                for name, val in obj.__dict__.items()
                if not name.startswith("_")
                and (
                    callable(val)
                    or isinstance(val, (staticmethod, classmethod, property))
                )
            )
            payload["own_members"] = own_methods
        return payload

    def get_source(
        self,
        symbol: str,
        *,
        max_lines: int | None = None,
    ) -> dict[str, Any]:
        """Return source code for a live UltraPlot Python object."""
        qualname, obj = self._resolve_symbol(symbol)
        if obj is None:
            return {"found": False, "symbol": qualname}

        try:
            obj = inspect.unwrap(obj)
        except ValueError:
            pass

        try:
            source = inspect.getsource(obj)
        except (OSError, TypeError, ValueError):
            source = None

        if source is not None and max_lines is not None:
            lines = source.splitlines()
            if len(lines) > max_lines:
                source = (
                    "\n".join(lines[:max_lines])
                    + f"\n# ... ({len(lines) - max_lines} more lines truncated)"
                )

        try:
            source_file = inspect.getsourcefile(obj)
        except TypeError:
            source_file = None

        try:
            source_line = inspect.getsourcelines(obj)[1]
        except (OSError, TypeError, ValueError):
            source_line = None

        return {
            "found": True,
            "symbol": qualname,
            "source_file": source_file,
            "source_line": source_line,
            "source": source,
        }

    def list_symbols(
        self,
        module: str | None = None,
        query: str = "",
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """List public UltraPlot classes, functions, and objects."""
        modules: tuple[str, ...]
        if module:
            mod_name = (
                module if module.startswith("ultraplot.") else f"ultraplot.{module}"
            )
            modules = (mod_name,)
        else:
            modules = PUBLIC_MODULES

        needle = query.strip().lower()
        terms = _query_terms(query) if needle else []
        entries: list[dict[str, Any]] = []

        for mod_name in modules:
            try:
                mod = importlib.import_module(mod_name)
            except Exception:
                continue
            names = getattr(mod, "__all__", None) or [
                n for n in dir(mod) if not n.startswith("_")
            ]
            for name in names:
                if name.startswith("_") or not hasattr(mod, name):
                    continue
                obj = getattr(mod, name)
                qualname = f"{mod_name}.{name}"
                summary = (inspect.getdoc(obj) or "").splitlines()[0:1]
                summary_line = summary[0].strip() if summary else ""
                if needle:
                    haystack = f"{qualname} {summary_line}".lower()
                    if needle not in haystack and not all(t in haystack for t in terms):
                        continue
                kind = (
                    "class"
                    if inspect.isclass(obj)
                    else "function" if inspect.isroutine(obj) else "data"
                )
                entries.append(
                    {
                        "symbol": qualname,
                        "name": name,
                        "module": mod_name,
                        "kind": kind,
                        "summary": summary_line,
                    }
                )
                if len(entries) >= max(1, min(int(limit), 200)):
                    return entries
        return entries

    # --- Configuration, aliases, and registries ---

    def rc_info(self, query: str = "", limit: int = 50) -> list[dict[str, Any]]:
        """Search UltraPlot and Matplotlib rc settings, defaults, and descriptions."""
        _ensure_ultraplot_initialized()
        from matplotlib import rcParams
        from ultraplot.internals import rcsetup

        needle = query.strip().lower()
        terms = _query_terms(query) if needle else []
        limit = max(1, min(int(limit), 200))

        # Invert dotless alias map: canonical -> [aliases]
        aliases_by_key: dict[str, list[str]] = {}
        for alias, target in rcsetup._rc_nodots.items():
            if alias != target:
                aliases_by_key.setdefault(target, []).append(alias)

        scored: list[tuple[int, str, dict[str, Any]]] = []

        def _score_rc(key: str, key_aliases: list[str], desc: str) -> int:
            if not needle:
                return 1
            kl = key.lower()
            if kl == needle or any(a.lower() == needle for a in key_aliases):
                return 100
            if kl.startswith(needle):
                return 70
            if needle in kl:
                return 50
            if any(needle in a.lower() for a in key_aliases):
                return 30
            haystack = f"{kl} {' '.join(key_aliases)} {desc}".lower()
            if needle in haystack or (terms and all(t in haystack for t in terms)):
                return 10
            return 0

        for key, (default, _validator, desc) in rcsetup._rc_ultraplot_table.items():
            key_aliases = sorted(aliases_by_key.get(key, []))
            score = _score_rc(key, key_aliases, desc)
            if score <= 0:
                continue
            scored.append(
                (
                    score,
                    key,
                    {
                        "key": key,
                        "source": "ultraplot",
                        "default": repr(default),
                        "aliases": key_aliases,
                        "description": desc,
                    },
                )
            )

        if needle:
            for key, val in rcParams.items():
                if key in rcsetup._rc_ultraplot_table:
                    continue
                key_aliases = sorted(aliases_by_key.get(key, []))
                score = _score_rc(key, key_aliases, "")
                if score <= 0:
                    continue
                scored.append(
                    (
                        score,
                        key,
                        {
                            "key": key,
                            "source": "matplotlib",
                            "default": repr(val),
                            "aliases": key_aliases,
                            "description": "",
                        },
                    )
                )

        scored.sort(key=lambda item: (-item[0], item[1]))
        return [item[2] for item in scored[:limit]]

    def aliases(
        self,
        query: str = "",
        scope: str | None = None,
        limit: int = 80,
    ) -> list[dict[str, Any]]:
        """Search canonical UltraPlot keyword aliases and rc dotless aliases."""
        from ultraplot.internals import kwargs as ukwargs
        from ultraplot.internals import rcsetup

        needle = query.strip().lower()
        scope_filter = scope.strip().lower() if scope else None
        limit = max(1, min(int(limit), 300))
        results: list[dict[str, Any]] = []

        for reg_scope, mapping in ukwargs._alias_registry.items():
            if scope_filter and scope_filter not in reg_scope.lower():
                continue
            for canonical, alias_names in mapping.items():
                alias_list = list(alias_names)
                if needle:
                    haystack = f"{reg_scope} {canonical} {' '.join(alias_list)}".lower()
                    if needle not in haystack:
                        continue
                results.append(
                    {
                        "scope": reg_scope,
                        "canonical": canonical,
                        "aliases": alias_list,
                    }
                )
                if len(results) >= limit:
                    return results

        if not scope_filter or scope_filter == "rc":
            for alias, canonical in sorted(rcsetup._rc_nodots.items()):
                if alias == canonical:
                    continue
                if needle and needle not in f"rc {canonical} {alias}".lower():
                    continue
                results.append(
                    {
                        "scope": "rc",
                        "canonical": canonical,
                        "aliases": [alias],
                    }
                )
                if len(results) >= limit:
                    return results

        return results

    def list_colormaps(
        self,
        query: str = "",
        kind: str = "all",
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """List registered colormaps ('cmap'), color cycles ('cycle'), or both ('all')."""
        _ensure_ultraplot_initialized()
        from ultraplot import colors as pcolors

        needle = query.strip().lower()
        kind_norm = kind.strip().lower()
        limit = max(1, min(int(limit), 300))
        results: list[dict[str, Any]] = []

        for name in sorted(pcolors._cmap_database.keys()):
            cmap = pcolors._cmap_database[name]
            is_discrete = isinstance(cmap, pcolors.DiscreteColormap)
            entry_kind = "cycle" if is_discrete else "cmap"
            if kind_norm in ("cmap", "colormap", "continuous") and is_discrete:
                continue
            if kind_norm in ("cycle", "discrete") and not is_discrete:
                continue
            if needle and needle not in name.lower():
                continue
            results.append(
                {
                    "name": name,
                    "kind": entry_kind,
                    "class": type(cmap).__name__,
                    "N": getattr(cmap, "N", None),
                }
            )
            if len(results) >= limit:
                return results
        return results

    def list_colors(self, query: str = "", limit: int = 50) -> list[dict[str, Any]]:
        """List registered named colors with hex values and palette source."""
        _ensure_ultraplot_initialized()
        from matplotlib import colors as mcolors
        from ultraplot import colors as pcolors

        needle = query.strip().lower()
        limit = max(1, min(int(limit), 300))

        sources: list[tuple[str, dict[str, Any]]] = [
            ("opencolor", dict(getattr(pcolors, "COLORS_OPEN", {}))),
            ("xkcd", dict(getattr(pcolors, "COLORS_XKCD", {}))),
            ("css4", dict(mcolors.CSS4_COLORS)),
            ("base", dict(mcolors.BASE_COLORS)),
            ("tableau", dict(mcolors.TABLEAU_COLORS)),
            ("registered", dict(pcolors._color_database)),
        ]
        merged: dict[str, tuple[str, Any]] = {}
        for source_name, mapping in sources:
            for name, val in mapping.items():
                merged.setdefault(name, (source_name, val))

        results: list[dict[str, Any]] = []
        for name in sorted(merged.keys()):
            if needle and needle not in name.lower():
                continue
            source_name, val = merged[name]
            try:
                hex_val = mcolors.to_hex(val)
            except Exception:
                hex_val = str(val)
            results.append({"name": name, "hex": hex_val, "source": source_name})
            if len(results) >= limit:
                return results
        return results

    def list_projections(self, query: str = "") -> list[dict[str, Any]]:
        """List PROJ shorthands, names, and runtime cartopy availability."""
        from ultraplot import constructor

        needle = query.strip().lower()
        live_projs = dict(getattr(constructor, "PROJS", {}))
        rows = _parse_proj_doc_table()
        seen = set()
        results: list[dict[str, Any]] = []

        for row in rows:
            key = row["key"]
            seen.add(key)
            cls = live_projs.get(key)
            item = {
                **row,
                "installed_cartopy_class": cls.__name__ if cls is not None else None,
            }
            if needle and needle not in f"{key} {row['name']}".lower():
                continue
            results.append(item)

        for key, cls in sorted(live_projs.items()):
            if key in seen:
                continue
            if needle and needle not in f"{key} {cls.__name__}".lower():
                continue
            results.append(
                {
                    "key": key,
                    "name": cls.__name__,
                    "cartopy": "✓",
                    "basemap": "?",
                    "installed_cartopy_class": cls.__name__,
                }
            )
        return results

    def list_scales(self, query: str = "") -> list[dict[str, Any]]:
        """List registered axis scales and scale presets."""
        from ultraplot import constructor

        needle = query.strip().lower()
        results: list[dict[str, Any]] = []
        for key, cls in sorted(constructor.SCALES.items()):
            if needle and needle not in f"{key} {cls.__name__}".lower():
                continue
            results.append({"key": key, "kind": "scale", "target": cls.__name__})
        for key, spec in sorted(constructor.SCALES_PRESETS.items()):
            target = repr(spec)
            if needle and needle not in f"{key} {target}".lower():
                continue
            results.append({"key": key, "kind": "preset", "target": target})
        return results

    def list_locators(self, query: str = "") -> list[dict[str, Any]]:
        """List registered tick locators."""
        from ultraplot import constructor

        needle = query.strip().lower()
        results: list[dict[str, Any]] = []
        for key, cls in sorted(constructor.LOCATORS.items()):
            target = getattr(cls, "__name__", repr(cls))
            if needle and needle not in f"{key} {target}".lower():
                continue
            results.append({"key": key, "class": target})
        return results

    def list_formatters(self, query: str = "") -> list[dict[str, Any]]:
        """List registered tick formatters."""
        from ultraplot import constructor

        needle = query.strip().lower()
        results: list[dict[str, Any]] = []
        for key, val in sorted(constructor.FORMATTERS.items()):
            target = getattr(val, "__name__", repr(val))
            if needle and needle not in f"{key} {target}".lower():
                continue
            results.append({"key": key, "target": target})
        return results

    def list_norms(self, query: str = "") -> list[dict[str, Any]]:
        """List registered colormap normalizers."""
        from ultraplot import constructor

        needle = query.strip().lower()
        results: list[dict[str, Any]] = []
        for key, cls in sorted(constructor.NORMS.items()):
            target = getattr(cls, "__name__", repr(cls))
            if needle and needle not in f"{key} {target}".lower():
                continue
            results.append({"key": key, "class": target})
        return results

    # --- Live plot inspection & rendering ---

    def inspect_figures(self, fig: Any = None) -> list[dict[str, Any]]:
        """Inspect one figure or all currently open Matplotlib/UltraPlot figures."""
        import matplotlib.pyplot as plt

        if fig is not None:
            figs = [fig]
        else:
            figs = [plt.figure(num) for num in plt.get_fignums()]

        diagnostics: list[dict[str, Any]] = []
        for idx, f in enumerate(figs, start=1):
            try:
                f.canvas.draw()
            except Exception:
                pass
            size = tuple(round(float(v), 3) for v in f.get_size_inches())
            axes_info: list[dict[str, Any]] = []
            sup_x_map = getattr(f, "_supxlabel_dict", {}) or {}
            sup_y_map = getattr(f, "_supylabel_dict", {}) or {}
            for ax in f.axes:
                xlabel = (ax.get_xlabel() or "").strip()
                if not xlabel and ax in sup_x_map:
                    xlabel = (sup_x_map[ax].get_text() or "").strip()
                ylabel = (ax.get_ylabel() or "").strip()
                if not ylabel and ax in sup_y_map:
                    ylabel = (sup_y_map[ax].get_text() or "").strip()
                ax_info: dict[str, Any] = {
                    "type": type(ax).__name__,
                    "title": (ax.get_title() or "").strip(),
                    "xlabel": xlabel,
                    "ylabel": ylabel,
                    "xlim": [round(float(v), 4) for v in ax.get_xlim()],
                    "ylim": [round(float(v), 4) for v in ax.get_ylim()],
                    "lines": len(ax.lines),
                    "collections": len(ax.collections),
                    "patches": len(ax.patches),
                    "images": len(ax.images),
                    "texts": len(ax.texts),
                    "has_legend": ax.get_legend() is not None,
                }
                axes_info.append(ax_info)
            suptitle = (
                f._suptitle.get_text()
                if getattr(f, "_suptitle", None) is not None
                else ""
            )
            diagnostics.append(
                {
                    "figure_index": idx,
                    "type": type(f).__name__,
                    "figsize_in": list(size),
                    "dpi": float(f.dpi),
                    "suptitle": suptitle,
                    "axes_count": len(f.axes),
                    "legends_count": len(getattr(f, "legends", [])),
                    "axes": axes_info,
                }
            )
        return diagnostics

    def render_figure(
        self,
        fig: Any = None,
        *,
        fmt: str = "png",
        dpi: int = 100,
    ) -> dict[str, Any]:
        """Render a figure to PNG (base64) or SVG text and record it in execution output."""
        import matplotlib.pyplot as plt

        fmt_norm = fmt.strip().lower()
        if fmt_norm not in ("png", "svg"):
            raise ValueError("fmt must be 'png' or 'svg'.")
        dpi_clamped = max(50, min(int(dpi), 200))

        if fig is None:
            fignums = plt.get_fignums()
            if not fignums:
                raise RuntimeError("No open figures to render.")
            fig = plt.figure(fignums[-1])

        buf = io.BytesIO()
        fig.savefig(buf, format=fmt_norm, dpi=dpi_clamped, bbox_inches="tight")
        raw = buf.getvalue()
        if len(raw) > MAX_IMAGE_BYTES:
            raise ValueError(
                f"Rendered {fmt_norm} exceeds {MAX_IMAGE_BYTES} byte cap "
                f"({len(raw)} bytes); try a lower dpi."
            )

        size = [round(float(v), 3) for v in fig.get_size_inches()]
        entry: dict[str, Any] = {
            "figure_index": len(self._rendered_images) + 1,
            "format": fmt_norm,
            "figsize_in": size,
            "dpi": dpi_clamped,
            "bytes": len(raw),
        }
        if fmt_norm == "png":
            entry["data_base64"] = base64.b64encode(raw).decode("ascii")
        else:
            entry["svg"] = raw.decode("utf-8", errors="replace")

        if len(self._rendered_images) < MAX_IMAGES:
            self._rendered_images.append(entry)
        return entry


# --- Top-level Code Mode Tool 1: search -------------------------------------


def search(
    query: str = "",
    category: str = "all",
    limit: int = 10,
    *,
    docs_root: Path | None = None,
) -> dict[str, Any]:
    """Discover UltraPlot Code Mode helpers, docs, API symbols, rc settings, and registries."""
    cat = (category or "all").strip().lower()
    if cat not in SEARCH_CATEGORIES:
        return {
            "error": f"Unknown category {category!r}. Valid categories: {', '.join(SEARCH_CATEGORIES)}",
            "valid_categories": list(SEARCH_CATEGORIES),
        }

    limit = max(1, min(int(limit), 30))
    q = (query or "").strip()
    api = UltraPlotCodeAPI(docs_root=docs_root)

    if cat == "sdk" or (cat == "all" and not q):
        catalog = api.sdk_catalog()
        if q:
            ql = q.lower()
            catalog = [
                item
                for item in catalog
                if ql in item["name"].lower()
                or ql in item["summary"].lower()
                or ql in item["category"].lower()
            ]
        return {
            "query": q,
            "category": cat,
            "sdk": catalog[:limit] if q else catalog,
            "categories": list(SEARCH_CATEGORIES),
            "tip": (
                "Call execute(code=...) with Python using `api`, `uplt`, `np`, and `plt`. "
                "The final expression (or `result` variable) is returned as JSON."
            ),
        }

    if cat == "docs":
        return {"query": q, "category": cat, "results": api.search_docs(q, limit=limit)}
    if cat == "release_notes":
        return {
            "query": q,
            "category": cat,
            "results": api.search_release_notes(q)[:limit],
        }
    if cat == "api":
        return {
            "query": q,
            "category": cat,
            "results": api.list_symbols(query=q, limit=limit),
        }
    if cat == "rc":
        return {"query": q, "category": cat, "results": api.rc_info(q, limit=limit)}
    if cat == "aliases":
        return {"query": q, "category": cat, "results": api.aliases(q, limit=limit)}
    if cat == "colormaps":
        return {
            "query": q,
            "category": cat,
            "results": api.list_colormaps(q, kind="cmap", limit=limit),
        }
    if cat == "cycles":
        return {
            "query": q,
            "category": cat,
            "results": api.list_colormaps(q, kind="cycle", limit=limit),
        }
    if cat == "colors":
        return {
            "query": q,
            "category": cat,
            "results": api.list_colors(q, limit=limit),
        }
    if cat == "projections":
        return {
            "query": q,
            "category": cat,
            "results": api.list_projections(q)[:limit],
        }
    if cat == "scales":
        return {"query": q, "category": cat, "results": api.list_scales(q)[:limit]}
    if cat == "locators":
        return {"query": q, "category": cat, "results": api.list_locators(q)[:limit]}
    if cat == "formatters":
        return {"query": q, "category": cat, "results": api.list_formatters(q)[:limit]}
    if cat == "norms":
        return {"query": q, "category": cat, "results": api.list_norms(q)[:limit]}

    # category == "all" with non-empty query: return compact federated matches
    per_bucket = max(3, min(limit, 6))
    ql = q.lower()
    terms = _query_terms(q)
    sdk_hits = [
        item
        for item in api.sdk_catalog()
        if any(
            t in f"{item['name']} {item['summary']} {item['category']}".lower()
            for t in (terms or [ql])
        )
    ][:per_bucket]

    sections: dict[str, Any] = {}
    if sdk_hits:
        sections["sdk"] = sdk_hits

    docs_hits = [
        {"path": d["path"], "score": d["score"], "snippet": d["content"][:400]}
        for d in api.search_docs(q, limit=per_bucket)
        if "path" in d
    ]
    if docs_hits:
        sections["docs"] = docs_hits

    sym_hits = api.list_symbols(query=q, limit=per_bucket)
    if sym_hits:
        sections["api"] = sym_hits

    rc_hits = api.rc_info(q, limit=per_bucket)
    if rc_hits:
        sections["rc"] = rc_hits

    alias_hits = api.aliases(q, limit=per_bucket)
    if alias_hits:
        sections["aliases"] = alias_hits

    cmap_hits = api.list_colormaps(q, kind="all", limit=per_bucket)
    if cmap_hits:
        sections["colormaps"] = cmap_hits

    proj_hits = api.list_projections(q)[:per_bucket]
    if proj_hits:
        sections["projections"] = proj_hits

    return {
        "query": q,
        "category": "all",
        "sections": sections,
        "available_sdk": [item["name"] for item in SDK_CATALOG],
    }


# --- Sandbox validation & serialization -------------------------------------


class SandboxViolationError(ValueError):
    """Raised when submitted Code Mode Python violates sandbox policy."""


SAFE_DUNDER_ATTRS = frozenset(
    {
        "__all__",
        "__doc__",
        "__name__",
        "__version__",
    }
)


def validate_code(code: str) -> ast.Module:
    """Validate Python source against the Code Mode sandbox AST policy."""
    if not isinstance(code, str) or not code.strip():
        raise SandboxViolationError("Code must be a non-empty Python string.")
    if len(code.encode("utf-8")) > MAX_CODE_BYTES:
        raise SandboxViolationError(
            f"Code exceeds maximum allowed size of {MAX_CODE_BYTES} bytes."
        )

    try:
        tree = ast.parse(code, filename="<codemode>", mode="exec")
    except SyntaxError as exc:
        raise SandboxViolationError(
            f"SyntaxError at line {exc.lineno}: {exc.msg}"
        ) from exc

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".", 1)[0]
                if root not in ALLOWED_IMPORT_ROOTS:
                    raise SandboxViolationError(
                        f"Import of module {alias.name!r} is not allowed in the sandbox."
                    )
        elif isinstance(node, ast.ImportFrom):
            if node.level and node.level > 0:
                raise SandboxViolationError(
                    "Relative imports are not allowed in the sandbox."
                )
            mod = node.module or ""
            root = mod.split(".", 1)[0]
            if root not in ALLOWED_IMPORT_ROOTS:
                raise SandboxViolationError(
                    f"Import from module {mod!r} is not allowed in the sandbox."
                )
        elif isinstance(node, ast.Attribute):
            if node.attr in BLOCKED_ATTRS or (
                node.attr.startswith("__")
                and node.attr.endswith("__")
                and node.attr not in SAFE_DUNDER_ATTRS
            ):
                raise SandboxViolationError(
                    f"Access to attribute {node.attr!r} is not allowed in the sandbox."
                )
        elif isinstance(node, ast.Name):
            if node.id in BLOCKED_CALL_NAMES or node.id in BLOCKED_ATTRS:
                raise SandboxViolationError(
                    f"Reference to {node.id!r} is not allowed in the sandbox."
                )
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in BLOCKED_CALL_NAMES:
                raise SandboxViolationError(
                    f"Calling {node.func.id!r} is not allowed in the sandbox."
                )

    return tree


def _safe_import(
    name: str,
    globals_dict: dict[str, Any] | None = None,
    locals_dict: dict[str, Any] | None = None,
    fromlist: tuple[str, ...] = (),
    level: int = 0,
) -> Any:
    if level != 0:
        raise ImportError("Relative imports are not allowed in the sandbox.")
    root = name.split(".", 1)[0]
    if root not in ALLOWED_IMPORT_ROOTS:
        raise ImportError(f"Import of {name!r} is not allowed in the sandbox.")
    return builtins.__import__(name, globals_dict, locals_dict, fromlist, level)


def _safe_builtins() -> dict[str, Any]:
    allowed: dict[str, Any] = {
        name: getattr(builtins, name)
        for name in SAFE_BUILTIN_NAMES
        if hasattr(builtins, name)
    }
    allowed["__import__"] = _safe_import
    return allowed


def _to_json_safe(value: Any, *, depth: int = 0) -> Any:
    """Convert arbitrary Python objects into bounded JSON-serializable structures."""
    if depth > 6:
        return repr(value)[:200]
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, bytes):
        return f"<{len(value)} bytes>"
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for idx, (k, v) in enumerate(value.items()):
            if idx >= 200:
                out["..."] = f"{len(value) - 200} more entries truncated"
                break
            out[str(k)] = _to_json_safe(v, depth=depth + 1)
        return out
    if isinstance(value, (list, tuple, set, frozenset)):
        seq = list(value)
        items = [_to_json_safe(v, depth=depth + 1) for v in seq[:200]]
        if len(seq) > 200:
            items.append(f"... ({len(seq) - 200} more items truncated)")
        return items
    # Handle NumPy scalars / arrays cleanly without requiring numpy import
    type_mod = type(value).__module__
    if type_mod.startswith("numpy") and hasattr(value, "tolist"):
        try:
            shape = getattr(value, "shape", ())
            size = getattr(value, "size", 1)
            if size <= 100:
                return _to_json_safe(value.tolist(), depth=depth + 1)
            return {
                "type": f"{type_mod}.{type(value).__name__}",
                "shape": list(shape),
                "dtype": str(getattr(value, "dtype", "")),
            }
        except Exception:
            pass
    return repr(value)[:500]


def _truncate_text(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n... ({len(text) - limit} chars truncated)"


def _disable_network_sockets() -> None:
    """Block outbound/inbound network socket creation inside the worker."""
    import socket

    def _blocked_socket(*_args: Any, **_kwargs: Any) -> Any:
        raise PermissionError(
            "Network access is disabled inside the Code Mode sandbox."
        )

    # Lazy imports through Cartopy and pyproj load ssl, which subclasses
    # socket.socket. Preserve the type while rejecting socket construction.
    class _BlockedSocket(socket.socket):
        def __new__(cls, *args: Any, **kwargs: Any):
            return _blocked_socket(*args, **kwargs)

    socket.socket = _BlockedSocket  # type: ignore[assignment]
    socket.create_connection = _blocked_socket  # type: ignore[assignment]


def _apply_posix_limits(timeout: float) -> None:
    """Apply conservative CPU time limit on POSIX platforms."""
    try:
        import resource

        cpu_limit = max(2, int(timeout) + 2)
        resource.setrlimit(resource.RLIMIT_CPU, (cpu_limit, cpu_limit + 2))
    except Exception:
        pass


def _worker_warnings(records: list[warnings.WarningMessage], stderr: str) -> list[str]:
    """Collect warnings raised both in libraries and directly by the snippet."""
    messages = [f"{w.category.__name__}: {w.message}" for w in records]
    # CPython can fall back to stderr when a restricted frame cannot import
    # warnings. Match only diagnostics from the compiled snippet.
    messages.extend(re.findall(r"^<codemode>:\d+: (\w*Warning: .+)$", stderr, re.M))
    return list(dict.fromkeys(messages))[:30]


def _execute_in_worker(
    code: str,
    *,
    docs_root: Path | None = None,
    include_images: bool = False,
    timeout: float = 15.0,
) -> dict[str, Any]:
    """Execute validated Python code inside the current (worker) process."""
    tree = validate_code(code)

    _disable_network_sockets()
    _apply_posix_limits(timeout)

    import matplotlib

    matplotlib.use("Agg", force=True)
    import matplotlib.pyplot as plt
    import numpy as np
    import ultraplot as uplt

    rendered_images: list[dict[str, Any]] = []
    api = UltraPlotCodeAPI(docs_root=docs_root, rendered_images=rendered_images)

    # Split trailing expression so REPL-style scripts automatically return a value
    expr_code = None
    body_stmts = list(tree.body)
    if body_stmts and isinstance(body_stmts[-1], ast.Expr):
        last_expr = ast.Expression(body=body_stmts.pop().value)
        ast.fix_missing_locations(last_expr)
        expr_code = compile(last_expr, "<codemode>", "eval")

    exec_mod = ast.Module(body=body_stmts, type_ignores=[])
    ast.fix_missing_locations(exec_mod)
    exec_code = compile(exec_mod, "<codemode>", "exec")

    namespace: dict[str, Any] = {
        "__builtins__": _safe_builtins(),
        "__name__": "__codemode__",
        "api": api,
        "uplt": uplt,
        "ultraplot": uplt,
        "np": np,
        "plt": plt,
    }

    stdout_buf = io.StringIO()
    stderr_buf = io.StringIO()
    warn_list: list[warnings.WarningMessage] = []
    expr_value: Any = None

    try:
        with (
            contextlib.redirect_stdout(stdout_buf),
            contextlib.redirect_stderr(stderr_buf),
            warnings.catch_warnings(record=True) as warn_list,
        ):
            warnings.simplefilter("always")
            exec(exec_code, namespace, namespace)
            if expr_code is not None:
                expr_value = eval(expr_code, namespace, namespace)

        captured_warnings = _worker_warnings(warn_list, stderr_buf.getvalue())

        # Auto-inspect any open figures created by the snippet
        fignums = list(plt.get_fignums())
        figures = api.inspect_figures() if fignums else []

        if include_images and fignums and not rendered_images:
            for fnum in fignums[:MAX_IMAGES]:
                try:
                    api.render_figure(plt.figure(fnum), fmt="png", dpi=100)
                except Exception as exc:
                    captured_warnings.append(f"Image render skipped: {exc}")

        if expr_code is not None:
            final_result = expr_value
        elif "result" in namespace:
            final_result = namespace["result"]
        else:
            final_result = None

        safe_result = _to_json_safe(final_result)
        result_json = json.dumps(safe_result, ensure_ascii=False)
        if len(result_json) > MAX_RESULT_CHARS:
            safe_result = {
                "truncated": True,
                "preview": _truncate_text(result_json, MAX_RESULT_CHARS),
            }

        payload: dict[str, Any] = {
            "ok": True,
            "result": safe_result,
            "stdout": _truncate_text(stdout_buf.getvalue(), MAX_STDOUT_CHARS),
            "warnings": captured_warnings[:30],
            "figures": figures,
        }
        if rendered_images:
            payload["images"] = rendered_images
        return payload
    except Exception as exc:
        tb_lines = traceback.format_exception(type(exc), exc, exc.__traceback__)
        # Filter internal frames so errors point directly to user code
        user_tb = [
            ln for ln in tb_lines if "<codemode>" in ln or not ln.startswith("  File ")
        ]
        return {
            "ok": False,
            "error": f"{type(exc).__name__}: {exc}",
            "traceback": _truncate_text("".join(user_tb or tb_lines), 4000),
            "stdout": _truncate_text(stdout_buf.getvalue(), MAX_STDOUT_CHARS),
            "warnings": _worker_warnings(warn_list, stderr_buf.getvalue()),
        }
    finally:
        try:
            plt.close("all")
        except Exception:
            pass


# --- Top-level Code Mode Tool 2: execute ------------------------------------


def execute(
    code: str,
    timeout: float = 15.0,
    include_images: bool = False,
    *,
    docs_root: Path | None = None,
) -> dict[str, Any]:
    """Execute a Python snippet in a separate UltraPlot Code Mode worker."""
    try:
        validate_code(code)
    except SandboxViolationError as exc:
        return {
            "ok": False,
            "error": f"SandboxViolationError: {exc}",
            "stdout": "",
            "warnings": [],
        }

    clamped_timeout = max(MIN_TIMEOUT, min(float(timeout), MAX_TIMEOUT))
    resolved_docs = (DOCS if docs_root is None else docs_root).resolve()
    config_dir = _get_shared_config_dir()

    # Preserve PATH and Python environment while confining Matplotlib/UltraPlot config
    # and ensuring the active checkout is importable in the worker.
    env = os.environ.copy()
    env["MPLBACKEND"] = "Agg"
    env["MPLCONFIGDIR"] = str(config_dir / "matplotlib")
    env["XDG_CONFIG_HOME"] = str(config_dir / "xdg")
    env["ULTRAPLOT_CODEMODE_DOCS"] = str(resolved_docs)
    env["ULTRAPLOT_MCP_DOCS"] = str(resolved_docs)
    env["PYTHONNOUSERSITE"] = "0"
    (config_dir / "matplotlib").mkdir(parents=True, exist_ok=True)
    (config_dir / "xdg").mkdir(parents=True, exist_ok=True)

    repo_str = str(PACKAGE_ROOT.parent)
    existing_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = (
        f"{repo_str}{os.pathsep}{existing_pp}" if existing_pp else repo_str
    )

    request_payload = json.dumps(
        {
            "code": code,
            "include_images": bool(include_images),
            "timeout": clamped_timeout,
        }
    )

    with tempfile.TemporaryDirectory(prefix="ultraplot-codemode-run-") as workdir:
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "ultraplot._codemode"],
                input=request_payload,
                capture_output=True,
                text=True,
                cwd=workdir,
                env=env,
                timeout=clamped_timeout,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return {
                "ok": False,
                "error": f"TimeoutError: Execution exceeded {clamped_timeout:.1f}s limit.",
                "stdout": "",
                "warnings": [],
            }

    raw_out = proc.stdout.strip()
    if not raw_out:
        return {
            "ok": False,
            "error": (
                f"Worker exited with code {proc.returncode}: "
                + _truncate_text(proc.stderr.strip(), 1500)
            ),
            "stdout": "",
            "warnings": [],
        }

    # Parse last JSON line in case a C extension wrote directly to fd 1
    last_line = raw_out.splitlines()[-1]
    try:
        return json.loads(last_line)
    except json.JSONDecodeError:
        return {
            "ok": False,
            "error": "Worker returned non-JSON output.",
            "stdout": _truncate_text(raw_out, 2000),
            "warnings": [],
        }


def _worker_main() -> None:
    """Subprocess entrypoint reading a JSON execution request from stdin."""
    raw = sys.stdin.read()
    try:
        req = json.loads(raw)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid worker request: {exc}"}))
        return

    response = _execute_in_worker(
        req.get("code", ""),
        docs_root=_resolve_default_docs(),
        include_images=bool(req.get("include_images", False)),
        timeout=float(req.get("timeout", 15.0)),
    )
    print(json.dumps(response, ensure_ascii=False))


if __name__ == "__main__":
    _worker_main()
