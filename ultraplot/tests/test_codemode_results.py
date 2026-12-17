"""Code Mode results as seen by a Python client, including size limits."""

import base64
import io
import json
import subprocess
from unittest.mock import Mock

import matplotlib.pyplot as plt
import numpy as np
import pytest

import ultraplot as uplt
from ultraplot import _codemode as codemode


@pytest.fixture
def worker(monkeypatch, tmp_path):
    # Only the subprocess owns process-wide socket settings and resource limits.
    # Exercise result handling here. test_codemode also runs the real subprocess.
    monkeypatch.setattr(codemode, "_disable_network_sockets", Mock())
    monkeypatch.setattr(codemode, "_apply_posix_limits", Mock())

    def run(code, **kwargs):
        return codemode._execute_in_worker(code, docs_root=tmp_path, **kwargs)

    return run


def test_results_use_last_expression_then_named_result(worker):
    out = worker("import math\nresult = 0\nprint('π')\nmath.sqrt(16)")
    assert out["ok"] and out["stdout"] == "π\n"
    assert out["result"] == 4
    assert worker("result = {'value': np.int32(12)}")["result"] == {"value": 12}
    assert worker("x = 5")["result"] is None


def test_result_array_summary_and_preview(worker, monkeypatch):
    out = worker("np.arange(100).reshape(10, 10)")
    assert out["result"] == np.arange(100).reshape(10, 10).tolist()
    out = worker("np.zeros((11, 10), dtype=np.float32)")
    assert out["result"] == {
        "type": "numpy.ndarray",
        "shape": [11, 10],
        "dtype": "float32",
    }
    monkeypatch.setattr(codemode, "MAX_STDOUT_CHARS", 4)
    monkeypatch.setattr(codemode, "MAX_RESULT_CHARS", 5)
    out = worker("print('abcdef')\n'abcdefgh'")
    assert out["stdout"] == "abcd\n... (3 chars truncated)"
    assert out["result"] == {
        "truncated": True,
        "preview": '"abcd\n... (5 chars truncated)',
    }


def test_results_bound_collections_and_preserve_json_types(tmp_path):
    result = codemode._to_json_safe(
        {0: tmp_path, 1: b"fig", 2: tuple(range(202)), 3: dict.fromkeys(range(201))}
    )
    assert json.loads(json.dumps(result)) == result
    assert result["0"] == str(tmp_path)
    assert result["1"] == "<3 bytes>"
    assert result["2"] == [*range(200), "... (2 more items truncated)"]
    assert result["3"] == {
        **dict.fromkeys(map(str, range(200))),
        "...": "1 more entries truncated",
    }
    loop = []
    loop.append(loop)
    assert len(json.dumps(codemode._to_json_safe(loop))) < 100


def test_worker_reports_traceback_and_closes_figures(worker):
    out = worker("fig, ax = uplt.subplot()\nprint('drawing')\nnp.sqrt(-1.0)\n1 / 0")
    assert not out["ok"]
    assert out["error"].startswith("ZeroDivisionError:")
    assert "<codemode>" in out["traceback"]
    assert out["stdout"] == "drawing\n"
    assert any("invalid value encountered" in w for w in out["warnings"])
    assert not plt.get_fignums()


def test_worker_summarizes_figures_and_deduplicates_warnings(worker):
    out = worker(
        "fig, ax = uplt.subplot(refwidth=2)\n"
        "ax.plot([0, 1], [1, 0], label='series')\n"
        "ax.format(title='Change', xlabel='Time', ylabel='Value')\n"
        "for _ in range(2):\n"
        "    np.sqrt(-1.0)\n"
        "result = api.render_figure(fmt='svg')['format']",
        include_images=True,
    )
    assert out["ok"] and out["result"] == "svg"
    assert sum("invalid value encountered" in w for w in out["warnings"]) == 1
    (image,) = out["images"]
    assert image["format"] == "svg" and "<svg" in image["svg"]
    assert len(image["svg"].encode()) == image["bytes"]
    (fig,) = out["figures"]
    (ax,) = fig["axes"]
    assert (ax["title"], ax["xlabel"], ax["ylabel"]) == ("Change", "Time", "Value")
    assert ax["lines"] == 1
    assert not plt.get_fignums()


def test_render_defaults_dpi_limits_and_byte_cap(monkeypatch):
    saved = []
    api = codemode.UltraPlotCodeAPI(rendered_images=saved)
    with pytest.raises(RuntimeError, match="No open figures"):
        api.render_figure()
    with pytest.raises(ValueError, match="fmt"):
        api.render_figure(fmt="pdf")
    fig, ax = uplt.subplot(refwidth=2)
    try:
        ax.plot([2, 1])
        monkeypatch.setattr(codemode, "MAX_IMAGES", 1)
        png = api.render_figure(fmt=" PNG ", dpi=20)
        assert png["dpi"] == 50
        raw = base64.b64decode(png["data_base64"])
        assert raw.startswith(b"\x89PNG\r\n\x1a\n") and len(raw) == png["bytes"]
        assert api.render_figure(fig, fmt="svg", dpi=900)["dpi"] == 200
        assert saved == [png]
        monkeypatch.setattr(codemode, "MAX_IMAGE_BYTES", 8)
        with pytest.raises(ValueError, match="byte cap"):
            api.render_figure(fig)
        assert saved == [png]
    finally:
        uplt.close(fig)


def test_failed_auto_render_preserves_results(worker, monkeypatch):
    monkeypatch.setattr(codemode, "MAX_IMAGE_BYTES", 8)
    out = worker("fig, ax = uplt.subplot(refwidth=2)\n42", include_images=True)
    assert out["ok"] and out["result"] == 42
    assert out["figures"][0]["axes_count"] == 1
    assert "images" not in out
    assert any("Image render skipped" in w for w in out["warnings"])
    assert not plt.get_fignums()


@pytest.mark.parametrize(
    "stdout, expected",
    [
        ("", "Worker exited with code 1: cannot initialize"),
        ("incomplete", "Worker returned non-JSON output."),
        ('library output\n{"ok": true, "result": 2}\n', None),
    ],
)
def test_worker_response_framing(monkeypatch, stdout, expected):
    completed = subprocess.CompletedProcess(
        [], 1 if expected else 0, stdout, "cannot initialize"
    )
    monkeypatch.setattr(codemode.subprocess, "run", Mock(return_value=completed))
    response = codemode.execute("1 + 1")
    if expected:
        assert not response["ok"] and response["error"] == expected
        assert response["stdout"] == stdout
    else:
        assert response == {"ok": True, "result": 2}


def test_incomplete_worker_request_reports_json_error(monkeypatch, capsys):
    monkeypatch.setattr(codemode.sys, "stdin", io.StringIO('{"code":'))
    codemode._worker_main()
    response = json.loads(capsys.readouterr().out)
    assert not response["ok"] and "Invalid worker request" in response["error"]
