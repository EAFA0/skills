"""Generic LSP daemon lifecycle manager.

Handles socket/pid/lock/health-check for any language server.
Language-specific config is provided via LspConfig from the language provider.
"""

import fcntl
import hashlib
import json
import os
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from codenav.languages.base import LspConfig


def _uid() -> int:
    try:
        return os.getuid()
    except AttributeError:
        return 0


def runtime_dir() -> Path:
    base = os.environ.get("XDG_RUNTIME_DIR")
    if base:
        root = Path(base) / "code-nav" / "lsp"
    else:
        root = Path(tempfile.gettempdir()) / f"code-nav-{_uid()}" / "lsp"
    root.mkdir(parents=True, exist_ok=True)
    return root


def workspace_id(root: Path) -> str:
    real = str(root.resolve())
    return hashlib.sha1(real.encode("utf-8")).hexdigest()[:16]


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _read_pid(path: Path) -> Optional[int]:
    try:
        return int(path.read_text().strip())
    except (OSError, ValueError):
        return None


class LspDaemonManager:
    """Manages a persistent language server daemon for a workspace root."""

    def __init__(self, config: LspConfig, server_id: str):
        self._config = config
        self._server_id = server_id

    def _state_paths(self, root: Path) -> Dict[str, Path]:
        rid = workspace_id(root)
        base = runtime_dir() / self._server_id
        base.mkdir(parents=True, exist_ok=True)
        return {
            "socket": base / f"{rid}.sock",
            "pid": base / f"{rid}.pid",
            "lock": base / f"{rid}.lock",
            "state": base / f"{rid}.json",
        }

    def _write_state(self, paths: Dict[str, Path], root: Path, pid: int, socket: Path, reused: bool) -> None:
        payload = {
            "root": str(root.resolve()),
            "pid": pid,
            "socket": str(socket),
            "workspace_id": workspace_id(root),
            "updated_at": time.time(),
            "reused": reused,
        }
        try:
            paths["state"].write_text(json.dumps(payload, ensure_ascii=False, indent=2))
        except OSError:
            pass

    def _cleanup(self, paths: Dict[str, Path]) -> None:
        for key in ("socket", "pid", "state"):
            try:
                paths[key].unlink()
            except FileNotFoundError:
                pass
            except OSError:
                pass

    def remote_arg(self, socket: Path) -> str:
        return self._config.remote_arg_template.format(addr=f"unix;{socket}")

    def health_check(self, socket: Path, timeout: float = 2.0) -> bool:
        try:
            cmd = [self._config.binary, self.remote_arg(socket)] + self._config.version_args
            proc = subprocess.run(cmd, text=True, capture_output=True, timeout=timeout)
            return proc.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            return False

    def ensure_daemon(self, root: Path, timeout: float = 30.0) -> Tuple[Optional[Path], Dict[str, Any], List[str]]:
        """Ensure a persistent daemon exists for root.

        Returns (socket_path, metadata, warnings). socket_path is None when unavailable.
        """
        warnings: List[str] = []
        binary = shutil.which(self._config.binary)
        meta: Dict[str, Any] = {
            "engine_mode": "daemon",
            "root": str(root.resolve()),
            "workspace_id": workspace_id(root),
            "daemon_reused": False,
            "server_id": self._server_id,
        }
        if not binary:
            warnings.append(f"{self._config.binary} not found; install the language server")
            return None, meta, warnings

        paths = self._state_paths(root)
        sock = paths["socket"]
        meta["socket"] = str(sock)
        lock_path = paths["lock"]
        lock_path.parent.mkdir(parents=True, exist_ok=True)

        deadline = time.monotonic() + max(timeout, 0.1)
        with lock_path.open("a+") as lock_file:
            fcntl.flock(lock_file, fcntl.LOCK_EX)

            pid = _read_pid(paths["pid"])
            if sock.exists() and (pid is None or _pid_alive(pid)) and self.health_check(sock, timeout=min(2.0, max(0.5, timeout))):
                meta.update({"daemon_reused": True, "pid": pid})
                self._write_state(paths, root, pid or -1, sock, True)
                return sock, meta, warnings

            if pid and not _pid_alive(pid):
                warnings.append(f"removed stale {self._server_id} daemon state for pid {pid}")
            elif sock.exists():
                warnings.append(f"removed stale/unhealthy {self._server_id} socket")
            self._cleanup(paths)

            listen_addr = f"unix;{sock}"
            listen_arg = self._config.listen_arg_template.format(addr=listen_addr)
            cmd = [binary, listen_arg]
            if self._config.listen_timeout_arg:
                cmd += [self._config.listen_timeout_arg, self._config.listen_timeout_default]

            try:
                proc = subprocess.Popen(
                    cmd,
                    cwd=str(root),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
            except OSError as e:
                warnings.append(f"failed to start {self._server_id} daemon: {e}")
                return None, meta, warnings

            paths["pid"].write_text(str(proc.pid))
            meta["pid"] = proc.pid
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    warnings.append(f"{self._server_id} daemon exited during startup with code {proc.returncode}")
                    self._cleanup(paths)
                    return None, meta, warnings
                if sock.exists() and self.health_check(sock, timeout=1.0):
                    self._write_state(paths, root, proc.pid, sock, False)
                    return sock, meta, warnings
                time.sleep(0.2)

            warnings.append(f"{self._server_id} daemon did not become ready within {timeout}s")
            return None, meta, warnings

    def stop_daemon(self, root: Path) -> Dict[str, Any]:
        paths = self._state_paths(root)
        pid = _read_pid(paths["pid"])
        stopped = False
        if pid and _pid_alive(pid):
            try:
                os.kill(pid, signal.SIGTERM)
                stopped = True
            except OSError:
                pass
        self._cleanup(paths)
        return {
            "root": str(root.resolve()),
            "workspace_id": workspace_id(root),
            "pid": pid,
            "stopped": stopped,
            "socket": str(paths["socket"]),
        }

    def status(self, root: Path) -> Dict[str, Any]:
        paths = self._state_paths(root)
        pid = _read_pid(paths["pid"])
        binary = shutil.which(self._config.binary)
        healthy = bool(binary and paths["socket"].exists() and (pid is None or _pid_alive(pid)) and self.health_check(paths["socket"]))
        return {
            "root": str(root.resolve()),
            "workspace_id": workspace_id(root),
            "pid": pid,
            "pid_alive": _pid_alive(pid) if pid else False,
            "socket": str(paths["socket"]),
            "socket_exists": paths["socket"].exists(),
            "healthy": healthy,
        }
