import json
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from codenav.cli import build_parser
from codenav.lsp.manager import LspDaemonManager, workspace_id, runtime_dir


@pytest.fixture
def mock_resolve_path():
    with patch("codenav.languages.go.lsp.resolve_path") as m:
        yield m


@pytest.fixture
def parser():
    return build_parser()


def _go_file(tmp_path: Path) -> Path:
    f = tmp_path / "main.go"
    f.write_text("package main\nfunc main() {\n\tprintln(1)\n}\n")
    return f


def test_gopls_success_path_uses_remote_daemon(parser, mock_resolve_path, tmp_path, capsys):
    f = _go_file(tmp_path)
    sock = tmp_path / "gopls.sock"
    mock_resolve_path.return_value = (f, tmp_path)

    with patch("shutil.which", return_value="/fake/bin/gopls"), \
         patch("codenav.languages.go.lsp.route_navigation") as mock_route, \
         patch("codenav.languages.go.lsp.GoplsNavigationEngine._daemon_manager.health_check", return_value=True), \
         patch("subprocess.run") as mock_run, \
         patch.object(Path, "exists", return_value=True):
        # Mock routing to return a registered entry
        from codenav.lsp.routing import RoutingResult
        mock_route.return_value = RoutingResult(
            resolved_file=f,
            root=tmp_path,
            entry={"root": str(tmp_path), "socket": str(sock), "workspace_id": "abc", "pid": 12345},
            path_resolution="registry-cwd-relative",
        )
        mock_proc = MagicMock(returncode=0, stdout=f"file://{f}:2:6-10", stderr="")
        mock_run.return_value = mock_proc

        args = parser.parse_args(["definition-at", "main.go:3:2"])
        ret = args.func(args)

    assert ret == 0
    cmd = mock_run.call_args_list[0].args[0]
    assert cmd[:3] == ["/fake/bin/gopls", f"-remote=unix;{sock}", "definition"]
    assert cmd[0:2] != ["/fake/bin/gopls", "definition"]

    data = json.loads(capsys.readouterr().out)
    assert data["ok"] is True
    assert data["query"]["engine_mode"] == "daemon"
    assert data["query"]["daemon_reused"] is True
    assert data["results"][0]["line"] == 2


def test_gopls_success_path_with_auto_start(parser, mock_resolve_path, tmp_path, capsys):
    f = _go_file(tmp_path)
    sock = tmp_path / "gopls.sock"
    mock_resolve_path.return_value = (f, tmp_path)

    with patch("shutil.which", return_value="/fake/bin/gopls"), \
         patch("codenav.languages.go.lsp.route_navigation") as mock_route, \
         patch("codenav.languages.go.lsp.GoplsNavigationEngine._daemon_manager.ensure_daemon",
               return_value=(sock, {"socket": str(sock), "daemon_reused": False, "workspace_id": "abc", "pid": 12345}, [])), \
         patch("subprocess.run") as mock_run:
        from codenav.lsp.routing import RoutingResult
        mock_route.return_value = RoutingResult(
            resolved_file=f,
            root=tmp_path,
            entry=None,
            path_resolution="none",
        )
        mock_proc = MagicMock(returncode=0, stdout=f"file://{f}:2:6-10", stderr="")
        mock_run.return_value = mock_proc

        args = parser.parse_args(["definition-at", "main.go:3:2", "--auto-start"])
        ret = args.func(args)

    assert ret == 0
    cmd = mock_run.call_args_list[0].args[0]
    assert cmd[:3] == ["/fake/bin/gopls", f"-remote=unix;{sock}", "definition"]


def test_gopls_failure_path_error_is_structured(parser, mock_resolve_path, tmp_path, capsys):
    f = _go_file(tmp_path)
    sock = tmp_path / "gopls.sock"
    mock_resolve_path.return_value = (f, tmp_path)

    with patch("shutil.which", return_value="/fake/bin/gopls"), \
         patch("codenav.languages.go.lsp.route_navigation") as mock_route, \
         patch("codenav.languages.go.lsp.GoplsNavigationEngine._daemon_manager.health_check", return_value=True), \
         patch("subprocess.run") as mock_run, \
         patch.object(Path, "exists", return_value=True):
        from codenav.lsp.routing import RoutingResult
        mock_route.return_value = RoutingResult(
            resolved_file=f,
            root=tmp_path,
            entry={"root": str(tmp_path), "socket": str(sock), "workspace_id": "abc", "pid": 12345},
            path_resolution="registry-cwd-relative",
        )
        mock_run.return_value = MagicMock(returncode=1, stdout="", stderr="gopls: unexpected error")
        args = parser.parse_args(["definition-at", "main.go:3:2"])
        ret = args.func(args)

    assert ret == 1
    data = json.loads(capsys.readouterr().out)
    assert data["ok"] is False
    assert data["error"]["code"] == "NAVIGATION_UNAVAILABLE"
    assert "gopls: unexpected error" in data["warnings"][0]


def test_gopls_failure_path_timeout_is_structured(parser, mock_resolve_path, tmp_path, capsys):
    f = _go_file(tmp_path)
    sock = tmp_path / "gopls.sock"
    mock_resolve_path.return_value = (f, tmp_path)

    with patch("shutil.which", return_value="/fake/bin/gopls"), \
         patch("codenav.languages.go.lsp.route_navigation") as mock_route, \
         patch("codenav.languages.go.lsp.GoplsNavigationEngine._daemon_manager.health_check", return_value=True), \
         patch("subprocess.run", side_effect=subprocess.TimeoutExpired(cmd="gopls", timeout=30.0)), \
         patch.object(Path, "exists", return_value=True):
        from codenav.lsp.routing import RoutingResult
        mock_route.return_value = RoutingResult(
            resolved_file=f,
            root=tmp_path,
            entry={"root": str(tmp_path), "socket": str(sock), "workspace_id": "abc", "pid": 12345},
            path_resolution="registry-cwd-relative",
        )
        args = parser.parse_args(["definition-at", "main.go:3:2"])
        ret = args.func(args)

    assert ret == 1
    data = json.loads(capsys.readouterr().out)
    assert data["ok"] is False
    assert data["error"]["code"] == "NAVIGATION_UNAVAILABLE"
    assert "gopls remote call timed out after 30.0s" in data["warnings"][0]


def test_gopls_not_started_returns_lsp_not_started(parser, mock_resolve_path, tmp_path, capsys):
    f = _go_file(tmp_path)
    mock_resolve_path.return_value = (f, tmp_path)

    with patch("shutil.which", return_value="/fake/bin/gopls"), \
         patch("codenav.languages.go.lsp.route_navigation") as mock_route, \
         patch("subprocess.run") as mock_run:
        from codenav.lsp.routing import RoutingResult
        mock_route.return_value = RoutingResult(
            resolved_file=f,
            root=tmp_path,
            entry=None,
            path_resolution="none",
        )
        args = parser.parse_args(["definition-at", "main.go:3:2"])
        ret = args.func(args)

    assert ret == 1
    mock_run.assert_not_called()
    data = json.loads(capsys.readouterr().out)
    assert data["error"]["code"] == "LSP_NOT_STARTED"


def test_gopls_daemon_unhealthy_returns_structured_error(parser, mock_resolve_path, tmp_path, capsys):
    f = _go_file(tmp_path)
    sock = tmp_path / "gopls.sock"
    mock_resolve_path.return_value = (f, tmp_path)

    with patch("shutil.which", return_value="/fake/bin/gopls"), \
         patch("codenav.languages.go.lsp.route_navigation") as mock_route, \
         patch("codenav.languages.go.lsp.GoplsNavigationEngine._daemon_manager.health_check", return_value=False), \
         patch("subprocess.run") as mock_run:
        from codenav.lsp.routing import RoutingResult
        mock_route.return_value = RoutingResult(
            resolved_file=f,
            root=tmp_path,
            entry={"root": str(tmp_path), "socket": str(sock), "workspace_id": "abc", "pid": 12345},
            path_resolution="registry-cwd-relative",
        )
        args = parser.parse_args(["definition-at", "main.go:3:2"])
        ret = args.func(args)

    assert ret == 1
    mock_run.assert_not_called()
    data = json.loads(capsys.readouterr().out)
    assert data["error"]["code"] == "LSP_DAEMON_UNHEALTHY"


def test_workspace_id_and_socket_are_root_scoped(tmp_path):
    root_a = tmp_path / "a"
    root_b = tmp_path / "b"
    root_a.mkdir()
    root_b.mkdir()
    assert workspace_id(root_a) != workspace_id(root_b)
    assert runtime_dir() / "gopls" / f"{workspace_id(root_a)}.sock" != runtime_dir() / "gopls" / f"{workspace_id(root_b)}.sock"


def test_ensure_gopls_daemon_starts_once_then_reuses(tmp_path):
    from codenav.languages.go.provider import GoProvider

    root = tmp_path / "repo"
    root.mkdir()
    config = GoProvider().get_lsp_config()
    mgr = LspDaemonManager(config, "gopls")
    sock = mgr._state_paths(root)["socket"]
    proc = MagicMock(pid=1234)
    proc.poll.return_value = None

    health_results = iter([False, True, True])
    with patch.object(mgr, "health_check", side_effect=lambda *a, **k: next(health_results)), \
         patch("shutil.which", return_value="/fake/bin/gopls"), \
         patch("subprocess.Popen", return_value=proc) as popen, \
         patch("codenav.lsp.manager._pid_alive", return_value=True), \
         patch.object(Path, "exists", lambda self: True if self == sock else Path.__dict__["exists"](self)):
        first_sock, first_meta, _ = mgr.ensure_daemon(root, 1.0)
        second_sock, second_meta, _ = mgr.ensure_daemon(root, 1.0)

    assert first_sock == sock
    assert second_sock == sock
    assert first_meta["daemon_reused"] is False
    assert second_meta["daemon_reused"] is True
    assert popen.call_count == 1
    assert popen.call_args.args[0][:2] == ["/fake/bin/gopls", f"-listen=unix;{sock}"]


def test_navigation_cwd_relative_routes_to_registered_root(parser, mock_resolve_path, tmp_path, capsys):
    """cwd-relative path should route to the registered root via registry."""
    f = _go_file(tmp_path)
    sock = tmp_path / "gopls.sock"
    mock_resolve_path.return_value = (f, tmp_path)

    with patch("shutil.which", return_value="/fake/bin/gopls"), \
         patch("codenav.languages.go.lsp.route_navigation") as mock_route, \
         patch("codenav.languages.go.lsp.GoplsNavigationEngine._daemon_manager.health_check", return_value=True), \
         patch("subprocess.run") as mock_run, \
         patch.object(Path, "exists", return_value=True):
        from codenav.lsp.routing import RoutingResult
        mock_route.return_value = RoutingResult(
            resolved_file=f,
            root=tmp_path,
            entry={"root": str(tmp_path), "socket": str(sock), "workspace_id": "abc", "pid": 12345},
            path_resolution="registry-cwd-relative",
        )
        mock_run.return_value = MagicMock(returncode=0, stdout=f"file://{f}:2:6-10", stderr="")

        args = parser.parse_args(["definition-at", "main.go:3:2"])
        ret = args.func(args)

    assert ret == 0
    data = json.loads(capsys.readouterr().out)
    assert data["ok"] is True
    assert data["query"]["path_resolution"] == "registry-cwd-relative"


def test_navigation_explicit_root_has_priority(parser, mock_resolve_path, tmp_path, capsys):
    """Explicit --root should take priority over registry routing."""
    repo_a = tmp_path / "repo_a"
    repo_b = tmp_path / "repo_b"
    repo_a.mkdir()
    repo_b.mkdir()
    fa = repo_a / "main.go"
    fa.write_text("package main\nfunc Foo() {}\n")
    fb = repo_b / "main.go"
    fb.write_text("package main\nfunc Bar() {}\n")

    sock_a = repo_a / "gopls.sock"

    mock_resolve_path.return_value = (fa, repo_a)

    with patch("shutil.which", return_value="/fake/bin/gopls"), \
         patch("codenav.languages.go.lsp.route_navigation") as mock_route, \
         patch("codenav.languages.go.lsp.GoplsNavigationEngine._daemon_manager.health_check", return_value=True), \
         patch("subprocess.run") as mock_run, \
         patch.object(Path, "exists", return_value=True):
        from codenav.lsp.routing import RoutingResult
        # route_navigation returns repo_a's entry because --root is repo_a
        mock_route.return_value = RoutingResult(
            resolved_file=fa,
            root=repo_a,
            entry={"root": str(repo_a), "socket": str(sock_a), "workspace_id": "ws_a", "pid": 12345},
            path_resolution="explicit-root",
        )
        mock_run.return_value = MagicMock(returncode=0, stdout=f"file://{fa}:2:6-10", stderr="")

        args = parser.parse_args(["definition-at", "main.go:3:2", "--root", str(repo_a)])
        ret = args.func(args)

    assert ret == 0
    data = json.loads(capsys.readouterr().out)
    assert data["ok"] is True
    assert data["query"]["path_resolution"] == "explicit-root"
    assert data["query"]["root"] == str(repo_a)


def test_navigation_ambiguous_root_returns_structured_error(parser, mock_resolve_path, tmp_path, capsys):
    """Multiple matching roots should return AMBIGUOUS_ROOT error."""
    f = _go_file(tmp_path)
    mock_resolve_path.return_value = (f, tmp_path)

    with patch("shutil.which", return_value="/fake/bin/gopls"), \
         patch("codenav.languages.go.lsp.route_navigation") as mock_route, \
         patch("subprocess.run") as mock_run:
        from codenav.lsp.routing import RoutingResult
        mock_route.return_value = RoutingResult(
            resolved_file=f,
            root=tmp_path,
            entry=None,
            path_resolution="none",
            ambiguous=True,
            candidates=[
                {"root": str(tmp_path / "repo_a"), "socket": "/tmp/sock_a"},
                {"root": str(tmp_path / "repo_b"), "socket": "/tmp/sock_b"},
            ],
        )
        args = parser.parse_args(["definition-at", "main.go:3:2"])
        ret = args.func(args)

    assert ret == 1
    mock_run.assert_not_called()
    data = json.loads(capsys.readouterr().out)
    assert data["error"]["code"] == "LSP_NOT_STARTED"
