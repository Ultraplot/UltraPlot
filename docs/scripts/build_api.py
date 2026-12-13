"""Introspect UltraPlot's Python API and generate structured JSON docs for Astro.

Replaces sphinx.ext.autodoc, sphinx.ext.napoleon, and sphinx-automodapi without any
Sphinx dependency. Respects ``_snippet_manager`` docstring substitutions and
``__ultraplot_doc_signature__`` compact signatures.
"""

from __future__ import annotations

import importlib
import inspect
import json
import re
from pathlib import Path
from typing import Any

from env_setup import (
    GENERATED_DATA_DIR,
    GITHUB_BLOB_BASE,
    REPO_ROOT,
    ensure_dirs,
    ensure_writable_config_env,
)
from rst_to_md import LinkContext, convert_inline_rst, rst_to_markdown

# Curated module groups matching the original docs/api.rst structure
API_GROUPS: list[dict[str, Any]] = [
    {
        "id": "figure",
        "title": "Figure class",
        "module": "ultraplot.figure",
        "description": "Top-level figure container with automatic physical sizing and panel layout.",
        "skip": [],
    },
    {
        "id": "gridspec",
        "title": "Grid classes",
        "module": "ultraplot.gridspec",
        "description": "Flexible subplot grids with physical spacing, heterogeneous spans, and batch formatting.",
        "skip": [],
    },
    {
        "id": "axes",
        "title": "Axes classes",
        "module": "ultraplot.axes",
        "description": "Cartesian, Polar, Geographic, Taylor, Three-dimensional, and shared plotting axes.",
        "skip": [],
    },
    {
        "id": "ui",
        "title": "Top-level functions",
        "module": "ultraplot.ui",
        "description": "Entry points for creating figures, subplots, and grids (figure, subplot, subplots).",
        "skip": [],
    },
    {
        "id": "animation",
        "title": "Animation tools",
        "module": "ultraplot.animation",
        "description": "Declarative animation helpers for multi-panel scientific figures.",
        "skip": [],
    },
    {
        "id": "config",
        "title": "Configuration tools",
        "module": "ultraplot.config",
        "description": "Unified Configurator (rc), inline backend configuration, and asset registration.",
        "skip": [],
    },
    {
        "id": "constructor",
        "title": "Constructor functions",
        "module": "ultraplot.constructor",
        "description": "Shorthand constructors for Colormap, Cycle, Norm, Locator, Formatter, Scale, and Proj.",
        "skip": [],
    },
    {
        "id": "ticker",
        "title": "Locators and formatters",
        "module": "ultraplot.ticker",
        "description": "Scientific tick locators and formatters including AutoFormatter and SigFigFormatter.",
        "skip": [],
    },
    {
        "id": "scale",
        "title": "Axis scale classes",
        "module": "ultraplot.scale",
        "description": "Custom axis scales: sine, latitude, cutoff, mercator, logit, inverse, and power.",
        "skip": [],
    },
    {
        "id": "colors",
        "title": "Colormaps and normalizers",
        "module": "ultraplot.colors",
        "description": "Perceptually uniform colormaps, discrete/segmented normalizers, and color databases.",
        "skip": [],
    },
    {
        "id": "proj",
        "title": "Projection classes",
        "module": "ultraplot.proj",
        "description": "Cartopy and Basemap projection subclasses with convenient defaults.",
        "skip": [],
    },
    {
        "id": "demos",
        "title": "Demo functions",
        "module": "ultraplot.demos",
        "description": "Built-in inspection plots for registered colormaps, cycles, colors, and fonts.",
        "skip": [],
    },
    {
        "id": "textalign",
        "title": "Text alignment",
        "module": "ultraplot.textalign",
        "description": "Automatic non-overlapping text annotation positioning.",
        "skip": [],
    },
    {
        "id": "utils",
        "title": "Miscellaneous functions",
        "module": "ultraplot.utils",
        "description": "Physical unit conversion, color luminance/saturation helpers, and array utilities.",
        "skip": ["shade", "saturate"],
    },
]

NUMPY_SECTIONS = {
    "parameters",
    "other parameters",
    "returns",
    "yields",
    "raises",
    "warns",
    "attributes",
    "methods",
    "see also",
    "notes",
    "references",
    "examples",
    "warnings",
}


def _expand_docstring(raw: str | None) -> str:
    """Expand UltraPlot snippet placeholders in a docstring."""
    if not raw:
        return ""
    from ultraplot.internals.docstring import _snippet_manager

    doc = inspect.cleandoc(raw)
    doc = re.sub(r"\\\n\s*", " ", doc)
    snippet_pattern = re.compile(r"%\(([^)]+)\)s")

    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        try:
            return str(_snippet_manager[key])
        except KeyError:
            return match.group(0)

    return snippet_pattern.sub(_replace, doc)


def _format_signature(obj: Any) -> tuple[str, str | None]:
    """Return ``(display_signature, full_signature_or_none)``."""
    marked = getattr(obj, "__ultraplot_doc_signature__", None)
    if marked is None and inspect.ismethod(obj):
        marked = getattr(obj.__func__, "__ultraplot_doc_signature__", None)
    if marked is None and inspect.isclass(obj):
        marked = getattr(obj.__init__, "__ultraplot_doc_signature__", None)

    full_sig: str | None = None
    try:
        sig = inspect.signature(obj)
        full_sig = str(sig)
    except (TypeError, ValueError):
        full_sig = None

    if marked is not None:
        return str(marked), full_sig if full_sig != str(marked) else None
    return full_sig or "", None


def _source_github_url(obj: Any) -> tuple[str | None, str | None]:
    """Return ``(github_url, rel_path_with_line)`` for an UltraPlot object."""
    target = obj
    if isinstance(obj, property):
        target = obj.fget
    elif inspect.ismethod(obj):
        target = obj.__func__
    try:
        target = inspect.unwrap(target)
    except Exception:
        pass
    try:
        file_path = Path(inspect.getsourcefile(target) or "").resolve()
        rel = file_path.relative_to(REPO_ROOT.resolve())
        _, lineno = inspect.getsourcelines(target)
        rel_str = rel.as_posix()
        return f"{GITHUB_BLOB_BASE}/{rel_str}#L{lineno}", f"{rel_str}:{lineno}"
    except Exception:
        return None, None


def _parse_numpy_sections(doc: str) -> dict[str, str]:
    """Split a NumPy-style docstring into named sections."""
    if not doc.strip():
        return {"body": ""}

    lines = doc.splitlines()
    sections: dict[str, list[str]] = {"body": []}
    current = "body"
    i = 0
    while i < len(lines):
        line = lines[i]
        if (
            i + 1 < len(lines)
            and line.strip()
            and re.match(r"^\s*-{3,}\s*$", lines[i + 1])
            and line.strip().lower() in NUMPY_SECTIONS
        ):
            current = line.strip().lower()
            sections.setdefault(current, [])
            i += 2
            continue
        sections.setdefault(current, []).append(line)
        i += 1

    return {k: "\n".join(v).strip() for k, v in sections.items() if "\n".join(v).strip()}


def _parse_param_list(section_text: str, ctx: LinkContext) -> list[dict[str, str]]:
    """Parse NumPy Parameters / Returns / Attributes section into structured items."""
    lines = section_text.splitlines()
    items: list[dict[str, str]] = []
    cur_name: str | None = None
    cur_type = ""
    cur_desc: list[str] = []

    def _flush() -> None:
        nonlocal cur_name, cur_type, cur_desc
        if cur_name is not None:
            desc_raw = "\n".join(cur_desc).strip()
            desc_md, _ = rst_to_markdown(desc_raw, ctx, mdx_safe=False) if desc_raw else ("", None)
            items.append(
                {
                    "name": cur_name.strip(),
                    "type": convert_inline_rst(cur_type.strip(), ctx, mdx_safe=False) if cur_type.strip() else "",
                    "description": desc_md.strip(),
                }
            )
        cur_name = None
        cur_type = ""
        cur_desc = []

    for line in lines:
        if line and not line.startswith(" ") and not line.startswith("\t"):
            # Only start a new parameter entry when the line looks like a valid NumPy
            # parameter header (`name : type`, `*args`, `**kwargs`, or `name1, name2`).
            # Prose paragraphs or continuation sentences without indentation belong to cur_desc.
            is_param_header = False
            name_part = ""
            type_part = ""
            if " : " in line:
                left, right = line.split(" : ", 1)
                # Reject prose lines whose left side contains RST roles or long sentences
                if ":" not in left and len(left) <= 95 and re.match(r"^[\w*,.\s`'\"/-]+$", left.strip()):
                    is_param_header = True
                    name_part, type_part = left.strip(), right.strip()
            elif line.endswith(":") and ":" not in line[:-1] and len(line) <= 70:
                left = line[:-1].strip()
                if re.match(r"^[\w*,.\s`'\"/-]+$", left):
                    is_param_header = True
                    name_part, type_part = left, ""
            elif re.match(r"^\*{0,2}[A-Za-z_][A-Za-z0-9_]*(?:\s*,\s*\*{0,2}[A-Za-z_][A-Za-z0-9_]*)*$", line.strip()):
                is_param_header = True
                name_part, type_part = line.strip(), ""

            if is_param_header:
                _flush()
                cur_name = name_part
                cur_type = type_part
            elif cur_name is not None:
                cur_desc.append(line.strip())
            else:
                # Leading note inside Parameters section before first param
                cur_name = "Note"
                cur_type = ""
                cur_desc.append(line.strip())
        else:
            stripped = line[4:] if line.startswith("    ") else line.lstrip()
            cur_desc.append(stripped)

    _flush()
    return items


def _parse_see_also(section_text: str, ctx: LinkContext) -> list[dict[str, str]]:
    """Parse NumPy See Also section into linked entries."""
    entries: list[dict[str, str]] = []
    for line in section_text.splitlines():
        s = line.strip()
        if not s:
            continue
        if " : " in s:
            left, desc = s.split(" : ", 1)
        else:
            left, desc = s, ""
        for token in [t.strip().strip("`") for t in left.split(",") if t.strip()]:
            url, label = ctx.resolve_py_symbol(token)
            entries.append(
                {
                    "name": label,
                    "qualname": token,
                    "url": url or "",
                    "description": convert_inline_rst(desc.strip(), ctx, mdx_safe=False) if desc else "",
                }
            )
    return entries


def _parse_docstring_structured(doc: str, ctx: LinkContext) -> dict[str, Any]:
    """Convert an expanded docstring into structured API documentation."""
    sections = _parse_numpy_sections(doc)
    body = sections.get("body", "")

    # Extract concise first paragraph as summary
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
    summary_raw = paragraphs[0] if paragraphs else ""
    summary_md = convert_inline_rst(" ".join(summary_raw.splitlines()), ctx, mdx_safe=False) if summary_raw else ""
    body_md, _ = rst_to_markdown(body, ctx, mdx_safe=False) if body else ("", None)

    notes_raw = sections.get("notes", "")
    notes_md, _ = rst_to_markdown(notes_raw, ctx, mdx_safe=False) if notes_raw else ("", None)

    warnings_raw = sections.get("warnings", "")
    warnings_md, _ = rst_to_markdown(warnings_raw, ctx, mdx_safe=False) if warnings_raw else ("", None)

    examples_raw = sections.get("examples", "")

    return {
        "summary": summary_md.strip(),
        "description": body_md.strip(),
        "parameters": _parse_param_list(sections["parameters"], ctx) if "parameters" in sections else [],
        "other_parameters": _parse_param_list(sections["other parameters"], ctx) if "other parameters" in sections else [],
        "returns": _parse_param_list(sections["returns"], ctx) if "returns" in sections else [],
        "yields": _parse_param_list(sections["yields"], ctx) if "yields" in sections else [],
        "raises": _parse_param_list(sections["raises"], ctx) if "raises" in sections else [],
        "attributes_doc": _parse_param_list(sections["attributes"], ctx) if "attributes" in sections else [],
        "see_also": _parse_see_also(sections["see also"], ctx) if "see also" in sections else [],
        "notes": notes_md.strip(),
        "warnings": warnings_md.strip(),
        "examples": examples_raw.strip(),
    }


def _get_public_members(module: Any, skip: list[str]) -> list[tuple[str, Any]]:
    """Return ordered list of public ``(name, obj)`` members for a module."""
    skip_set = set(skip)
    names = getattr(module, "__all__", None)
    if names is None:
        names = [n for n in dir(module) if not n.startswith("_")]

    members: list[tuple[str, Any]] = []
    seen: set[str] = set()
    for name in names:
        if name.startswith("_") or name in skip_set or name in seen:
            continue
        if not hasattr(module, name):
            continue
        seen.add(name)
        members.append((name, getattr(module, name)))
    return members


def _object_kind(obj: Any) -> str:
    if inspect.isclass(obj):
        return "class"
    if inspect.isroutine(obj):
        return "function"
    return "data"


def _collect_class_members(cls: type, ctx: LinkContext) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Collect public methods and properties/attributes defined on an UltraPlot class."""
    methods: list[dict[str, Any]] = []
    properties: list[dict[str, Any]] = []

    # Include members defined on this class and UltraPlot ancestor classes (exclude matplotlib builtins)
    seen: set[str] = set()
    uplt_mro = [c for c in cls.__mro__ if (getattr(c, "__module__", "") or "").startswith("ultraplot")]

    for owner in uplt_mro:
        inherited = owner is not cls
        for name, raw_attr in owner.__dict__.items():
            if name.startswith("_") or name in seen:
                continue
            seen.add(name)

            # Determine kind cleanly without invoking descriptors
            is_prop = isinstance(raw_attr, property)
            is_static = isinstance(raw_attr, staticmethod)
            is_classmethod = isinstance(raw_attr, classmethod)
            underlying = (
                raw_attr.fget
                if is_prop
                else raw_attr.__func__
                if (is_static or is_classmethod)
                else raw_attr
            )

            if is_prop:
                doc = _expand_docstring(raw_attr.__doc__ or getattr(underlying, "__doc__", None))
                parsed = _parse_docstring_structured(doc, ctx)
                src_url, src_label = _source_github_url(raw_attr)
                properties.append(
                    {
                        "name": name,
                        "inherited_from": owner.__name__ if inherited else None,
                        "source_url": src_url,
                        "source_label": src_label,
                        **parsed,
                    }
                )
            elif callable(underlying):
                doc = _expand_docstring(getattr(underlying, "__doc__", None))
                sig, full_sig = _format_signature(underlying)
                parsed = _parse_docstring_structured(doc, ctx)
                src_url, src_label = _source_github_url(underlying)
                methods.append(
                    {
                        "name": name,
                        "signature": sig,
                        "full_signature": full_sig,
                        "kind": "classmethod" if is_classmethod else "staticmethod" if is_static else "method",
                        "inherited_from": owner.__name__ if inherited else None,
                        "source_url": src_url,
                        "source_label": src_label,
                        **parsed,
                    }
                )

    # Sort own members first alphabetically, then inherited members alphabetically
    methods.sort(key=lambda m: (m["inherited_from"] is not None, m["name"].lower()))
    properties.sort(key=lambda p: (p["inherited_from"] is not None, p["name"].lower()))
    return methods, properties


def build_api() -> dict[str, dict[str, Any]]:
    """Introspect all UltraPlot modules and write API JSON artifacts.

    Returns the generated ``symbol_index`` for cross-referencing in guides and prose.
    """
    ensure_writable_config_env()
    ensure_dirs()

    # Pass 1: build complete symbol_index so cross-links resolve during Pass 2
    symbol_index: dict[str, dict[str, Any]] = {}
    loaded_groups: list[tuple[dict[str, Any], Any, list[tuple[str, Any]]]] = []

    for group in API_GROUPS:
        mod_name = group["module"]
        mod = importlib.import_module(mod_name)
        members = _get_public_members(mod, group.get("skip", []))
        loaded_groups.append((group, mod, members))

        symbol_index[mod_name] = {
            "url": f"/api#{group['id']}",
            "label": mod_name,
            "kind": "module",
        }

        for name, obj in members:
            qualname = f"{mod_name}.{name}"
            kind = _object_kind(obj)
            page_url = f"/api/{qualname}"
            symbol_index[qualname] = {"url": page_url, "label": name, "kind": kind}
            symbol_index.setdefault(f"ultraplot.{name}", {"url": page_url, "label": name, "kind": kind})

            # Also register class's actual defining module qualname if re-exported
            if inspect.isclass(obj):
                orig = f"{obj.__module__}.{obj.__name__}"
                symbol_index.setdefault(orig, {"url": page_url, "label": name, "kind": "class"})
                for owner in [c for c in obj.__mro__ if (getattr(c, "__module__", "") or "").startswith("ultraplot")]:
                    for m_name in owner.__dict__:
                        if m_name.startswith("_"):
                            continue
                        m_url = f"{page_url}#{m_name}"
                        symbol_index.setdefault(
                            f"{qualname}.{m_name}",
                            {"url": m_url, "label": f"{name}.{m_name}", "kind": "member"},
                        )
                        symbol_index.setdefault(
                            f"{owner.__module__}.{owner.__name__}.{m_name}",
                            {"url": m_url, "label": f"{owner.__name__}.{m_name}", "kind": "member"},
                        )
                        symbol_index.setdefault(
                            f"ultraplot.{name}.{m_name}",
                            {"url": m_url, "label": f"{name}.{m_name}", "kind": "member"},
                        )

    # Write symbol index immediately
    symbol_index_path = GENERATED_DATA_DIR / "symbol_index.json"
    symbol_index_path.write_text(json.dumps(symbol_index, indent=2), encoding="utf-8")

    # Pass 2: build full structured docs with live symbol cross-links
    ctx = LinkContext.from_runtime(symbol_index_path=symbol_index_path)

    api_index_groups: list[dict[str, Any]] = []
    total_symbols = 0

    for group, mod, members in loaded_groups:
        mod_name = group["module"]
        mod_doc = _expand_docstring(getattr(mod, "__doc__", None))
        mod_doc_md, _ = rst_to_markdown(mod_doc, ctx, mdx_safe=False) if mod_doc else ("", None)

        group_entries: list[dict[str, Any]] = []
        for name, obj in members:
            qualname = f"{mod_name}.{name}"
            kind = _object_kind(obj)
            sig, full_sig = _format_signature(obj) if kind in ("class", "function") else ("", None)
            src_url, src_label = _source_github_url(obj)

            # Combine class + __init__ docstrings like Sphinx autoclass_content = 'both'
            if kind == "class":
                cls_doc = _expand_docstring(getattr(obj, "__doc__", None))
                init_doc = ""
                if "__init__" in obj.__dict__:
                    init_doc = _expand_docstring(getattr(obj.__init__, "__doc__", None))
                combined_doc = "\n\n".join(p for p in (cls_doc, init_doc) if p)
                bases = [
                    {
                        "name": f"{b.__module__}.{b.__name__}",
                        "short": b.__name__,
                        "url": ctx.resolve_py_symbol(f"{b.__module__}.{b.__name__}")[0] or "",
                    }
                    for b in obj.__bases__
                    if b is not object
                ]
                methods, properties = _collect_class_members(obj, ctx)
            else:
                combined_doc = _expand_docstring(getattr(obj, "__doc__", None))
                bases = []
                methods = []
                properties = []

            parsed = _parse_docstring_structured(combined_doc, ctx)

            symbol_payload = {
                "qualname": qualname,
                "name": name,
                "module": mod_name,
                "group_id": group["id"],
                "group_title": group["title"],
                "kind": kind,
                "signature": sig,
                "full_signature": full_sig,
                "source_url": src_url,
                "source_label": src_label,
                "bases": bases,
                "methods": methods,
                "properties": properties,
                "repr": repr(obj)[:180] if kind == "data" else None,
                **parsed,
            }

            (GENERATED_DATA_DIR / "api" / f"{qualname}.json").write_text(
                json.dumps(symbol_payload, indent=2),
                encoding="utf-8",
            )
            total_symbols += 1

            group_entries.append(
                {
                    "qualname": qualname,
                    "name": name,
                    "kind": kind,
                    "signature": sig,
                    "summary": parsed["summary"],
                    "method_count": len(methods),
                    "property_count": len(properties),
                    "url": f"/api/{qualname}",
                }
            )

        api_index_groups.append(
            {
                "id": group["id"],
                "title": group["title"],
                "module": mod_name,
                "description": group["description"],
                "module_doc": mod_doc_md.strip(),
                "entries": group_entries,
            }
        )

    import ultraplot as uplt

    api_index = {
        "version": getattr(uplt, "__version__", "dev"),
        "total_symbols": total_symbols,
        "groups": api_index_groups,
    }
    (GENERATED_DATA_DIR / "api_index.json").write_text(
        json.dumps(api_index, indent=2),
        encoding="utf-8",
    )
    print(f"[api] Generated {total_symbols} API symbol pages across {len(api_index_groups)} modules")
    return symbol_index


if __name__ == "__main__":
    build_api()
