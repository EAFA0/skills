import json
import pytest
import io
from pathlib import Path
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

def _mock_routing(f, root, sock):
    from codenav.lsp.routing import RoutingResult
    return RoutingResult(
        resolved_file=f,
        root=root,
        entry={"root": str(root), "socket": str(sock), "workspace_id": "abc123", "pid": 12345},
        path_resolution="explicit-root",
    )

def mock_ast_grep_scan_inline_nav(*args, **kwargs):
    return [
        {"kind": "type_declaration", "text": "type User struct {\n    ID int\n}", "range": {"start": {"line": 1}, "end": {"line": 3}}},
        {"kind": "method_declaration", "text": "func (u User) GetID() int {\n    return u.ID\n}", "range": {"start": {"line": 4}, "end": {"line": 6}}},
    ], [], None

@pytest.fixture
def mock_gopls_env(tmp_path):
    f = tmp_path / "main.go"
    f.write_text("""package main
type User struct {
    ID int
}
func (u User) GetID() int {
    return u.ID
}
""")
    return f, tmp_path

@patch("codenav.engines.outline.ast_grep_scan_inline", side_effect=mock_ast_grep_scan_inline_nav)
def test_nav_content_default_preview(mock_scan, mock_gopls_env):
    f, root = mock_gopls_env
    sock = root / "gopls.sock"
    
    with patch("shutil.which", return_value="/usr/bin/gopls"):
        with patch("codenav.languages.go.lsp.route_navigation") as mock_route, \
             patch("codenav.languages.go.lsp.GoplsNavigationEngine._daemon_manager.health_check", return_value=True), \
             patch("codenav.languages.go.lsp.subprocess.run") as mock_run, \
             patch.object(Path, "exists", return_value=True):
            mock_route.return_value = _mock_routing(f, root, sock)
            mock_run.return_value = MagicMock(returncode=0, stdout=f"{f}:5:6: defined here as GetID", stderr="")
            
            res = run_cli("definition-at", f"{f}:5:6", "--root", str(root))
            assert res.returncode == 0
            data = json.loads(res.stdout)
            
            assert data["ok"] is True
            res_node = data["results"][0]
            assert "snippet" in res_node
            assert "content" not in res_node # function shouldn't have default content

@patch("codenav.engines.outline.ast_grep_scan_inline", side_effect=mock_ast_grep_scan_inline_nav)
def test_nav_content_type_like(mock_scan, mock_gopls_env):
    f, root = mock_gopls_env
    sock = root / "gopls.sock"
    
    with patch("shutil.which", return_value="/usr/bin/gopls"):
        with patch("codenav.languages.go.lsp.route_navigation") as mock_route, \
             patch("codenav.languages.go.lsp.GoplsNavigationEngine._daemon_manager.health_check", return_value=True), \
             patch("codenav.languages.go.lsp.subprocess.run") as mock_run, \
             patch.object(Path, "exists", return_value=True):
            mock_route.return_value = _mock_routing(f, root, sock)
            mock_run.return_value = MagicMock(returncode=0, stdout=f"{f}:2:6: defined here as User", stderr="")
            
            res = run_cli("definition-at", f"{f}:2:6", "--root", str(root))
            assert res.returncode == 0
            data = json.loads(res.stdout)
            
            assert data["ok"] is True
            res_node = data["results"][0]
            assert "content_scope" in res_node
            assert res_node["content_scope"] == "ast-node"
            assert "content" in res_node
            assert "ID int" in res_node["content"]

@patch("codenav.engines.outline.ast_grep_scan_inline", side_effect=mock_ast_grep_scan_inline_nav)
def test_nav_content_explicit_include(mock_scan, mock_gopls_env):
    f, root = mock_gopls_env
    sock = root / "gopls.sock"
    
    with patch("shutil.which", return_value="/usr/bin/gopls"):
        with patch("codenav.languages.go.lsp.route_navigation") as mock_route, \
             patch("codenav.languages.go.lsp.GoplsNavigationEngine._daemon_manager.health_check", return_value=True), \
             patch("codenav.languages.go.lsp.subprocess.run") as mock_run, \
             patch.object(Path, "exists", return_value=True):
            mock_route.return_value = _mock_routing(f, root, sock)
            mock_run.return_value = MagicMock(returncode=0, stdout=f"{f}:5:6: defined here as GetID", stderr="")
            
            res = run_cli("definition-at", f"{f}:5:6", "--root", str(root), "--include-content")
            assert res.returncode == 0
            data = json.loads(res.stdout)
            
            assert data["ok"] is True
            res_node = data["results"][0]
            assert "content_scope" in res_node
            assert res_node["content_scope"] == "ast-node"
            assert "content" in res_node
            assert "return u.ID" in res_node["content"]

@patch("codenav.engines.outline.ast_grep_scan_inline", side_effect=mock_ast_grep_scan_inline_nav)
def test_nav_content_truncation(mock_scan, mock_gopls_env):
    f, root = mock_gopls_env
    sock = root / "gopls.sock"
    
    with patch("shutil.which", return_value="/usr/bin/gopls"):
        with patch("codenav.languages.go.lsp.route_navigation") as mock_route, \
             patch("codenav.languages.go.lsp.GoplsNavigationEngine._daemon_manager.health_check", return_value=True), \
             patch("codenav.languages.go.lsp.subprocess.run") as mock_run, \
             patch.object(Path, "exists", return_value=True):
            mock_route.return_value = _mock_routing(f, root, sock)
            mock_run.return_value = MagicMock(returncode=0, stdout=f"{f}:5:6: defined here as GetID", stderr="")
            
            res = run_cli("definition-at", f"{f}:5:6", "--root", str(root), "--include-content", "--max-content-chars", "10")
            assert res.returncode == 0
            data = json.loads(res.stdout)
            
            assert data["ok"] is True
            res_node = data["results"][0]
            assert res_node["content_truncated"] is True
            assert len(res_node["content"]) <= 10
            assert res_node["content_total_chars"] > 10

@patch("codenav.engines.outline.ast_grep_scan_inline", side_effect=mock_ast_grep_scan_inline_nav)
def test_nav_content_no_snippet(mock_scan, mock_gopls_env):
    f, root = mock_gopls_env
    sock = root / "gopls.sock"
    
    with patch("shutil.which", return_value="/usr/bin/gopls"):
        with patch("codenav.languages.go.lsp.route_navigation") as mock_route, \
             patch("codenav.languages.go.lsp.GoplsNavigationEngine._daemon_manager.health_check", return_value=True), \
             patch("codenav.languages.go.lsp.subprocess.run") as mock_run, \
             patch.object(Path, "exists", return_value=True):
            mock_route.return_value = _mock_routing(f, root, sock)
            mock_run.return_value = MagicMock(returncode=0, stdout=f"{f}:5:6: defined here as GetID", stderr="")
            
            res = run_cli("definition-at", f"{f}:5:6", "--root", str(root), "--include-content", "--no-snippet")
            assert res.returncode == 0
            data = json.loads(res.stdout)
            
            assert data["ok"] is True
            res_node = data["results"][0]
            assert "snippet" not in res_node
            assert "context" not in res_node
            assert "content" in res_node


@patch("codenav.engines.outline.ast_grep_scan_inline", side_effect=mock_ast_grep_scan_inline_nav)
def test_navigation_metadata_contract(mock_scan, mock_gopls_env):
    """Navigation output must contain enough metadata to diagnose path issues."""
    f, root = mock_gopls_env
    sock = root / "gopls.sock"

    with patch("shutil.which", return_value="/usr/bin/gopls"):
        with patch("codenav.languages.go.lsp.route_navigation") as mock_route, \
             patch("codenav.languages.go.lsp.GoplsNavigationEngine._daemon_manager.health_check", return_value=True), \
             patch("codenav.languages.go.lsp.subprocess.run") as mock_run, \
             patch.object(Path, "exists", return_value=True):
            mock_route.return_value = _mock_routing(f, root, sock)
            mock_run.return_value = MagicMock(returncode=0, stdout=f"{f}:2:6: defined here as User", stderr="")

            res = run_cli("definition-at", f"{f}:2:6", "--root", str(root))
            assert res.returncode == 0
            data = json.loads(res.stdout)
            q = data["query"]

            # Required metadata fields per stabilization plan
            assert "cwd" in q, "missing cwd"
            assert "root" in q, "missing root"
            assert "input_location" in q, "missing input_location"
            assert "input_file" in q, "missing input_file"
            assert "resolved_file" in q, "missing resolved_file"
            assert "file" in q, "missing file"
            assert "engine" in q, "missing engine"
            assert "engine_mode" in q, "missing engine_mode"
            assert "workspace_id" in q, "missing workspace_id"
            assert "daemon_reused" in q, "missing daemon_reused"
            assert "path_resolution" in q, "missing path_resolution"

            # Verify values
            assert q["engine"] == "gopls"
            assert q["engine_mode"] == "daemon"
            assert q["daemon_reused"] is True
            assert q["path_resolution"] == "explicit-root"
            assert q["root"] == str(root)
            assert q["workspace_id"] == "abc123"


@patch("codenav.engines.outline.ast_grep_scan_inline", side_effect=mock_ast_grep_scan_inline_nav)
def test_nav_stats_exposes_content_counts(mock_scan, mock_gopls_env):
    """stats must surface both content_truncated_count and content_unavailable_count.

    Regression guard: these counters are computed by enrich_locations_with_content
    but were previously dropped on the way into Stats / to_dict().
    """
    f, root = mock_gopls_env
    sock = root / "gopls.sock"

    with patch("shutil.which", return_value="/usr/bin/gopls"):
        with patch("codenav.languages.go.lsp.route_navigation") as mock_route, \
             patch("codenav.languages.go.lsp.GoplsNavigationEngine._daemon_manager.health_check", return_value=True), \
             patch("codenav.languages.go.lsp.subprocess.run") as mock_run, \
             patch.object(Path, "exists", return_value=True):
            mock_route.return_value = _mock_routing(f, root, sock)
            mock_run.return_value = MagicMock(returncode=0, stdout=f"{f}:2:6: defined here as User", stderr="")

            res = run_cli("definition-at", f"{f}:2:6", "--root", str(root))
            assert res.returncode == 0
            data = json.loads(res.stdout)
            stats = data["stats"]
            assert "content_truncated_count" in stats
            assert "content_unavailable_count" in stats
            assert isinstance(stats["content_unavailable_count"], int)
