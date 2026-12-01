import json
import pytest
import io
from unittest.mock import patch, MagicMock

from codenav.cli import main

def run_cli(*args):
    stdout = io.StringIO()
    stderr = io.StringIO()
    with patch("sys.stdout", stdout), patch("sys.stderr", stderr):
        try:
            returncode = main(list(args))
        except SystemExit as e:
            returncode = e.code
    
    mock_res = MagicMock()
    mock_res.returncode = returncode
    mock_res.stdout = stdout.getvalue()
    mock_res.stderr = stderr.getvalue()
    return mock_res

@pytest.fixture
def mock_go_file(tmp_path):
    f = tmp_path / "main.go"
    f.write_text("""package main
func TopLevel() {}
func (s Service) Method() {}
type User struct {}
type Repo interface {}
type (
    A struct{}
    B interface{}
)
const (
    X = 1
)
var (
    Y = 2
)
""")
    return f

@pytest.fixture
def mock_py_file(tmp_path):
    f = tmp_path / "main.py"
    f.write_text("""class Service:
    def method(self):
        def nested():
            pass

async def run():
    pass
""")
    return f

def mock_ast_grep_scan_inline_go(*args, **kwargs):
    return [
        {"kind": "function_declaration", "text": "func TopLevel() {}", "range": {"start": {"line": 1}, "end": {"line": 1}, "byteOffset": {"start": 0, "end": 20}}},
        {"kind": "method_declaration", "text": "func (s Service) Method() {}", "range": {"start": {"line": 2}, "end": {"line": 2}, "byteOffset": {"start": 21, "end": 50}}},
        {"kind": "type_declaration", "text": "type User struct {}", "range": {"start": {"line": 3}, "end": {"line": 3}, "byteOffset": {"start": 51, "end": 70}}},
        {"kind": "type_declaration", "text": "type Repo interface {}", "range": {"start": {"line": 4}, "end": {"line": 4}, "byteOffset": {"start": 71, "end": 90}}},
    ], [], None

@patch("codenav.engines.outline.ast_grep_scan_inline", side_effect=mock_ast_grep_scan_inline_go)
def test_outline_go(mock_scan, mock_go_file):
    res = run_cli("outline-file", str(mock_go_file))
    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert data["ok"] is True
    
    kinds = [r.get("symbol_kind") for r in data["results"]]
    assert "function" in kinds
    assert "method" in kinds
    assert "struct" in kinds
    assert "interface" in kinds
    # depending on parser, it might have type_group, const_group, var_group or directly types
    assert any(k in ["type_group", "const_group", "var_group", "struct", "interface", "const", "var"] for k in kinds)

def mock_ast_grep_scan_inline_py(*args, **kwargs):
    if "ignored" in str(args[2] if len(args) > 2 else ""):
        return [
            {"kind": "function_definition", "text": "def func():", "range": {"start": {"line": 0}, "end": {"line": 0}, "byteOffset": {"start": 0, "end": 10}}}
        ], [], None
    return [
        {"kind": "class_definition", "text": "class Service:", "range": {"start": {"line": 0}, "end": {"line": 3}, "byteOffset": {"start": 0, "end": 100}}},
        {"kind": "function_definition", "text": "def method(self):", "range": {"start": {"line": 1}, "end": {"line": 3}, "byteOffset": {"start": 20, "end": 50}}},
        {"kind": "function_definition", "text": "async def run():", "range": {"start": {"line": 5}, "end": {"line": 6}, "byteOffset": {"start": 110, "end": 150}}},
    ], [], None

@patch("codenav.engines.outline.ast_grep_scan_inline", side_effect=mock_ast_grep_scan_inline_py)
def test_outline_py(mock_scan, mock_py_file):
    res = run_cli("outline-file", str(mock_py_file))
    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert data["ok"] is True
    
    kinds = [r.get("symbol_kind") for r in data["results"]]
    assert "class" in kinds
    assert "async_function" in kinds # async def run
    
    # check children
    class_node = next(r for r in data["results"] if r["symbol_kind"] == "class")
    assert "children" in class_node
    child_kinds = [c.get("symbol_kind") for c in class_node["children"]]
    assert "method" in child_kinds

def test_outline_ast_grep_unavailable(mock_go_file):
    with patch("codenav.engines.astgrep.get_ast_grep_cmd", return_value=None):
        res = run_cli("outline-file", str(mock_go_file), "--no-fallback")
        # Should fail when no fallback allowed
        assert res.returncode != 0
        data = json.loads(res.stdout)
        assert data["ok"] is False
        assert "error" in data
        assert "ast-grep" in data["error"].get("message", "").lower() or data["error"].get("code") == "AST_GREP_NOT_FOUND"

@patch("codenav.engines.outline.ast_grep_scan_inline", side_effect=mock_ast_grep_scan_inline_py)
def test_outline_ignored_bypass(mock_scan, tmp_path):
    f = tmp_path / "vendor" / "ignored.py"
    f.parent.mkdir()
    f.write_text("def func(): pass\n")
    
    # Normally vendor is ignored, but explicit outline-file should bypass it
    res = run_cli("outline-file", str(f))
    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert data["ok"] is True
    assert len(data["results"]) > 0
    assert data["results"][0]["name"] == "func"
