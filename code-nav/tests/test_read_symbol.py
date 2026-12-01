"""Tests for the read-symbol command.

Covers: unique hit, ambiguous multi-hit, --kind disambiguation, not-found,
unsupported language, and content truncation. Mocks ast_grep_scan_inline so the
suite does not depend on a real ast-grep binary; one integration test runs
against the real binary when available.
"""

import io
import json
import shutil
from unittest.mock import MagicMock, patch

import pytest

from codenav.cli import main


def run_cli(*args):
    stdout = io.StringIO()
    stderr = io.StringIO()
    with patch("sys.stdout", stdout), patch("sys.stderr", stderr):
        try:
            returncode = main(list(args))
        except SystemExit as e:
            returncode = e.code
    res = MagicMock()
    res.returncode = returncode
    res.stdout = stdout.getvalue()
    res.stderr = stderr.getvalue()
    return res


@pytest.fixture
def py_file(tmp_path):
    f = tmp_path / "mod.py"
    f.write_text(
        "def alpha():\n"
        "    return 1\n"
        "\n"
        "def beta():\n"
        "    return 2\n"
    )
    return f


@pytest.fixture
def go_dup_file(tmp_path):
    f = tmp_path / "main.go"
    f.write_text(
        "package main\n"
        "\n"
        "type A struct{}\n"
        "type B struct{}\n"
        "\n"
        "func (a A) Process() string {\n"
        "\treturn \"a\"\n"
        "}\n"
        "\n"
        "func (b B) Process() string {\n"
        "\treturn \"b\"\n"
        "}\n"
    )
    return f


def _mock_py(*args, **kwargs):
    # Two top-level functions: alpha (lines 1-2), beta (lines 4-5)
    return [
        {"kind": "function_definition", "text": "def alpha():",
         "range": {"start": {"line": 0}, "end": {"line": 1}, "byteOffset": {"start": 0, "end": 25}}},
        {"kind": "function_definition", "text": "def beta():",
         "range": {"start": {"line": 3}, "end": {"line": 4}, "byteOffset": {"start": 27, "end": 52}}},
    ], [], None


def _mock_go_dup(*args, **kwargs):
    # Two methods named Process, different receivers
    return [
        {"kind": "method_declaration", "text": "func (a A) Process() string {",
         "range": {"start": {"line": 5}, "end": {"line": 7}, "byteOffset": {"start": 35, "end": 80}}},
        {"kind": "method_declaration", "text": "func (b B) Process() string {",
         "range": {"start": {"line": 9}, "end": {"line": 11}, "byteOffset": {"start": 82, "end": 127}}},
    ], [], None


@patch("codenav.engines.outline.ast_grep_scan_inline", side_effect=_mock_py)
def test_read_symbol_unique_hit(mock_scan, py_file):
    res = run_cli("read-symbol", str(py_file), "alpha")
    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert data["ok"] is True
    assert data["stats"]["returned"] == 1
    r = data["results"][0]
    assert r["name"] == "alpha"
    assert r["line"] == 1
    assert r["end_line"] == 2
    assert "def alpha():" in r["content"]
    assert "def beta" not in r["content"]
    assert r["content_truncated"] is False


@patch("codenav.engines.outline.ast_grep_scan_inline", side_effect=_mock_go_dup)
def test_read_symbol_ambiguous(mock_scan, go_dup_file):
    res = run_cli("read-symbol", str(go_dup_file), "Process")
    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert data["ok"] is True
    assert data["stats"]["returned"] == 2
    assert any("ambiguous" in w for w in data["warnings"])


@patch("codenav.engines.outline.ast_grep_scan_inline", side_effect=_mock_go_dup)
def test_read_symbol_disambiguate_by_line(mock_scan, go_dup_file):
    # --line near the second method should select exactly one
    res = run_cli("read-symbol", str(go_dup_file), "Process", "--line", "10")
    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert data["stats"]["returned"] == 1
    assert data["results"][0]["line"] == 10
    assert not any("ambiguous" in w for w in data["warnings"])


@patch("codenav.engines.outline.ast_grep_scan_inline", side_effect=_mock_py)
def test_read_symbol_not_found(mock_scan, py_file):
    res = run_cli("read-symbol", str(py_file), "does_not_exist")
    assert res.returncode == 2
    data = json.loads(res.stdout)
    assert data["ok"] is False
    assert data["error"]["code"] == "SYMBOL_NOT_FOUND"


def test_read_symbol_unsupported_language(tmp_path):
    f = tmp_path / "notes.txt"
    f.write_text("just some text\n")
    res = run_cli("read-symbol", str(f), "anything")
    assert res.returncode == 2
    data = json.loads(res.stdout)
    assert data["ok"] is False
    assert data["error"]["code"] == "UNSUPPORTED_LANGUAGE"


@patch("codenav.engines.outline.ast_grep_scan_inline", side_effect=_mock_py)
def test_read_symbol_truncation(mock_scan, py_file):
    res = run_cli("read-symbol", str(py_file), "alpha", "--max-content-chars", "5")
    assert res.returncode == 0
    data = json.loads(res.stdout)
    r = data["results"][0]
    assert r["content_truncated"] is True
    assert r["content_chars"] == 5
    assert data["stats"]["content_truncated_count"] == 1


@pytest.mark.skipif(
    not (shutil.which("sg") or shutil.which("ast-grep")),
    reason="requires real ast-grep binary",
)
def test_read_symbol_real_ast_grep(py_file):
    """Integration: real ast-grep parses the temp file end-to-end."""
    res = run_cli("read-symbol", str(py_file), "beta")
    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert data["ok"] is True
    assert data["results"][0]["name"] == "beta"
    assert "return 2" in data["results"][0]["content"]
