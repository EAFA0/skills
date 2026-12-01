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

@pytest.fixture
def mock_gopls(tmp_path):
    f = tmp_path / "main.go"
    f.write_text("package main\nfunc Test() {}\n")
    return f, tmp_path


def _mock_routing(f, root, sock, path_resolution="explicit-root", workspace_id="abc123"):
    """Helper to mock route_navigation with a valid registry entry."""
    from codenav.lsp.routing import RoutingResult
    return RoutingResult(
        resolved_file=f,
        root=root,
        entry={"root": str(root), "socket": str(sock), "workspace_id": workspace_id, "pid": 12345},
        path_resolution=path_resolution,
    )


def test_gopls_daemon_args(mock_gopls):
    f, root = mock_gopls
    sock = root / "gopls.sock"
    
    with patch("shutil.which", return_value="/usr/bin/gopls"):
        with patch("codenav.languages.go.lsp.route_navigation") as mock_route, \
             patch("codenav.languages.go.lsp.GoplsNavigationEngine._daemon_manager.health_check", return_value=True), \
             patch("codenav.languages.go.lsp.subprocess.run") as mock_run, \
             patch.object(Path, "exists", return_value=True):
            mock_route.return_value = _mock_routing(f, root, sock)
            mock_run.return_value = MagicMock(returncode=0, stdout=f"{f}:2:6: defined here as Test", stderr="")
            
            res = run_cli("definition-at", f"{f}:2:6", "--root", str(root))
            
            assert res.returncode == 0
            
            # Check remote args. The patch on lsp.subprocess.run patches the
            # shared subprocess module, so filter to gopls invocations only
            # (content enrichment may also probe the ast-grep binary).
            gopls_calls = [
                c for c in mock_run.call_args_list
                if c[0][0] and c[0][0][0] == "/usr/bin/gopls" and "definition" in c[0][0]
            ]
            assert len(gopls_calls) == 1
            cmd = gopls_calls[0][0][0]
            assert cmd[0] == "/usr/bin/gopls"
            assert any("-remote=unix;" in arg for arg in cmd)
            assert "definition" in cmd


def test_gopls_daemon_unavailable(mock_gopls):
    f, root = mock_gopls
    
    with patch("shutil.which", return_value="/usr/bin/gopls"):
        with patch("codenav.languages.go.lsp.route_navigation") as mock_route, \
             patch("subprocess.run") as mock_run:
            from codenav.lsp.routing import RoutingResult
            mock_route.return_value = RoutingResult(
                resolved_file=f,
                root=root,
                entry=None,
                path_resolution="none",
            )
            
            res = run_cli("definition-at", f"{f}:2:6", "--root", str(root))
            
            assert res.returncode != 0
            data = json.loads(res.stdout)
            assert data["ok"] is False
            assert data["error"]["code"] == "LSP_NOT_STARTED"
            mock_run.assert_not_called()


def test_gopls_stderr_warning(mock_gopls):
    f, root = mock_gopls
    sock = root / "gopls.sock"
    
    with patch("shutil.which", return_value="/usr/bin/gopls"):
        with patch("codenav.languages.go.lsp.route_navigation") as mock_route, \
             patch("codenav.languages.go.lsp.GoplsNavigationEngine._daemon_manager.health_check", return_value=True), \
             patch("codenav.languages.go.lsp.subprocess.run") as mock_run, \
             patch.object(Path, "exists", return_value=True):
            mock_route.return_value = _mock_routing(f, root, sock)
            mock_run.return_value = MagicMock(
                returncode=0, 
                stdout=f"{f}:2:6: defined here as Test", 
                stderr="modcacheState.refreshIndex: bad semantic version v1.21.1-f!p!i!c\n"
            )
            
            res = run_cli("definition-at", f"{f}:2:6", "--root", str(root))
            
            assert res.returncode == 0
            data = json.loads(res.stdout)
            assert data["ok"] is True
            assert len(data["results"]) == 1
            assert any("bad semantic version" in w for w in data["warnings"])


def test_gopls_stderr_benign_noise_filtered(mock_gopls):
    """Benign gopls lifecycle stderr should be filtered out of warnings."""
    f, root = mock_gopls
    sock = root / "gopls.sock"
    
    with patch("shutil.which", return_value="/usr/bin/gopls"):
        with patch("codenav.languages.go.lsp.route_navigation") as mock_route, \
             patch("codenav.languages.go.lsp.GoplsNavigationEngine._daemon_manager.health_check", return_value=True), \
             patch("codenav.languages.go.lsp.subprocess.run") as mock_run, \
             patch.object(Path, "exists", return_value=True):
            mock_route.return_value = _mock_routing(f, root, sock)
            mock_run.return_value = MagicMock(
                returncode=0, 
                stdout=f"{f}:2:6: defined here as Test", 
                stderr="warning: while diagnosing orphaned files: session is shut down\n"
            )
            
            res = run_cli("definition-at", f"{f}:2:6", "--root", str(root))
            
            assert res.returncode == 0
            data = json.loads(res.stdout)
            assert data["ok"] is True
            assert len(data["results"]) == 1
            # Benign noise should NOT appear in warnings
            assert not any("orphaned files" in w for w in data["warnings"])
            assert data["query"].get("gopls_suppressed_stderr_count") == 1


def test_gopls_root_scoped_reuse(tmp_path):
    """Same root reuses daemon; different roots use separate daemons."""
    root_a = tmp_path / "repo_a"
    root_b = tmp_path / "repo_b"
    root_a.mkdir()
    root_b.mkdir()
    fa = root_a / "main.go"
    fb = root_b / "main.go"
    fa.write_text("package main\nfunc Foo() {}\n")
    fb.write_text("package main\nfunc Bar() {}\n")

    sock_a = root_a / "gopls.sock"
    sock_b = root_b / "gopls.sock"

    with patch("shutil.which", return_value="/usr/bin/gopls"):
        with patch("codenav.languages.go.lsp.route_navigation") as mock_route, \
             patch("codenav.languages.go.lsp.GoplsNavigationEngine._daemon_manager.health_check", return_value=True), \
             patch("codenav.languages.go.lsp.subprocess.run") as mock_run, \
             patch.object(Path, "exists", return_value=True):
            
            mock_run.return_value = MagicMock(returncode=0, stdout=f"{fa}:2:6: defined here as Foo", stderr="")

            # First call — root_a
            mock_route.return_value = _mock_routing(fa, root_a, sock_a, workspace_id="ws_a")
            res1 = run_cli("definition-at", f"{fa}:2:6", "--root", str(root_a))
            assert res1.returncode == 0
            data1 = json.loads(res1.stdout)
            assert data1["query"]["daemon_reused"] is True
            ws1 = data1["query"]["workspace_id"]

            # Second call — same root_a, should reuse
            res2 = run_cli("definition-at", f"{fa}:2:6", "--root", str(root_a))
            assert res2.returncode == 0
            data2 = json.loads(res2.stdout)
            assert data2["query"]["daemon_reused"] is True
            assert data2["query"]["workspace_id"] == ws1

            # Third call — different root_b
            mock_run.return_value = MagicMock(returncode=0, stdout=f"{fb}:2:6: defined here as Bar", stderr="")
            mock_route.return_value = _mock_routing(fb, root_b, sock_b, workspace_id="ws_b")
            res3 = run_cli("definition-at", f"{fb}:2:6", "--root", str(root_b))
            assert res3.returncode == 0
            data3 = json.loads(res3.stdout)
            assert data3["query"]["workspace_id"] != ws1


def test_lsp_start_command(tmp_path):
    """Test lsp start command with a Go repo."""
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "go.mod").write_text("module example\n\ngo 1.21\n")
    (repo / "main.go").write_text("package main\nfunc main() {}\n")

    sock = repo / "gopls.sock"

    with patch("shutil.which", return_value="/usr/bin/gopls"):
        with patch("subprocess.Popen") as mock_popen, \
             patch("codenav.lsp.manager.LspDaemonManager.health_check", side_effect=[False, True]), \
             patch.object(Path, "exists", return_value=True):
            def popen_side_effect(cmd, *args, **kwargs):
                m = MagicMock()
                m.poll.return_value = None
                m.pid = 12345
                return m
            mock_popen.side_effect = popen_side_effect

            res = run_cli("lsp", "start", str(repo))

            assert res.returncode == 0
            data = json.loads(res.stdout)
            assert data["ok"] is True
            assert data["action"] == "lsp-start"
            assert len(data["results"]) == 1
            assert data["results"][0]["language"] == "go"
            assert data["results"][0]["healthy"] is True


def test_lsp_status_command(tmp_path):
    """Test lsp status command."""
    with patch("codenav.lsp.registry.list_entries", return_value=[]):
        res = run_cli("lsp", "status")
        assert res.returncode == 0
        data = json.loads(res.stdout)
        assert data["action"] == "lsp-status"
        assert "No LSP daemons registered" in data["warnings"][0]


def test_lsp_stop_command(tmp_path):
    """Test lsp stop command."""
    with patch("codenav.lsp.registry.list_entries", return_value=[]):
        res = run_cli("lsp", "stop")
        assert res.returncode == 0
        data = json.loads(res.stdout)
        assert data["action"] == "lsp-stop"


def test_lsp_start_reuses_existing_daemon(tmp_path):
    """lsp start should reuse an existing daemon when registry entry exists."""
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "go.mod").write_text("module example\n\ngo 1.21\n")
    (repo / "main.go").write_text("package main\nfunc main() {}\n")

    sock = repo / "gopls.sock"

    with patch("shutil.which", return_value="/usr/bin/gopls"):
        with patch("subprocess.Popen") as mock_popen, \
             patch("codenav.lsp.manager.LspDaemonManager.health_check", return_value=True), \
             patch.object(Path, "exists", return_value=True):
            # Simulate daemon already running (reused)
            def popen_side_effect(cmd, *args, **kwargs):
                m = MagicMock()
                m.poll.return_value = None
                m.pid = 12345
                return m
            mock_popen.side_effect = popen_side_effect

            res = run_cli("lsp", "start", str(repo))

            assert res.returncode == 0
            data = json.loads(res.stdout)
            assert data["ok"] is True
            assert data["results"][0]["daemon_reused"] is True


def test_lsp_start_skips_unknown_language(tmp_path):
    """lsp start should skip paths without a supported language marker."""
    no_lang = tmp_path / "frontend"
    no_lang.mkdir()

    res = run_cli("lsp", "start", str(no_lang))

    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert data["ok"] is True
    assert data["results"][0]["status"] == "skipped"
    assert "no supported language marker" in data["results"][0]["reason"]


def test_lsp_status_reports_health_with_entry(tmp_path):
    """lsp status should report health when registry has entries."""
    entry = {
        "root": str(tmp_path / "repo"),
        "language": "go",
        "server": "gopls",
        "workspace_id": "abc123",
        "socket": str(tmp_path / "repo" / "gopls.sock"),
        "pid": 12345,
        "started_at": 1710000000,
        "last_used_at": 1710000300,
    }

    with patch("codenav.lsp.registry.list_entries", return_value=[entry]):
        with patch("codenav.lsp.manager._pid_alive", return_value=True):
            with patch.object(Path, "exists", return_value=True):
                with patch("codenav.lsp.manager.LspDaemonManager.health_check", return_value=True):
                    res = run_cli("lsp", "status")

    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert data["action"] == "lsp-status"
    assert len(data["results"]) == 1
    r = data["results"][0]
    assert r["root"] == str(tmp_path / "repo")
    assert r["healthy"] is True
    assert r["pid_alive"] is True
    assert r["socket_exists"] is True
    assert r["started_at"] == 1710000000
    assert r["last_used_at"] == 1710000300


def test_lsp_stop_removes_registry_and_stops_daemon(tmp_path):
    """lsp stop should stop daemon and remove registry entry."""
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "go.mod").write_text("module example\n\ngo 1.21\n")

    entry = {
        "root": str(repo),
        "language": "go",
        "server": "gopls",
        "workspace_id": "abc123",
        "socket": str(repo / "gopls.sock"),
        "pid": 12345,
    }

    with patch("codenav.lsp.registry.list_entries", return_value=[entry]):
        with patch("codenav.lsp.manager.LspDaemonManager.stop_daemon") as mock_stop:
            mock_stop.return_value = {"pid": 12345, "stopped": True}
            with patch("codenav.lsp.registry.remove_entry") as mock_remove:
                mock_remove.return_value = entry
                res = run_cli("lsp", "stop", str(repo))

    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert data["action"] == "lsp-stop"
    assert len(data["results"]) == 1
    assert data["results"][0]["stopped"] is True
    assert data["results"][0]["pid"] == 12345
    mock_stop.assert_called_once()
    mock_remove.assert_called_once_with(str(repo))


def test_gopls_stderr_sanitization_failure_branch(mock_gopls):
    """When gopls fails (returncode=1) with only benign stderr, warnings should be clean."""
    f, root = mock_gopls
    sock = root / "gopls.sock"

    with patch("shutil.which", return_value="/usr/bin/gopls"):
        with patch("codenav.languages.go.lsp.route_navigation") as mock_route, \
             patch("codenav.languages.go.lsp.GoplsNavigationEngine._daemon_manager.health_check", return_value=True), \
             patch("codenav.languages.go.lsp.subprocess.run") as mock_run, \
             patch.object(Path, "exists", return_value=True):
            mock_route.return_value = _mock_routing(f, root, sock)
            mock_run.return_value = MagicMock(
                returncode=1,
                stdout="",
                stderr="warning: while diagnosing orphaned files: session is shut down\n"
            )

            res = run_cli("definition-at", f"{f}:2:6", "--root", str(root))

            assert res.returncode != 0
            data = json.loads(res.stdout)
            assert data["ok"] is False
            # Benign noise should NOT appear in warnings
            assert not any("orphaned files" in w for w in data["warnings"])
            assert data["query"].get("gopls_suppressed_stderr_count") == 1


def test_column_adjustment_actual_gopls_call(mock_gopls):
    """Verify gopls is called with the adjusted column, not the original."""
    f, root = mock_gopls
    sock = root / "gopls.sock"

    with patch("shutil.which", return_value="/usr/bin/gopls"):
        with patch("codenav.languages.go.lsp.route_navigation") as mock_route, \
             patch("codenav.languages.go.lsp.GoplsNavigationEngine._daemon_manager.health_check", return_value=True), \
             patch("codenav.languages.go.lsp.subprocess.run") as mock_run, \
             patch.object(Path, "exists", return_value=True):
            mock_route.return_value = _mock_routing(f, root, sock)
            mock_run.return_value = MagicMock(returncode=0, stdout=f"{f}:2:6: defined here as Test", stderr="")

            # Pass column 1 — should be adjusted to "func" keyword's identifier
            res = run_cli("definition-at", f"{f}:2:1", "--root", str(root))

            assert res.returncode == 0
            # Verify gopls was called with the adjusted column (6 = "Test" position)
            cmd = mock_run.call_args_list[0][0][0]
            loc_arg = [a for a in cmd if ":" in a and not a.startswith("-")][0]
            _, _, actual_col = loc_arg.rsplit(":", 2)
            assert actual_col != "1", f"Expected column to be adjusted, but got {actual_col}"
            assert int(actual_col) > 1


def test_column_adjustment_in_metadata(mock_gopls):
    """Test that column adjustment metadata appears in query output."""
    f, root = mock_gopls
    sock = root / "gopls.sock"
    
    with patch("shutil.which", return_value="/usr/bin/gopls"):
        with patch("codenav.languages.go.lsp.route_navigation") as mock_route, \
             patch("codenav.languages.go.lsp.GoplsNavigationEngine._daemon_manager.health_check", return_value=True), \
             patch("codenav.languages.go.lsp.subprocess.run") as mock_run, \
             patch.object(Path, "exists", return_value=True):
            mock_route.return_value = _mock_routing(f, root, sock)
            mock_run.return_value = MagicMock(returncode=0, stdout=f"{f}:2:6: defined here as Test", stderr="")
            
            # Pass column 1 — should be adjusted to "func" identifier
            res = run_cli("definition-at", f"{f}:2:1", "--root", str(root))
            
            assert res.returncode == 0
            data = json.loads(res.stdout)
            assert data["ok"] is True
            assert data["query"]["column_adjusted"] is True
            assert "column_adjust_reason" in data["query"]
            assert "column_adjust_symbol" in data["query"]
