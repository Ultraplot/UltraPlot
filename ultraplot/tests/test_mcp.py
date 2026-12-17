"""Exercise the optional Code Mode MCP integration without modifying client configuration."""

import asyncio
import importlib
import json
import os
import subprocess
import sys
from unittest.mock import Mock

import pytest

sdk = pytest.importorskip("mcp.server")
if not hasattr(sdk, "MCPServer"):
    pytest.skip("MCP integration requires SDK 2.x", allow_module_level=True)
server = importlib.import_module("ultraplot.mcp")


@pytest.fixture
def docs(tmp_path, monkeypatch):
    root = tmp_path / "docs"
    root.mkdir()
    (root / "colorbars.rst").write_text("Shared colorbars\nUse a shared colorbar.")
    (root / "example.py").write_text("# A colorbar example")
    (root / "unrelated.md").write_text("Geographic projections")
    (root / "whats_new.rst").write_text("Added shared colorbars in version 2.6.")
    (root / "changelog.rst").write_text("shared colorbars " * 100)
    monkeypatch.setattr(server, "DOCS", root)
    return root


def test_search_tool_delegates_to_codemode(docs):
    sdk_res = server.search()
    assert sdk_res["category"] == "all"
    assert any("api.search_docs" in item["name"] for item in sdk_res["sdk"])

    doc_res = server.search("shared colorbars", category="docs")
    assert doc_res["results"][0]["path"] == "docs/colorbars.rst"


def test_execute_tool_runs_sandboxed_code(docs):
    res = server.execute(
        "hits = api.search_docs('shared colorbars'); "
        "sig = api.get_api('axes.Axes.format')['signature']; "
        "({'path': hits[0]['path'], 'has_sig': bool(sig)})"
    )
    assert res["ok"], res
    assert res["result"] == {"path": "docs/colorbars.rst", "has_sig": True}


@pytest.mark.parametrize("args", [["--help"], ["-h"], ["help"]])
def test_cli_help(args, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["ultraplot-mcp", *args])
    server.main()
    out = capsys.readouterr().out
    assert "Usage:" in out
    assert "search" in out
    assert "execute" in out


def test_cli_search_and_execute(docs, monkeypatch, capsys):
    monkeypatch.setattr(
        sys,
        "argv",
        ["ultraplot-mcp", "search", "shared colorbars", "--category", "docs"],
    )
    server.main()
    payload = json.loads(capsys.readouterr().out)
    assert payload["results"][0]["path"] == "docs/colorbars.rst"

    monkeypatch.setattr(
        sys, "argv", ["ultraplot-mcp", "execute", "api.get_api('subplots')['found']"]
    )
    server.main()
    exec_payload = json.loads(capsys.readouterr().out)
    assert exec_payload["ok"] is True
    assert exec_payload["result"] is True


def test_cli_execute_exits_nonzero_on_sandbox_error(docs, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["ultraplot-mcp", "execute", "import os"])
    with pytest.raises(SystemExit) as exc:
        server.main()
    assert exc.value.code == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is False
    assert "SandboxViolationError" in payload["error"]


def test_cli_rejects_unknown_command(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["ultraplot-mcp", "unknown"])
    with pytest.raises(SystemExit) as exc:
        server.main()
    assert exc.value.code == 2
    assert "Unknown command" in capsys.readouterr().err


def test_cli_runs_server(monkeypatch):
    run = Mock()
    monkeypatch.setattr(server.mcp, "run", run)
    monkeypatch.setattr(sys, "argv", ["ultraplot-mcp"])
    server.main()
    run.assert_called_once_with()


def test_cli_registers_codex(monkeypatch, capsys, tmp_path):
    codex = str(tmp_path / "codex")
    executable = str(tmp_path / "ultraplot-mcp")
    monkeypatch.setattr(
        server.shutil, "which", lambda name: codex if name == "codex" else executable
    )
    run = Mock()
    monkeypatch.setattr(server.subprocess, "run", run)
    monkeypatch.setattr(sys, "argv", ["ultraplot-mcp", "install", "codex"])
    server.main()
    run.assert_called_once_with(
        [codex, "mcp", "add", "ultraplot", "--", executable], check=True
    )
    assert "registered" in capsys.readouterr().out


def test_registration_requires_codex(monkeypatch):
    monkeypatch.setattr(server.shutil, "which", lambda name: None)
    with pytest.raises(RuntimeError, match="not found"):
        server.install_codex()


def test_registration_reports_failure(monkeypatch):
    monkeypatch.setattr(server.shutil, "which", lambda name: "/bin/" + name)
    monkeypatch.setattr(
        server.subprocess,
        "run",
        Mock(side_effect=subprocess.CalledProcessError(1, ["codex"])),
    )
    with pytest.raises(RuntimeError, match="could not register"):
        server.install_codex()


def test_fallback_launch_command_works(monkeypatch):
    monkeypatch.setattr(server.shutil, "which", lambda name: None)
    result = subprocess.run(
        [*server._mcp_server_command(), "--help"],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert "Usage:" in result.stdout


def test_stdio_client_exposes_only_codemode_tools_and_executes(docs):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def exercise():
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "ultraplot.mcp"],
            env={**os.environ, "ULTRAPLOT_MCP_DOCS": str(docs)},
        )
        async with stdio_client(params) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                listed = await session.list_tools()
                assert {tool.name for tool in listed.tools} == {
                    "search",
                    "execute",
                }
                annotations = {tool.name: tool.annotations for tool in listed.tools}
                assert annotations["search"].read_only_hint is True
                assert annotations["execute"].read_only_hint is False

                sdk_res = await session.call_tool("search", {})
                assert not sdk_res.is_error, sdk_res
                assert "api.inspect_figures" in json.dumps(sdk_res.model_dump())

                search_res = await session.call_tool(
                    "search", {"query": "shared colorbars", "category": "docs"}
                )
                assert not search_res.is_error, search_res
                assert "docs/colorbars.rst" in json.dumps(search_res.model_dump())

                exec_res = await session.call_tool(
                    "execute",
                    {
                        "code": (
                            "fig, ax = uplt.subplots(refwidth=2.5)\n"
                            "ax.plot([0, 1], [1, 2])\n"
                            "ax.format(title='Stdio Plot')\n"
                            "({'doc': api.read_doc('docs/colorbars.rst', start_line=1, end_line=1), "
                            "'sig': bool(api.get_api('axes.Axes.format')['signature'])})"
                        ),
                    },
                )
                assert not exec_res.is_error, exec_res
                dumped = json.dumps(exec_res.model_dump())
                assert "Shared colorbars" in dumped
                assert "Stdio Plot" in dumped

                blocked = await session.call_tool("execute", {"code": "import os"})
                assert not blocked.is_error
                assert "SandboxViolationError" in json.dumps(blocked.model_dump())

    asyncio.run(asyncio.wait_for(exercise(), timeout=60))
