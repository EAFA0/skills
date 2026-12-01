"""Unit tests for codenav.lsp.routing — file-to-daemon routing logic."""

from pathlib import Path
from unittest.mock import patch

from codenav.lsp.routing import route_navigation, go_root_detect, RoutingResult


def test_go_root_detect_finds_go_mod(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "go.mod").write_text("module example\n\ngo 1.21\n")
    (repo / "pkg").mkdir()
    f = repo / "pkg" / "main.go"
    f.write_text("package pkg\n")

    root = go_root_detect(f)
    assert root == repo


def test_go_root_detect_from_directory(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "go.mod").write_text("module example\n\ngo 1.21\n")

    root = go_root_detect(repo)
    assert root == repo


def test_go_root_detect_walks_up(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "go.mod").write_text("module example\n\ngo 1.21\n")
    deep = repo / "a" / "b" / "c"
    deep.mkdir(parents=True)
    f = deep / "main.go"
    f.write_text("package main\n")

    root = go_root_detect(f)
    assert root == repo


def test_go_root_detect_no_go_mod(tmp_path):
    d = tmp_path / "no_go"
    d.mkdir()

    root = go_root_detect(d)
    assert root is None


def test_route_navigation_explicit_root_absolute_file(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    f = repo / "main.go"
    f.write_text("package main\n")

    with patch("codenav.lsp.routing.longest_prefix_match", return_value={"root": str(repo), "workspace_id": "ws1"}):
        result = route_navigation(str(f), cwd=tmp_path, explicit_root=str(repo))

    assert result.path_resolution == "explicit-root"
    assert result.root == repo
    assert result.entry is not None
    assert result.entry["workspace_id"] == "ws1"


def test_route_navigation_explicit_root_relative_file(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "main.go").write_text("package main\n")

    with patch("codenav.lsp.routing.longest_prefix_match", return_value={"root": str(repo), "workspace_id": "ws1"}):
        result = route_navigation("main.go", cwd=tmp_path, explicit_root=str(repo))

    assert result.path_resolution == "explicit-root"
    assert result.root == repo
    assert result.resolved_file == (repo / "main.go").resolve()


def test_route_navigation_absolute_path_matches_registry(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    f = repo / "main.go"
    f.write_text("package main\n")

    with patch("codenav.lsp.routing.longest_prefix_match", return_value={"root": str(repo), "workspace_id": "ws1"}):
        result = route_navigation(str(f), cwd=tmp_path)

    assert result.path_resolution == "registry-absolute"
    assert result.root == repo
    assert result.entry is not None


def test_route_navigation_absolute_path_no_match(tmp_path):
    f = tmp_path / "main.go"
    f.write_text("package main\n")

    with patch("codenav.lsp.routing.longest_prefix_match", return_value=None):
        result = route_navigation(str(f), cwd=tmp_path)

    assert result.path_resolution == "none"
    assert result.entry is None
    assert not result.ambiguous


def test_route_navigation_cwd_relative_matches_registry(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    f = repo / "main.go"
    f.write_text("package main\n")

    with patch("codenav.lsp.routing.longest_prefix_match", return_value={"root": str(repo), "workspace_id": "ws1"}):
        result = route_navigation("main.go", cwd=repo)

    assert result.path_resolution == "registry-cwd-relative"
    assert result.root == repo
    assert result.entry is not None


def test_route_navigation_cwd_relative_no_match_ambiguous(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    f = repo / "main.go"
    f.write_text("package main\n")

    with patch("codenav.lsp.routing.longest_prefix_match", return_value=None), \
         patch("codenav.lsp.routing.find_all_matching_roots", return_value=[
             {"root": str(tmp_path / "repo_a"), "workspace_id": "ws_a"},
             {"root": str(tmp_path / "repo_b"), "workspace_id": "ws_b"},
         ]):
        result = route_navigation("main.go", cwd=repo)

    assert result.path_resolution == "none"
    assert result.ambiguous is True
    assert len(result.candidates) == 2


def test_route_navigation_cwd_relative_no_match_no_ambiguous(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    f = repo / "main.go"
    f.write_text("package main\n")

    with patch("codenav.lsp.routing.longest_prefix_match", return_value=None), \
         patch("codenav.lsp.routing.find_all_matching_roots", return_value=[]):
        result = route_navigation("main.go", cwd=repo)

    assert result.path_resolution == "none"
    assert result.entry is None
    assert not result.ambiguous
    assert result.candidates == []
