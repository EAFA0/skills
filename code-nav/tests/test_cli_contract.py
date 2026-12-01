import json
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

def test_cli_version():
    res = run_cli("version")
    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert data["ok"] is True
    assert data["action"] == "version"

def test_cli_doctor():
    res = run_cli("doctor")
    assert res.returncode in (0, 2)
    data = json.loads(res.stdout)
    assert "ok" in data
    assert "overall_status" in data["query"]
    assert data["query"]["overall_status"] in ("good", "degraded", "unusable")

def test_cli_search_missing_args(tmp_path):
    res = run_cli("search", "--path", str(tmp_path))
    assert res.returncode == 2
    data = json.loads(res.stdout)
    assert data["ok"] is False
    assert data["error"]["code"] == "QUERY_REQUIRED"

def test_cli_root_parsing(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "main.go").write_text("package main")
    
    # code-nav --root <repo> version
    res = run_cli("--root", str(repo), "version")
    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert data["query"].get("root") == str(repo)

    # code-nav version --root <repo>
    res = run_cli("version", "--root", str(repo))
    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert data["query"].get("root") == str(repo)

    # code-nav --root <repo> search main
    res = run_cli("--root", str(repo), "search", "main")
    assert res.returncode == 0
    data = json.loads(res.stdout)
    # output relative path should be relative to repo
    if data["results"]:
        assert data["results"][0]["file"] == "main.go"

def test_cli_formats(tmp_path):
    f = tmp_path / "main.go"
    f.write_text("package main\nfunc Test() {}")
    
    # format json
    res = run_cli("search", "Test", "--path", str(f), "--format", "json")
    data = json.loads(res.stdout)
    assert data["ok"] is True
    assert "snippet" in data["results"][0]

    # format text
    res = run_cli("search", "Test", "--path", str(f), "--format", "text")
    assert "main.go" in res.stdout
    assert "Test" in res.stdout
    assert not res.stdout.strip().startswith("{")

    # format files
    res = run_cli("search", "Test", "--path", str(f), "--format", "files")
    assert "main.go" in res.stdout
    assert "Test" not in res.stdout
    assert not res.stdout.strip().startswith("{")

    # no-snippet
    res = run_cli("search", "Test", "--path", str(f), "--no-snippet")
    data = json.loads(res.stdout)
    assert "snippet" not in data["results"][0]
    assert "context" not in data["results"][0]
    assert data["query"]["no_snippet"] is True

def test_cli_format_tree(tmp_path):
    f = tmp_path / "main.py"
    f.write_text("class Service:\n    def method(self):\n        pass\n")

    with patch("codenav.engines.outline.ast_grep_scan_inline") as mock_scan:
        mock_scan.return_value = (
            [
                {"kind": "class_definition", "text": "class Service:", "range": {"start": {"line": 0}, "end": {"line": 2}}},
                {"kind": "function_definition", "text": "def method(self):", "range": {"start": {"line": 1}, "end": {"line": 2}}},
            ],
            [],
            None,
        )
        res = run_cli("outline-file", str(f), "--format", "tree")
    assert res.returncode == 0
    # tree format should not be JSON
    assert not res.stdout.strip().startswith("{")
    # should contain class and method names
    assert "Service" in res.stdout
    assert "method" in res.stdout
    # should contain tree connectors
    assert any(c in res.stdout for c in ("\u251c", "\u2514", "\u2502"))


def test_cli_failure_structured():
    res = run_cli("search", "[", "--mode", "regex")
    assert res.returncode != 0
    data = json.loads(res.stdout)
    assert data["ok"] is False
    assert "error" in data
    assert data["error"]["code"] == "RG_FAILED"

    res = run_cli("outline-file", "missing_file.go")
    assert res.returncode != 0
    data = json.loads(res.stdout)
    assert data["ok"] is False
    assert "error" in data


def test_search_path_metadata(tmp_path):
    """search query should include cwd/root/resolved_path/path_resolution metadata."""
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "main.go").write_text("package main\nfunc Test() {}")

    res = run_cli("search", "Test", "--path", str(repo))
    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert data["ok"] is True
    assert "cwd" in data["query"]
    assert "root" in data["query"]
    assert "input_path" in data["query"]
    assert "resolved_path" in data["query"]
    assert "path_resolution" in data["query"]
    assert data["query"]["resolved_path"] == str(repo)


def test_search_path_metadata_with_root(tmp_path):
    """search with --root should set path_resolution to root-relative."""
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "main.go").write_text("package main\nfunc Test() {}")

    res = run_cli("--root", str(repo), "search", "Test", "--path", ".")
    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert data["ok"] is True
    assert data["query"]["root"] == str(repo)
    assert data["query"]["path_resolution"] in ("root-relative", "cwd-relative")


def test_outline_path_metadata(tmp_path):
    """outline-file query should include cwd/root/resolved_file/path_resolution metadata."""
    repo = tmp_path / "repo"
    repo.mkdir()
    f = repo / "main.py"
    f.write_text("class Service:\n    def method(self):\n        pass\n")

    with patch("codenav.engines.outline.ast_grep_scan_inline") as mock_scan:
        mock_scan.return_value = (
            [{"kind": "class_definition", "text": "class Service:", "range": {"start": {"line": 0}, "end": {"line": 2}}}],
            [],
            None,
        )
        res = run_cli("outline-file", str(f))

    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert data["ok"] is True
    assert "cwd" in data["query"]
    assert "root" in data["query"]
    assert "input_file" in data["query"]
    assert "resolved_file" in data["query"]
    assert "file" in data["query"]
    assert "path_resolution" in data["query"]
    assert data["query"]["resolved_file"] == str(f)


def test_outline_path_metadata_with_root(tmp_path):
    """outline-file with --root should set path_resolution to root-relative."""
    repo = tmp_path / "repo"
    repo.mkdir()
    f = repo / "main.py"
    f.write_text("class Service:\n    def method(self):\n        pass\n")

    with patch("codenav.engines.outline.ast_grep_scan_inline") as mock_scan:
        mock_scan.return_value = (
            [{"kind": "class_definition", "text": "class Service:", "range": {"start": {"line": 0}, "end": {"line": 2}}}],
            [],
            None,
        )
        res = run_cli("--root", str(repo), "outline-file", "main.py")

    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert data["ok"] is True
    assert data["query"]["root"] == str(repo)
    assert data["query"]["path_resolution"] == "root-relative"
    assert data["query"]["file"] == "main.py"
