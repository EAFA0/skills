"""Go LSP navigation engine — wraps gopls daemon for semantic queries.

Uses runtime registry for daemon routing. Default: no lazy cold-start.
"""

import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from codenav.constants import COORD, DEFAULT_MAX_CONTENT_CHARS, DEFAULT_MAX_RESULTS
from codenav.core.models import EngineResponse, Query, Stats
from codenav.core.pathutils import rel_path, resolve_path
from codenav.engines.base import NavigationEngine, build_response
from codenav.filters import classify_filter, read_agentignore
from codenav.languages.go.provider import GoProvider
from codenav.lsp.manager import LspDaemonManager
from codenav.lsp.registry import touch_entry, upsert_entry
from codenav.lsp.routing import route_navigation
from codenav.engines.extract import enrich_locations_with_content
from codenav.parsers import infer_symbol, parse_location

# --- stderr sanitizer ---

GOPLS_BENIGN_STDERR_PATTERNS = [
    "while diagnosing orphaned files: session is shut down",
    "session is shut down",
]


def sanitize_gopls_stderr(stderr: str) -> Tuple[str, int]:
    """Filter benign gopls lifecycle noise from stderr.

    Returns (clean_stderr, suppressed_count).
    """
    if not stderr:
        return "", 0

    kept: List[str] = []
    suppressed = 0
    for raw in stderr.splitlines():
        line = raw.strip()
        if not line:
            continue
        if any(pattern in line for pattern in GOPLS_BENIGN_STDERR_PATTERNS):
            suppressed += 1
            continue
        kept.append(line)
    return "\n".join(kept), suppressed


# --- gopls location parser ---

def _parse_gopls_locations(
    text: str,
    root: Path,
    relation: str,
    query_location: Optional[Tuple[str, int, int]] = None,
    drop_query_location: bool = False,
) -> Tuple[List[Dict[str, Any]], List[str], int]:
    results: List[Dict[str, Any]] = []
    warnings: List[str] = []
    seen: set[Tuple[str, int, int, str]] = set()
    raw_count = 0
    duplicate_count = 0
    self_count = 0
    filtered_count = 0
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("file://"):
            line = line[len("file://"):]
        m = re.match(r"^(.*?):(\d+):(\d+)(?:-\d+)?(?::|\s|$)", line)
        if not m:
            continue
        raw_count += 1
        p, ln, col = m.group(1), int(m.group(2)), int(m.group(3))
        rp = rel_path(Path(p), root)
        reason = classify_filter(rp, read_agentignore(root))
        if reason:
            filtered_count += 1
            continue
        if drop_query_location and query_location == (rp, ln, col):
            self_count += 1
            continue
        key = (rp, ln, col, relation)
        if key in seen:
            duplicate_count += 1
            continue
        seen.add(key)

        snippet = ""
        context_lines: List[str] = []
        try:
            full_path = Path(p) if Path(p).is_absolute() else (root / p)
            if full_path.exists():
                lines = full_path.read_text(errors="replace").splitlines()
                if 1 <= ln <= len(lines):
                    snippet = lines[ln - 1].strip()
                    start_idx = max(0, ln - 3)
                    end_idx = min(len(lines), ln + 2)
                    context_lines = lines[start_idx:end_idx]
        except OSError:
            pass

        results.append({
            "kind": "location",
            "file": rp,
            "line": ln,
            "column": col,
            "coordinate_system": COORD,
            "symbol": infer_symbol(snippet) if snippet else None,
            "snippet": snippet,
            "context": context_lines,
            "relation": relation,
            "source": "gopls",
            "confidence": "high",
        })
    if duplicate_count:
        warnings.append(f"已去重 {duplicate_count} 个重复的 gopls 位置")
    if self_count:
        warnings.append(f"已从实现查找中过滤掉 {self_count} 个查询位置的声明/结果")
    if filtered_count:
        warnings.append(f"已过滤掉 {filtered_count} 个噪声 gopls 位置")
    return results, warnings, raw_count


# --- navigation engine ---

class GoplsNavigationEngine(NavigationEngine):
    """Semantic navigation via gopls daemon with registry-based routing."""

    _provider = GoProvider()
    _lsp_config = _provider.get_lsp_config()
    _daemon_manager = LspDaemonManager(_lsp_config, "gopls") if _lsp_config else None

    def execute(self, query: Query) -> EngineResponse:
        action = query.action
        relation_map = {
            "definition-at": "definition",
            "implementation-at": "implementation",
            "implementors-at": "implementation",
            "references-at": "references",
        }
        relation = relation_map.get(action, "definition")
        cmd_name = relation_map.get(action, "definition")

        args = query.params
        try:
            file_s, line, col_or_symbol = parse_location(args.get("location", ""))
        except ValueError as e:
            return build_response(
                action, {"location": args.get("location", "")}, [], Stats(),
                warnings=[str(e)], ok=False,
                error_code="BAD_LOCATION", error_message=str(e),
            )

        # Resolve file path
        f, root = resolve_path(file_s, args.get("root"))

        # Resolve column (symbol or numeric)
        if col_or_symbol.isdigit():
            col = int(col_or_symbol)
        else:
            try:
                lines = f.read_text(errors="replace").splitlines()
                if 1 <= line <= len(lines):
                    line_text = lines[line - 1]
                    m = re.search(r'\b' + re.escape(col_or_symbol) + r'\b', line_text)
                    if m:
                        col = m.start() + 1
                    else:
                        idx = line_text.find(col_or_symbol)
                        if idx != -1:
                            col = idx + 1
                        else:
                            raise ValueError(f"在 {file_s} 的第 {line} 行未找到符号 '{col_or_symbol}'")
                else:
                    raise ValueError(f"行号 {line} 超出文件 {file_s} 的范围")
            except OSError:
                return build_response(
                    action, {"location": args.get("location", "")}, [], Stats(),
                    warnings=[f"无法读取文件以解析符号: {file_s}"], ok=False,
                    error_code="FILE_READ_ERROR", error_message=f"无法读取文件以解析符号: {file_s}",
                )
            except ValueError as e:
                return build_response(
                    action, {"location": args.get("location", "")}, [], Stats(),
                    warnings=[str(e)], ok=False,
                    error_code="SYMBOL_NOT_FOUND", error_message=str(e),
                )

        rp = rel_path(f, root)
        include_content = args.get("include_content", False)
        auto_type_like = action == "definition-at"
        effective_include_content = include_content or auto_type_like
        max_content_chars = args.get("max_content_chars", DEFAULT_MAX_CONTENT_CHARS)
        max_results = args.get("max_results", DEFAULT_MAX_RESULTS)
        auto_start = args.get("auto_start", False)

        # Build query metadata
        query_meta: Dict[str, Any] = {
            "cwd": str(Path.cwd()),
            "file": rp,
            "line": line,
            "column": col,
            "coordinate_system": COORD,
            "no_snippet": args.get("no_snippet", False),
            "include_content": include_content,
            "effective_include_content": effective_include_content,
            "content_policy": "explicit" if include_content else ("auto-type-like" if auto_type_like else "preview-only"),
            "max_content_chars": max_content_chars,
            "max_results": max_results,
        }
        if action == "references-at":
            query_meta["include_declaration"] = bool(args.get("include_declaration", False))
        if action in {"implementation-at", "implementors-at"}:
            query_meta["intent"] = args.get("intent", "lsp")

        # Check file type
        if f.suffix != ".go" or not self._daemon_manager:
            return build_response(
                action, query_meta, [], Stats(),
                warnings=["语义导航仅支持 Go 文件且需要可用的 gopls"],
                ok=False,
                error_code="NAVIGATION_UNAVAILABLE",
                error_message="语义导航不可用或未返回结果",
                error_retryable=True,
            )

        # --- Column adjustment for Go ---
        from codenav.languages.go.columns import resolve_go_identifier_column

        col_resolution = resolve_go_identifier_column(f, line, col)
        effective_col = col_resolution.effective_column
        query_meta["original_column"] = col
        query_meta["column"] = effective_col
        query_meta["column_adjusted"] = col_resolution.adjusted
        if col_resolution.adjusted:
            query_meta["column_adjust_reason"] = col_resolution.reason
            query_meta["column_adjust_symbol"] = col_resolution.symbol

        # --- Routing: find daemon via registry ---
        explicit_root = args.get("root")
        routing = route_navigation(str(f), cwd=Path.cwd(), explicit_root=explicit_root)

        query_meta.update({
            "root": str(routing.root),
            "input_location": args.get("location", ""),
            "input_file": file_s,
            "resolved_file": str(routing.resolved_file),
            "path_resolution": routing.path_resolution,
            "engine": "gopls",
            "engine_mode": "daemon",
        })

        timeout_val = args.get("timeout", 30.0)

        # Determine socket: from registry entry or auto-start
        socket: Optional[Path] = None
        daemon_meta: Dict[str, Any] = {}
        daemon_warnings: List[str] = []

        if routing.entry and routing.entry.get("socket"):
            # Check health of registered daemon
            sock_path = Path(routing.entry["socket"])
            if sock_path.exists() and self._daemon_manager.health_check(sock_path):
                socket = sock_path
                daemon_meta = {
                    "daemon_reused": True,
                    "pid": routing.entry.get("pid"),
                    "socket": str(sock_path),
                    "workspace_id": routing.entry.get("workspace_id"),
                }
                touch_entry(str(routing.root))
            else:
                # Registered but unhealthy
                query_meta.update({
                    "socket": routing.entry.get("socket"),
                    "workspace_id": routing.entry.get("workspace_id"),
                })
                return build_response(
                    action, query_meta, [], Stats(),
                    warnings=[f"Registered gopls daemon for {routing.root} is unhealthy. Run 'code-nav lsp start {routing.root}' to restart."],
                    ok=False,
                    error_code="LSP_DAEMON_UNHEALTHY",
                    error_message=f"gopls daemon for {routing.root} is unhealthy",
                    error_retryable=True,
                )

        if not socket and auto_start:
            # Explicit auto-start: allow lazy cold-start
            socket, daemon_meta, daemon_warnings = self._daemon_manager.ensure_daemon(routing.root, timeout_val)
            if socket:
                upsert_entry(
                    root=str(routing.root),
                    language="go",
                    server="gopls",
                    workspace_id=daemon_meta.get("workspace_id", ""),
                    socket=str(socket),
                    pid=daemon_meta.get("pid", -1),
                )

        if not socket:
            query_meta.update({
                "socket": daemon_meta.get("socket"),
                "workspace_id": daemon_meta.get("workspace_id"),
            })
            return build_response(
                action, query_meta, [], Stats(),
                warnings=daemon_warnings + ["No running gopls daemon found for this file. Run 'code-nav lsp start <repo>' first."],
                ok=False,
                error_code="LSP_NOT_STARTED",
                error_message="No running gopls daemon found for this file. Run code-nav lsp start <repo> first.",
                error_retryable=True,
            )

        query_meta.update({
            "socket": daemon_meta.get("socket", str(socket)),
            "daemon_reused": daemon_meta.get("daemon_reused", True),
            "workspace_id": daemon_meta.get("workspace_id"),
        })

        # --- Execute gopls ---
        gopls = shutil.which("gopls")
        loc = f"{f}:{line}:{effective_col}"
        cmd = [gopls, self._daemon_manager.remote_arg(socket), cmd_name]
        if action == "references-at" and bool(args.get("include_declaration", False)):
            cmd.append("-declaration")
        cmd.append(loc)

        try:
            proc = subprocess.run(cmd, cwd=str(routing.root), text=True, capture_output=True, timeout=timeout_val)

            # Sanitize stderr
            clean_stderr, suppressed_count = sanitize_gopls_stderr(proc.stderr)
            if suppressed_count > 0:
                query_meta["gopls_suppressed_stderr_count"] = suppressed_count

            if proc.returncode == 0 and proc.stdout.strip():
                results, nav_warnings, raw_count = _parse_gopls_locations(
                    proc.stdout, routing.root, relation,
                    query_location=(rp, line, effective_col),
                    drop_query_location=action in {"implementation-at", "implementors-at"},
                )
                nav_warnings = daemon_warnings + nav_warnings
                if clean_stderr:
                    nav_warnings.append(f"gopls 警告: {clean_stderr[:500]}")

                if results:
                    # Apply max_results before enrichment
                    results = results[:max_results]

                    results, extract_warnings, stats_diff = enrich_locations_with_content(
                        results, routing.root,
                        include_content=include_content,
                        auto_type_like=auto_type_like,
                        max_content_chars=max_content_chars,
                        timeout=timeout_val
                    )
                    nav_warnings.extend(extract_warnings)

                    stats = Stats(
                        total_raw=raw_count,
                        returned=len(results),
                        filtered=raw_count - len(results),
                        truncated=raw_count > max_results,
                        content_truncated_count=stats_diff["content_truncated_count"],
                        content_unavailable_count=stats_diff["content_unavailable_count"],
                    )
                    return build_response(action, query_meta, results, stats, warnings=nav_warnings)

                # gopls returned output but no parseable locations
                warning = "gopls returned output but no parseable locations"
                if clean_stderr:
                    warning += f" (stderr: {clean_stderr[:500]})"

                # Try retry with other candidate columns
                if col_resolution.adjusted and col_resolution.candidates and len(col_resolution.candidates) > 1:
                    for candidate_col in col_resolution.candidates[1:3]:  # max 2 retries
                        loc_retry = f"{f}:{line}:{candidate_col}"
                        cmd_retry = [gopls, self._daemon_manager.remote_arg(socket), cmd_name]
                        if action == "references-at" and bool(args.get("include_declaration", False)):
                            cmd_retry.append("-declaration")
                        cmd_retry.append(loc_retry)
                        try:
                            proc_retry = subprocess.run(cmd_retry, cwd=str(routing.root), text=True, capture_output=True, timeout=timeout_val)
                            if proc_retry.returncode == 0 and proc_retry.stdout.strip():
                                results, nav_warnings, raw_count = _parse_gopls_locations(
                                    proc_retry.stdout, routing.root, relation,
                                    query_location=(rp, line, candidate_col),
                                    drop_query_location=action in {"implementation-at", "implementors-at"},
                                )
                                if results:
                                    query_meta["column_retry"] = candidate_col
                                    results = results[:max_results]
                                    results, extract_warnings, stats_diff = enrich_locations_with_content(
                                        results, routing.root,
                                        include_content=include_content,
                                        auto_type_like=auto_type_like,
                                        max_content_chars=max_content_chars,
                                        timeout=timeout_val
                                    )
                                    nav_warnings.extend(extract_warnings)
                                    stats = Stats(
                                        total_raw=raw_count,
                                        returned=len(results),
                                        filtered=raw_count - len(results),
                                        truncated=raw_count > max_results,
                                        content_truncated_count=stats_diff["content_truncated_count"],
                                        content_unavailable_count=stats_diff["content_unavailable_count"],
                                    )
                                    return build_response(action, query_meta, results, stats, warnings=daemon_warnings + nav_warnings)
                        except (subprocess.TimeoutExpired, OSError):
                            continue
            else:
                warning = (clean_stderr or proc.stdout or "gopls returned no result").strip()[:500]
        except subprocess.TimeoutExpired:
            warning = f"gopls remote call timed out after {timeout_val}s; retry with --timeout 60 for cold large workspaces."
        except OSError as e:
            warning = str(e)

        extra_warnings = []
        if action in {"implementation-at", "implementors-at"}:
            extra_warnings.append("implementation-at 是原始 LSP 语义；请验证光标是否在接口/类型/方法 token 上")

        return build_response(
            action, query_meta, [], Stats(),
            warnings=daemon_warnings + [warning] + extra_warnings,
            ok=False,
            error_code="NAVIGATION_UNAVAILABLE",
            error_message="语义导航不可用或未返回结果",
            error_retryable=True,
        )
