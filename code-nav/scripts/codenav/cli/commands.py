"""CLI command handlers — thin dispatch layer.

Each handler: builds Query → calls engine → prints output.
"""

import argparse
import shutil
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

from codenav.core.models import EngineResponse, ErrorInfo, Query, Stats
from codenav.core.output import print_output
from codenav.core.pathutils import resolve_path


def tool_status(name: str, command: Optional[List[str]], required: bool, purpose: str, install_hints: str) -> Dict[str, Any]:
    if command:
        path = command[0] if Path(command[0]).is_absolute() else shutil.which(command[0]) or command[0]
        return {"name": name, "available": True, "required": required, "command": command, "path": path, "purpose": purpose, "install_hints": install_hints}
    return {"name": name, "available": False, "required": required, "command": None, "path": None, "purpose": purpose, "install_hints": install_hints}


def handle_doctor(args: argparse.Namespace) -> int:
    from codenav.engines.astgrep import get_ast_grep_cmd
    import codenav

    _, root = resolve_path(".", getattr(args, "root", None))

    rg_path = shutil.which("rg")
    rg_cmd = [rg_path] if rg_path else None
    ast_cmd = get_ast_grep_cmd()
    gopls_path = shutil.which("gopls")
    tools = [
        tool_status("rg", rg_cmd, True, "正则和字面量搜索", "apt install ripgrep / brew install ripgrep"),
        tool_status("ast-grep", ast_cmd, False, "用于 search --mode ast 的 AST 搜索 (已验证)", "uv tool install ast-grep-cli / cargo install ast-grep"),
        tool_status("gopls", [gopls_path] if gopls_path else None, False, "Go 定义/实现/引用", "go install golang.org/x/tools/gopls@latest"),
    ]

    warnings = []
    missing_tools = []
    ok = True

    # Check gopls index health for P1
    if gopls_path and Path(root, "go.mod").exists():
        try:
            import subprocess
            proc = subprocess.run([gopls_path, "check", "go.mod"], cwd=str(root), text=True, capture_output=True, timeout=5.0)
            if proc.stderr and "bad semantic version" in proc.stderr:
                warnings.append("gopls 索引异常：检测到不兼容的 module version (如 kitex_gen 的 1.21.1-f!p!i!c)。在此环境下 gopls 可能会频繁回退到正则，且跨文件定义查找可能失效。建议使用内部定制版 gopls 或在调研时充分利用 find-symbol。")
        except Exception:
            pass
    if not rg_path:
        warnings.append("缺少 ripgrep (rg)；基本的文本和符号搜索将不可用。")
        ok = False
    if not ast_cmd:
        warnings.append("缺少 ast-grep (sg) 或验证失败；--mode ast 将不可用，结构大纲将回退到正则表达式。")
        for t in tools:
            if t["name"] == "ast-grep":
                t["available"] = False
                t["path"] = shutil.which("sg") or shutil.which("ast-grep")

    for t in tools:
        if not t["available"] and t.get("install_hints"):
            missing_tools.append(f"{t['name']}: {t['install_hints']}")

    if missing_tools:
        warnings.insert(0, "## Missing tools — install commands\n" + "\n".join(missing_tools))

    results = [{"kind": "tool", **t} for t in tools]

    # Compute overall status
    if not ok:
        overall_status = "unusable"
    elif not ast_cmd or any("gopls 索引异常" in w for w in warnings):
        overall_status = "degraded"
    else:
        overall_status = "good"

    info = {
        "cwd": str(Path.cwd()),
        "root": str(root),
        "script_path": str(Path(codenav.__file__).parent.parent),
        "version": codenav.__version__,
        "overall_status": overall_status,
    }
    response = EngineResponse(
        ok=ok,
        action="doctor",
        query=info,
        results=results,
        stats=Stats(total_raw=len(results), returned=len(results)),
        warnings=warnings,
        error=None,
    )
    return print_output(response, args, 0 if ok else 2)


def handle_version(args: argparse.Namespace) -> int:
    import sys
    import codenav

    _, root = resolve_path(".", getattr(args, "root", None))
    info = {
        "version": codenav.__version__,
        "script_path": str(Path(codenav.__file__).parent.parent),
        "package_path": str(Path(codenav.__file__).parent),
        "cwd": str(Path.cwd()),
        "root": str(root),
        "python_version": sys.version,
    }
    response = EngineResponse(
        ok=True,
        action="version",
        query=info,
        results=[],
        stats=Stats(),
    )
    return print_output(response, args, 0)


def _get_search_paths(args: argparse.Namespace) -> List[str]:
    """Extract search paths from args, handling multi --path and default."""
    paths = getattr(args, "path", None)
    if not paths:
        return ["."]
    if isinstance(paths, str):
        return [paths]
    return list(paths)


def _run_multi_path(args: argparse.Namespace, action: str, paths: List[str]) -> EngineResponse:
    """Run engine across multiple paths, merge results."""
    from codenav.engines.ripgrep import RipgrepSearchEngine

    if args.mode == "ast":
        from codenav.engines.astgrep import AstGrepSearchEngine

    all_results: List[Dict[str, Any]] = []
    all_warnings: List[str] = []
    total_raw = 0
    total_filtered = 0
    any_truncated = False
    filter_reasons: Counter = Counter()
    ok = True
    query_meta: Dict[str, Any] = {}

    for p in paths:
        args_copy = argparse.Namespace(**vars(args))
        args_copy.path = p
        query = Query.from_args(args_copy, action)

        if args.mode == "ast":
            engine = AstGrepSearchEngine()
        else:
            engine = RipgrepSearchEngine()

        response = engine.execute(query)
        if not response.ok:
            ok = False
        all_results.extend(response.results)
        all_warnings.extend(response.warnings)
        total_raw += response.stats.total_raw
        total_filtered += response.stats.filtered
        any_truncated = any_truncated or response.stats.truncated
        for k, v in response.stats.filter_reasons.items():
            filter_reasons[k] += v
        if not query_meta:
            query_meta = response.query

    # Update query meta to reflect multi-path
    query_meta["input_path"] = ", ".join(paths)
    query_meta["paths"] = paths

    # Deduplicate by (file, line)
    seen = set()
    deduped = []
    for r in all_results:
        key = (r.get("file"), r.get("line"))
        if key not in seen:
            seen.add(key)
            deduped.append(r)
    all_results = deduped

    # Re-sort by score desc
    all_results.sort(key=lambda r: (-r.get("score", 0), r.get("file", ""), r.get("line", 0)))

    max_results = getattr(args, "max_results", 50)
    truncated = len(all_results) > max_results or any_truncated
    results = all_results[:max_results]

    stats = Stats(
        total_raw=total_raw,
        returned=len(results),
        filtered=total_filtered,
        truncated=truncated,
        filter_reasons=dict(filter_reasons),
    )

    return EngineResponse(
        ok=ok,
        action=action,
        query=query_meta,
        results=results,
        stats=stats,
        warnings=all_warnings,
    )


def handle_search(args: argparse.Namespace) -> int:
    """Dispatch search to ripgrep or ast-grep engine based on mode."""
    paths = _get_search_paths(args)
    if len(paths) > 1:
        response = _run_multi_path(args, "search", paths)
        return print_output(response, args, 0 if response.ok else 2)

    # Single path: restore args.path as string for Query.from_args
    args.path = paths[0]
    query = Query.from_args(args, "search")
    if args.mode == "ast":
        from codenav.engines.astgrep import AstGrepSearchEngine
        engine = AstGrepSearchEngine()
    else:
        from codenav.engines.ripgrep import RipgrepSearchEngine
        engine = RipgrepSearchEngine()
    response = engine.execute(query)
    return print_output(response, args, 0 if response.ok else 2)


def handle_find_symbol(args: argparse.Namespace) -> int:
    """Dispatch find-symbol to ripgrep engine."""
    from codenav.engines.ripgrep import RipgrepSearchEngine

    args.query = args.name
    args.mode = "symbol"
    args.lang = None
    args.preset = None
    args.context_file = None

    paths = _get_search_paths(args)
    if len(paths) > 1:
        response = _run_multi_path(args, "find-symbol", paths)
        return print_output(response, args, 0 if response.ok else 2)

    args.path = paths[0]
    query = Query.from_args(args, "find-symbol")
    engine = RipgrepSearchEngine()
    response = engine.execute(query)
    return print_output(response, args, 0 if response.ok else 2)


def handle_outline(args: argparse.Namespace) -> int:
    """Dispatch outline-file to outline engine."""
    from codenav.engines.outline import FileOutlineEngine

    query = Query.from_args(args, "outline-file")
    engine = FileOutlineEngine()
    response = engine.execute(query)
    return print_output(response, args, 0 if response.ok else 2)


def handle_read_symbol(args: argparse.Namespace) -> int:
    """Dispatch read-symbol to the read-symbol engine."""
    from codenav.engines.readsymbol import ReadSymbolEngine

    query = Query.from_args(args, "read-symbol")
    engine = ReadSymbolEngine()
    response = engine.execute(query)
    return print_output(response, args, 0 if response.ok else 2)


def handle_navigation(args: argparse.Namespace, action: str, relation: str) -> int:
    """Dispatch semantic navigation to Go LSP engine."""
    from codenav.languages.go.lsp import GoplsNavigationEngine

    query = Query.from_args(args, action)
    engine = GoplsNavigationEngine()
    response = engine.execute(query)
    return print_output(response, args, 0 if response.ok else 1)


def handle_implementors(args: argparse.Namespace) -> int:
    """Dispatch implementors-at to Go LSP engine."""
    from codenav.languages.go.lsp import GoplsNavigationEngine

    args_dict = vars(args)
    args_dict["intent"] = "interface-implementors"
    query = Query.from_args(args, "implementors-at")
    engine = GoplsNavigationEngine()
    response = engine.execute(query)
    return print_output(response, args, 0 if response.ok else 1)


def handle_lsp_start(args: argparse.Namespace) -> int:
    """Start or reuse root-scoped LSP daemons for given paths."""
    from codenav.lsp.manager import LspDaemonManager, workspace_id
    from codenav.lsp.registry import upsert_entry
    from codenav.lsp.routing import go_root_detect
    from codenav.languages.go.provider import GoProvider

    cwd = Path.cwd()
    explicit_root = getattr(args, "root", None)
    timeout = getattr(args, "timeout", 30.0)

    go_provider = GoProvider()
    go_config = go_provider.get_lsp_config()
    go_manager = LspDaemonManager(go_config, "gopls") if go_config else None

    results: List[Dict[str, Any]] = []
    warnings: List[str] = []
    any_success = False
    any_attempted = False

    for input_path_str in args.paths:
        input_path = Path(input_path_str)
        if not input_path.is_absolute():
            if explicit_root:
                input_path = (Path(explicit_root) / input_path).resolve()
            else:
                input_path = (cwd / input_path).resolve()

        go_root = go_root_detect(input_path)
        if not go_root:
            results.append({
                "kind": "lsp-daemon",
                "input_path": str(input_path),
                "language": "unknown",
                "status": "skipped",
                "reason": "no supported language marker found",
            })
            continue

        any_attempted = True

        if not go_manager:
            results.append({
                "kind": "lsp-daemon",
                "input_path": str(input_path),
                "root": str(go_root),
                "language": "go",
                "server": "gopls",
                "status": "failed",
                "reason": "gopls not available",
            })
            warnings.append("gopls not found; install the Go language server")
            continue

        socket, daemon_meta, daemon_warnings = go_manager.ensure_daemon(go_root, timeout)
        warnings.extend(daemon_warnings)

        wid = workspace_id(go_root)
        if socket:
            any_success = True
            upsert_entry(
                root=str(go_root),
                language="go",
                server="gopls",
                workspace_id=wid,
                socket=str(socket),
                pid=daemon_meta.get("pid", -1),
            )
            results.append({
                "kind": "lsp-daemon",
                "input_path": str(input_path),
                "root": str(go_root),
                "language": "go",
                "server": "gopls",
                "workspace_id": wid,
                "socket": str(socket),
                "pid": daemon_meta.get("pid"),
                "daemon_reused": daemon_meta.get("daemon_reused", False),
                "healthy": True,
            })
        else:
            results.append({
                "kind": "lsp-daemon",
                "input_path": str(input_path),
                "root": str(go_root),
                "language": "go",
                "server": "gopls",
                "workspace_id": wid,
                "status": "failed",
                "reason": "daemon did not become ready",
            })

    ok = any_success if any_attempted else True
    error = None
    if any_attempted and not any_success:
        error = ErrorInfo(
            code="NO_LSP_STARTED",
            message="No LSP daemon could be started. Check warnings for details.",
            retryable=True,
        )

    response = EngineResponse(
        ok=ok,
        action="lsp-start",
        query={
            "paths": args.paths,
            "cwd": str(cwd),
            "root": explicit_root,
        },
        results=results,
        stats=Stats(total_raw=len(args.paths), returned=len(results)),
        warnings=warnings,
        error=error,
    )
    return print_output(response, args, 0 if ok else 1)


def handle_lsp_status(args: argparse.Namespace) -> int:
    """Report LSP daemon status from registry."""
    from codenav.lsp.manager import LspDaemonManager
    from codenav.lsp.registry import list_entries, longest_prefix_match
    from codenav.lsp.routing import go_root_detect
    from codenav.languages.go.provider import GoProvider

    cwd = Path.cwd()
    explicit_root = getattr(args, "root", None)

    go_provider = GoProvider()
    go_config = go_provider.get_lsp_config()
    go_manager = LspDaemonManager(go_config, "gopls") if go_config else None

    results: List[Dict[str, Any]] = []
    warnings: List[str] = []

    if args.paths:
        # Filter by paths
        seen_roots: set[str] = set()
        for input_path_str in args.paths:
            input_path = Path(input_path_str)
            if not input_path.is_absolute():
                if explicit_root:
                    input_path = (Path(explicit_root) / input_path).resolve()
                else:
                    input_path = (cwd / input_path).resolve()

            go_root = go_root_detect(input_path)
            if go_root:
                root_str = str(go_root)
                if root_str not in seen_roots:
                    seen_roots.add(root_str)
                    entry = longest_prefix_match(root_str)
                    if entry:
                        results.append(_build_status_result(entry, go_manager))
                    else:
                        results.append({
                            "kind": "lsp-daemon",
                            "root": root_str,
                            "language": "go",
                            "server": "gopls",
                            "healthy": False,
                            "reason": "not registered",
                        })
            else:
                results.append({
                    "kind": "lsp-daemon",
                    "input_path": str(input_path),
                    "language": "unknown",
                    "status": "skipped",
                    "reason": "no supported language marker found",
                })
    else:
        # List all registry entries
        entries = list_entries()
        if not entries:
            warnings.append("No LSP daemons registered. Run 'code-nav lsp start <repo>' first.")
        for entry in entries:
            results.append(_build_status_result(entry, go_manager))

    response = EngineResponse(
        ok=True,
        action="lsp-status",
        query={
            "paths": args.paths,
            "cwd": str(cwd),
            "root": explicit_root,
        },
        results=results,
        stats=Stats(total_raw=len(results), returned=len(results)),
        warnings=warnings,
    )
    return print_output(response, args, 0)


def _build_status_result(entry: Dict[str, Any], go_manager: Any) -> Dict[str, Any]:
    """Build a status result dict from a registry entry."""
    from codenav.lsp.manager import _pid_alive
    from pathlib import Path

    pid = entry.get("pid", -1)
    socket_path = entry.get("socket", "")
    socket_exists = Path(socket_path).exists() if socket_path else False
    pid_alive = _pid_alive(pid) if pid else False

    healthy = False
    if go_manager and socket_exists and pid_alive:
        healthy = go_manager.health_check(Path(socket_path))

    return {
        "kind": "lsp-daemon",
        "root": entry.get("root"),
        "language": entry.get("language"),
        "server": entry.get("server"),
        "workspace_id": entry.get("workspace_id"),
        "socket": socket_path,
        "pid": pid,
        "pid_alive": pid_alive,
        "socket_exists": socket_exists,
        "healthy": healthy,
        "started_at": entry.get("started_at"),
        "last_used_at": entry.get("last_used_at"),
    }


def handle_lsp_stop(args: argparse.Namespace) -> int:
    """Stop root-scoped LSP daemons."""
    from codenav.lsp.manager import LspDaemonManager
    from codenav.lsp.registry import list_entries, remove_entry
    from codenav.lsp.routing import go_root_detect
    from codenav.languages.go.provider import GoProvider

    cwd = Path.cwd()
    explicit_root = getattr(args, "root", None)

    go_provider = GoProvider()
    go_config = go_provider.get_lsp_config()
    go_manager = LspDaemonManager(go_config, "gopls") if go_config else None

    results: List[Dict[str, Any]] = []
    warnings: List[str] = []

    if args.paths:
        targets: List[Path] = []
        for input_path_str in args.paths:
            input_path = Path(input_path_str)
            if not input_path.is_absolute():
                if explicit_root:
                    input_path = (Path(explicit_root) / input_path).resolve()
                else:
                    input_path = (cwd / input_path).resolve()
            go_root = go_root_detect(input_path)
            if go_root:
                targets.append(go_root)
            else:
                warnings.append(f"No Go root found for {input_path_str}")
    else:
        # Stop all registered daemons
        entries = list_entries()
        targets = [Path(e["root"]) for e in entries if e.get("root")]

    for root in targets:
        root_str = str(root)
        if go_manager:
            stop_result = go_manager.stop_daemon(root)
            results.append({
                "kind": "lsp-daemon",
                "root": root_str,
                "server": "gopls",
                "pid": stop_result.get("pid"),
                "stopped": stop_result.get("stopped", False),
            })
        else:
            results.append({
                "kind": "lsp-daemon",
                "root": root_str,
                "server": "gopls",
                "stopped": False,
                "reason": "gopls manager not available",
            })
        remove_entry(root_str)

    if not targets:
        warnings.append("No LSP daemons to stop. Run 'code-nav lsp status' to see registered daemons.")

    response = EngineResponse(
        ok=True,
        action="lsp-stop",
        query={
            "paths": args.paths,
            "cwd": str(cwd),
            "root": explicit_root,
        },
        results=results,
        stats=Stats(total_raw=len(targets), returned=len(results)),
        warnings=warnings,
    )
    return print_output(response, args, 0)
