"""UltraPlot Code Mode MCP server and CLI.

Instead of exposing many single-purpose MCP tools, this server implements the
Code Mode pattern with two tools:

1. ``search`` — discover Code Mode SDK helpers, documentation, API symbols,
   ``rc`` settings, keyword aliases, colormaps, cycles, colors, and registries.
2. ``execute`` — run short Python scripts inside an isolated sandboxed worker
   with ``api`` (the UltraPlot Code Mode SDK), ``uplt``, ``np``, and ``plt``
   pre-bound to compose multi-step lookups and run/validate live UltraPlot plots.
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from mcp.server import MCPServer
from mcp.types import ToolAnnotations

from ultraplot import _codemode as codemode

# stdout is reserved for MCP JSON-RPC when using the stdio transport.
logging.basicConfig(
    level=logging.INFO,
    stream=sys.stderr,
    format="%(asctime)s %(levelname)s %(message)s",
)

log = logging.getLogger("ultraplot-mcp")

PACKAGE_ROOT = codemode.PACKAGE_ROOT
REPO = codemode.REPO
SOURCE_DOCS = codemode.SOURCE_DOCS
PACKAGED_DOCS = codemode.PACKAGED_DOCS
DOCS: Path = codemode.DOCS


mcp = MCPServer(
    "UltraPlot",
    instructions="""
UltraPlot Code Mode server: two tools (`search` and `execute`) for working with
the installed UltraPlot plotting library.

Prefer UltraPlot-native idioms (e.g. `uplt.subplots`, `ax.format`, `fig.colorbar`,
`uplt.rc`) over verbose low-level Matplotlib boilerplate.

Workflow:
1. Call `search(query=..., category=...)` to discover available Code Mode `api`
   helpers, docs/examples, API symbols, `rc` settings, keyword aliases,
   colormaps, cycles, projections, scales, locators, formatters, and norms.
   Call `search()` with an empty query to list the full `api` SDK catalog.
2. Call `execute(code=...)` to run Python inside an isolated sandbox with `api`,
   `uplt` (`ultraplot`), `np` (`numpy`), and `plt` (`matplotlib.pyplot`) pre-bound.
   Batch multiple lookups in one call, or run an UltraPlot plotting snippet to
   validate it and inspect figure diagnostics (pass `include_images=True` or
   call `api.render_figure()` to capture PNG/SVG output).

The server operates against the UltraPlot version installed alongside it.
""".strip(),
)


@mcp.tool(
    annotations=ToolAnnotations(
        read_only_hint=True,
        idempotent_hint=True,
        open_world_hint=False,
    )
)
def search(
    query: str = "",
    category: str = "all",
    limit: int = 10,
) -> dict[str, Any]:
    """
    Discover UltraPlot Code Mode SDK helpers, docs, API symbols, rc settings,
    keyword aliases, colormaps, cycles, colors, projections, scales, locators,
    formatters, and normalizers.

    Pass an empty ``query`` (or ``category="sdk"``) to see the full ``api``
    helper catalog available inside ``execute``.

    Valid categories: ``all``, ``sdk``, ``docs``, ``release_notes``, ``api``,
    ``rc``, ``aliases``, ``colormaps``, ``cycles``, ``colors``, ``projections``,
    ``scales``, ``locators``, ``formatters``, ``norms``.
    """
    log.info("search: query=%r category=%r limit=%r", query, category, limit)
    return codemode.search(
        query=query,
        category=category,
        limit=limit,
        docs_root=DOCS,
    )


@mcp.tool(
    annotations=ToolAnnotations(
        read_only_hint=True,
        destructive_hint=False,
        open_world_hint=False,
    )
)
def execute(
    code: str,
    timeout: float = 15.0,
    include_images: bool = False,
) -> dict[str, Any]:
    """
    Execute Python inside an isolated, network-disabled UltraPlot sandbox.

    Pre-bound globals:
      - ``api``: UltraPlot Code Mode SDK (call ``search(category="sdk")`` for
        all methods: docs/release-notes search & read, ``get_api``,
        ``get_source``, ``list_symbols``, ``rc_info``, ``aliases``, colormap/
        color/projection/scale/locator/formatter/norm registries,
        ``inspect_figures``, and ``render_figure``).
      - ``uplt`` / ``ultraplot``, ``np`` (NumPy), and ``plt`` (Matplotlib Agg).

    The final expression (or a ``result`` variable) is returned as JSON along
    with captured ``stdout``, ``warnings``, and structured ``figures``
    diagnostics for any plots created. Set ``include_images=True`` to also
    attach rendered PNGs (base64).
    """
    log.info(
        "execute: len=%d timeout=%s include_images=%s",
        len(code),
        timeout,
        include_images,
    )
    return codemode.execute(
        code=code,
        timeout=timeout,
        include_images=include_images,
        docs_root=DOCS,
    )


def _mcp_server_command() -> list[str]:
    """Return a stable command MCP clients can use to launch this server."""
    for name in ("ultraplot-mcp", "ultraplot-codemode"):
        executable = shutil.which(name)
        if executable:
            return [str(Path(executable).resolve())]

    return [
        sys.executable,
        "-m",
        "ultraplot.mcp",
    ]


def install_codex() -> None:
    """Register the UltraPlot Code Mode MCP server with Codex."""
    codex = shutil.which("codex")
    if codex is None:
        raise RuntimeError(
            "Codex CLI was not found on PATH.\n"
            "Install Codex first, then run:\n\n"
            "    ultraplot-mcp install codex"
        )

    server_command = _mcp_server_command()
    command = [
        codex,
        "mcp",
        "add",
        "ultraplot",
        "--",
        *server_command,
    ]
    log.info("Registering UltraPlot Code Mode MCP with Codex: %s", " ".join(command))

    try:
        subprocess.run(command, check=True)
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(
            "Codex could not register the UltraPlot MCP.\n"
            "If an UltraPlot MCP entry already exists, remove or update "
            "that entry and try again."
        ) from exc

    print()
    print("UltraPlot Code Mode MCP registered with Codex.")
    print()
    print("Codex will launch:")
    print()
    print("    " + " ".join(server_command))
    print()
    print("Restart Codex, then use /mcp to verify the connection.")


def _print_help() -> None:
    print("""Usage:
  ultraplot-mcp
      Run the UltraPlot Code Mode MCP server over stdio.

  ultraplot-mcp search [QUERY] [--category CATEGORY] [--limit N]
      Discover UltraPlot Code Mode SDK helpers, docs, APIs, rc settings, or registries.

  ultraplot-mcp execute CODE [--timeout SECONDS] [--include-images]
      Execute Python in the isolated UltraPlot Code Mode sandbox (pass '-' to read stdin).

  ultraplot-mcp install codex
      Register the installed UltraPlot Code Mode MCP server with Codex.

Examples:
  ultraplot-mcp
  ultraplot-mcp search "shared colorbar"
  ultraplot-mcp execute "api.get_api('subplots')['signature']"
  ultraplot-mcp install codex
""")


def main() -> None:
    args = sys.argv[1:]

    if not args:
        mcp.run()
        return

    if args in (["-h"], ["--help"], ["help"]):
        _print_help()
        return

    if args == ["install", "codex"]:
        install_codex()
        return

    if args[0] == "search":
        parser = argparse.ArgumentParser(prog="ultraplot-mcp search")
        parser.add_argument("query", nargs="?", default="")
        parser.add_argument("--category", default="all")
        parser.add_argument("--limit", type=int, default=10)
        parsed = parser.parse_args(args[1:])
        print(
            json.dumps(
                search(parsed.query, category=parsed.category, limit=parsed.limit),
                indent=2,
                ensure_ascii=False,
            )
        )
        return

    if args[0] == "execute":
        parser = argparse.ArgumentParser(prog="ultraplot-mcp execute")
        parser.add_argument("code")
        parser.add_argument("--timeout", type=float, default=15.0)
        parser.add_argument("--include-images", action="store_true")
        parsed = parser.parse_args(args[1:])
        code = sys.stdin.read() if parsed.code == "-" else parsed.code
        result = execute(
            code,
            timeout=parsed.timeout,
            include_images=parsed.include_images,
        )
        print(json.dumps(result, indent=2, ensure_ascii=False))
        if not result.get("ok"):
            raise SystemExit(1)
        return

    print(f"Unknown command: {' '.join(args)}\n", file=sys.stderr)
    _print_help()
    raise SystemExit(2)


if __name__ == "__main__":
    main()
