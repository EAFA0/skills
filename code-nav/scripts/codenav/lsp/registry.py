"""Runtime LSP daemon registry — persistent index for root→socket routing.

Thread-safe via file locking. Not the sole source of truth — always verify
with health check before using entries.
"""

import fcntl
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional


def _uid() -> int:
    try:
        return os.getuid()
    except AttributeError:
        return 0


def registry_dir() -> Path:
    base = os.environ.get("XDG_RUNTIME_DIR")
    if base:
        root = Path(base) / "code-nav" / "lsp"
    else:
        root = Path(tempfile.gettempdir()) / f"code-nav-{_uid()}" / "lsp"
    root.mkdir(parents=True, exist_ok=True)
    return root


def registry_path() -> Path:
    return registry_dir() / "registry.json"


def _lock_path() -> Path:
    return registry_dir() / "registry.lock"


def _load_entries() -> List[Dict[str, Any]]:
    rp = registry_path()
    if not rp.exists():
        return []
    try:
        data = json.loads(rp.read_text())
        return data.get("entries", [])
    except (json.JSONDecodeError, OSError):
        return []


def _save_entries(entries: List[Dict[str, Any]]) -> None:
    payload = {
        "version": 1,
        "updated_at": time.time(),
        "entries": entries,
    }
    rp = registry_path()
    rp.parent.mkdir(parents=True, exist_ok=True)
    tmp = rp.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2))
    tmp.replace(rp)


def _acquire_lock() -> Any:
    lp = _lock_path()
    lp.parent.mkdir(parents=True, exist_ok=True)
    lock_file = lp.open("a+")
    fcntl.flock(lock_file, fcntl.LOCK_EX)
    return lock_file


def _release_lock(lock_file: Any) -> None:
    try:
        fcntl.flock(lock_file, fcntl.LOCK_UN)
    except Exception:
        pass
    try:
        lock_file.close()
    except Exception:
        pass


def upsert_entry(
    root: str,
    language: str,
    server: str,
    workspace_id: str,
    socket: str,
    pid: int,
    started_at: Optional[float] = None,
) -> Dict[str, Any]:
    """Insert or update a registry entry for a root."""
    lock = _acquire_lock()
    try:
        entries = _load_entries()
        now = time.time()
        for e in entries:
            if e.get("root") == root:
                e.update({
                    "language": language,
                    "server": server,
                    "workspace_id": workspace_id,
                    "socket": socket,
                    "pid": pid,
                    "started_at": started_at or now,
                    "last_used_at": now,
                })
                _save_entries(entries)
                return dict(e)
        entry = {
            "root": root,
            "language": language,
            "server": server,
            "workspace_id": workspace_id,
            "socket": socket,
            "pid": pid,
            "started_at": started_at or now,
            "last_used_at": now,
        }
        entries.append(entry)
        _save_entries(entries)
        return dict(entry)
    finally:
        _release_lock(lock)


def remove_entry(root: str) -> Optional[Dict[str, Any]]:
    """Remove a registry entry by root. Returns the removed entry or None."""
    lock = _acquire_lock()
    try:
        entries = _load_entries()
        for i, e in enumerate(entries):
            if e.get("root") == root:
                removed = entries.pop(i)
                _save_entries(entries)
                return removed
        return None
    finally:
        _release_lock(lock)


def list_entries() -> List[Dict[str, Any]]:
    """Return all registry entries (no lock needed for reads)."""
    return _load_entries()


def touch_entry(root: str) -> None:
    """Update last_used_at for a root."""
    lock = _acquire_lock()
    try:
        entries = _load_entries()
        for e in entries:
            if e.get("root") == root:
                e["last_used_at"] = time.time()
                _save_entries(entries)
                return
    finally:
        _release_lock(lock)


def longest_prefix_match(file_path: str) -> Optional[Dict[str, Any]]:
    """Find the registry entry whose root is the longest prefix of file_path."""
    entries = _load_entries()
    best: Optional[Dict[str, Any]] = None
    best_len = 0
    for e in entries:
        root = e.get("root", "")
        if not root:
            continue
        rp = str(Path(root).resolve())
        fp = str(Path(file_path).resolve())
        if fp.startswith(rp + os.sep) or fp == rp:
            if len(rp) > best_len:
                best = e
                best_len = len(rp)
    return best


def find_all_matching_roots(file_path: str) -> List[Dict[str, Any]]:
    """Find all registry entries whose root is a prefix of file_path."""
    entries = _load_entries()
    result = []
    for e in entries:
        root = e.get("root", "")
        if not root:
            continue
        rp = str(Path(root).resolve())
        fp = str(Path(file_path).resolve())
        if fp.startswith(rp + os.sep) or fp == rp:
            result.append(e)
    return result
