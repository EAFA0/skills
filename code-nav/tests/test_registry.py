"""Unit tests for codenav.lsp.registry — file-locked JSON registry operations."""

import json
import os
from pathlib import Path
from unittest.mock import patch

from codenav.lsp.registry import (
    upsert_entry,
    remove_entry,
    list_entries,
    touch_entry,
    longest_prefix_match,
    find_all_matching_roots,
    registry_path,
)


def _write_registry(entries, rp):
    rp.parent.mkdir(parents=True, exist_ok=True)
    rp.write_text(json.dumps({"version": 1, "updated_at": 0, "entries": entries}))


def test_upsert_entry_creates_new(tmp_path):
    rp = tmp_path / "registry.json"
    with patch("codenav.lsp.registry.registry_path", return_value=rp):
        entry = upsert_entry(
            root="/repo/a",
            language="go",
            server="gopls",
            workspace_id="ws1",
            socket="/tmp/sock1",
            pid=12345,
        )
    assert entry["root"] == "/repo/a"
    assert entry["language"] == "go"
    assert entry["workspace_id"] == "ws1"
    assert entry["pid"] == 12345

    data = json.loads(rp.read_text())
    assert len(data["entries"]) == 1
    assert data["entries"][0]["root"] == "/repo/a"


def test_upsert_entry_updates_existing(tmp_path):
    rp = tmp_path / "registry.json"
    _write_registry([{
        "root": "/repo/a",
        "language": "go",
        "server": "gopls",
        "workspace_id": "ws1",
        "socket": "/tmp/old.sock",
        "pid": 11111,
        "started_at": 1000,
        "last_used_at": 1000,
    }], rp)

    with patch("codenav.lsp.registry.registry_path", return_value=rp):
        entry = upsert_entry(
            root="/repo/a",
            language="go",
            server="gopls",
            workspace_id="ws2",
            socket="/tmp/new.sock",
            pid=22222,
        )

    assert entry["workspace_id"] == "ws2"
    assert entry["socket"] == "/tmp/new.sock"
    assert entry["pid"] == 22222

    data = json.loads(rp.read_text())
    assert len(data["entries"]) == 1
    assert data["entries"][0]["workspace_id"] == "ws2"


def test_remove_entry_deletes_by_root(tmp_path):
    rp = tmp_path / "registry.json"
    _write_registry([
        {"root": "/repo/a", "language": "go", "server": "gopls", "workspace_id": "ws1", "socket": "/tmp/sock1", "pid": 111},
        {"root": "/repo/b", "language": "go", "server": "gopls", "workspace_id": "ws2", "socket": "/tmp/sock2", "pid": 222},
    ], rp)

    with patch("codenav.lsp.registry.registry_path", return_value=rp):
        removed = remove_entry("/repo/a")

    assert removed is not None
    assert removed["root"] == "/repo/a"

    data = json.loads(rp.read_text())
    assert len(data["entries"]) == 1
    assert data["entries"][0]["root"] == "/repo/b"


def test_remove_entry_returns_none_for_missing(tmp_path):
    rp = tmp_path / "registry.json"
    _write_registry([], rp)

    with patch("codenav.lsp.registry.registry_path", return_value=rp):
        removed = remove_entry("/nonexistent")

    assert removed is None


def test_list_entries_returns_all(tmp_path):
    rp = tmp_path / "registry.json"
    _write_registry([
        {"root": "/repo/a", "language": "go", "server": "gopls", "workspace_id": "ws1", "socket": "/tmp/sock1", "pid": 111},
        {"root": "/repo/b", "language": "go", "server": "gopls", "workspace_id": "ws2", "socket": "/tmp/sock2", "pid": 222},
    ], rp)

    with patch("codenav.lsp.registry.registry_path", return_value=rp):
        entries = list_entries()

    assert len(entries) == 2
    assert entries[0]["root"] == "/repo/a"
    assert entries[1]["root"] == "/repo/b"


def test_list_entries_empty(tmp_path):
    rp = tmp_path / "registry.json"

    with patch("codenav.lsp.registry.registry_path", return_value=rp):
        entries = list_entries()

    assert entries == []


def test_touch_entry_updates_last_used_at(tmp_path):
    rp = tmp_path / "registry.json"
    _write_registry([{
        "root": "/repo/a",
        "language": "go",
        "server": "gopls",
        "workspace_id": "ws1",
        "socket": "/tmp/sock1",
        "pid": 111,
        "started_at": 1000,
        "last_used_at": 1000,
    }], rp)

    with patch("codenav.lsp.registry.registry_path", return_value=rp):
        touch_entry("/repo/a")

    data = json.loads(rp.read_text())
    assert data["entries"][0]["last_used_at"] > 1000


def test_touch_entry_noop_for_missing(tmp_path):
    rp = tmp_path / "registry.json"
    _write_registry([], rp)

    with patch("codenav.lsp.registry.registry_path", return_value=rp):
        touch_entry("/nonexistent")

    data = json.loads(rp.read_text())
    assert data["entries"] == []


def test_longest_prefix_match_finds_best(tmp_path):
    rp = tmp_path / "registry.json"
    _write_registry([
        {"root": "/repo", "language": "go", "server": "gopls", "workspace_id": "ws1", "socket": "/tmp/sock1", "pid": 111},
        {"root": "/repo/server", "language": "go", "server": "gopls", "workspace_id": "ws2", "socket": "/tmp/sock2", "pid": 222},
    ], rp)

    with patch("codenav.lsp.registry.registry_path", return_value=rp):
        # File under /repo/server should match the longer prefix
        entry = longest_prefix_match("/repo/server/pkg/main.go")
        assert entry is not None
        assert entry["workspace_id"] == "ws2"

        # File under /repo/lib should match /repo
        entry = longest_prefix_match("/repo/lib/util.go")
        assert entry is not None
        assert entry["workspace_id"] == "ws1"


def test_longest_prefix_match_exact_match(tmp_path):
    rp = tmp_path / "registry.json"
    _write_registry([
        {"root": "/repo", "language": "go", "server": "gopls", "workspace_id": "ws1", "socket": "/tmp/sock1", "pid": 111},
    ], rp)

    with patch("codenav.lsp.registry.registry_path", return_value=rp):
        entry = longest_prefix_match("/repo")
        assert entry is not None
        assert entry["workspace_id"] == "ws1"


def test_longest_prefix_match_no_match(tmp_path):
    rp = tmp_path / "registry.json"
    _write_registry([
        {"root": "/repo", "language": "go", "server": "gopls", "workspace_id": "ws1", "socket": "/tmp/sock1", "pid": 111},
    ], rp)

    with patch("codenav.lsp.registry.registry_path", return_value=rp):
        entry = longest_prefix_match("/other/file.go")
        assert entry is None


def test_find_all_matching_roots_returns_multiple(tmp_path):
    rp = tmp_path / "registry.json"
    _write_registry([
        {"root": "/repo", "language": "go", "server": "gopls", "workspace_id": "ws1", "socket": "/tmp/sock1", "pid": 111},
        {"root": "/repo/server", "language": "go", "server": "gopls", "workspace_id": "ws2", "socket": "/tmp/sock2", "pid": 222},
        {"root": "/other", "language": "go", "server": "gopls", "workspace_id": "ws3", "socket": "/tmp/sock3", "pid": 333},
    ], rp)

    with patch("codenav.lsp.registry.registry_path", return_value=rp):
        matches = find_all_matching_roots("/repo/server/pkg/main.go")
        assert len(matches) == 2
        wids = {m["workspace_id"] for m in matches}
        assert wids == {"ws1", "ws2"}


def test_find_all_matching_roots_empty(tmp_path):
    rp = tmp_path / "registry.json"
    _write_registry([], rp)

    with patch("codenav.lsp.registry.registry_path", return_value=rp):
        matches = find_all_matching_roots("/any/file.go")
        assert matches == []
