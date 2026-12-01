import argparse
import json
import os
import shutil
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from codenav.constants import COORD, DEFAULT_MAX_CONTEXT_CHARS, DEFAULT_MAX_CONTENT_CHARS, DEFAULT_MAX_RESULTS, EXT_TO_AST_LANG
from codenav.core.models import EngineResponse, Query, Stats
from codenav.engines.base import SearchEngine, build_response
from codenav.filters import classify_filter, pushdown_globs, read_agentignore, score_path
from codenav.parsers import ast_lang_for, ast_pattern_for, infer_symbol, one_based_end_line_from_ast, one_based_pos
from codenav.core.output import attach_content_fields, print_output
from codenav.core.pathutils import rel_path

_verified_ast_grep_cmd: Optional[List[str]] = None
_ast_grep_checked: bool = False


def get_ast_grep_cmd() -> Optional[List[str]]:
    global _verified_ast_grep_cmd, _ast_grep_checked
    if _ast_grep_checked:
        return _verified_ast_grep_cmd
    _ast_grep_checked = True

    candidates = []
    configured = os.environ.get("CODE_NAV_AST_GREP")
    if configured:
        candidates.append(configured.split())
    sg = shutil.which("sg")
    if sg:
        candidates.append([sg])
    ast_grep = shutil.which("ast-grep")
    if ast_grep:
        candidates.append([ast_grep])
    uv = shutil.which("uv")
    if uv:
        candidates.append([uv, "tool", "run", "--from", "ast-grep-cli", "sg"])

    for cmd in candidates:
        try:
            proc = subprocess.run(cmd + ["--version"], capture_output=True, text=True, timeout=2)
            if proc.returncode == 0 and ("ast-grep" in proc.stdout.lower() or "ast-grep" in proc.stderr.lower() or "ast-grep" in proc.stdout):
                _verified_ast_grep_cmd = cmd
                return cmd
        except Exception:
            pass
    return None


def ast_grep_scan_inline(rules_yaml: str, lang: str, path: Path, root: Path, timeout: float,
                         agent_patterns: Iterable[str], include_generated: bool = False) -> Tuple[Optional[List[Dict[str, Any]]], List[str], Optional[Dict[str, Any]]]:
    base_cmd = get_ast_grep_cmd()
    if not base_cmd:
        return None, ["ast-grep not found; install sg/ast-grep or uv"], {
            "code": "AST_GREP_NOT_FOUND",
            "message": "ast-grep is required for parser-backed outline",
            "retryable": False,
        }
    pushed_globs = pushdown_globs(agent_patterns)
    glob_args: List[str] = []
    for glob in pushed_globs:
        glob_args += ["--globs", glob]
    cmd = base_cmd + ["scan", "--inline-rules", rules_yaml, "--json=compact", *glob_args, str(path)]
    try:
        proc = subprocess.run(cmd, cwd=str(root), text=True, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, [f"ast-grep timed out after {timeout}s"], {
            "code": "AST_GREP_TIMEOUT",
            "message": f"ast-grep timed out after {timeout}s",
            "retryable": True,
        }
    if proc.returncode not in (0, 1):
        return None, [proc.stderr.strip()[:800]] if proc.stderr.strip() else [], {
            "code": "AST_GREP_FAILED",
            "message": "ast-grep failed",
            "retryable": True,
        }
    try:
        raw = json.loads(proc.stdout or "[]")
    except json.JSONDecodeError as e:
        return None, [f"failed to parse ast-grep JSON: {e}", proc.stdout[:500]], {
            "code": "AST_GREP_BAD_JSON",
            "message": "ast-grep returned invalid JSON",
            "retryable": True,
        }
    if not isinstance(raw, list):
        raw = []
    return raw, [], None


class AstGrepSearchEngine(SearchEngine):
    """AST-based search engine backed by ast-grep."""

    def execute(self, query: Query) -> EngineResponse:
        search_path = query.path
        root = query.root
        params = query.params
        action = query.action

        lang = ast_lang_for(search_path, params.get("lang"))
        patterns, preset_warnings = ast_pattern_for(
            lang or "", params.get("query", ""), params.get("preset")
        )
        preset = params.get("preset")
        include_content = params.get("include_content", False)
        include_generated = params.get("include_generated", False)
        effective_include_content = include_content or preset in ("types", "classes", "interfaces")
        max_content_chars = params.get("max_content_chars", DEFAULT_MAX_CONTENT_CHARS)
        max_results = params.get("max_results", DEFAULT_MAX_RESULTS) or DEFAULT_MAX_RESULTS

        query_meta: Dict[str, Any] = {
            "text": params.get("query", ""),
            "pattern": patterns[0] if patterns else "",
            "patterns": patterns,
            "preset": preset,
            "path": query.raw_input or str(query.path),
            "mode": "ast",
            "lang": lang,
            "max_results": max_results,
            "include_content": include_content,
            "effective_include_content": effective_include_content,
            "include_generated": include_generated,
            "max_content_chars": max_content_chars,
            "no_snippet": params.get("no_snippet", False),
        }

        if not patterns:
            return build_response(
                action, query_meta, [], Stats(),
                warnings=preset_warnings + ["AST 搜索需要查询模式或预设"],
                ok=False,
                error_code="AST_PATTERN_REQUIRED",
                error_message="请提供 ast-grep 模式或参考 output-schema.md 中支持的 preset",
                error_retryable=False,
            )

        if not lang:
            return build_response(
                action, query_meta, [], Stats(),
                warnings=preset_warnings + ["当 --path 是目录或具有未知扩展名时，AST 搜索需要 --lang"],
                ok=False,
                error_code="AST_LANG_REQUIRED",
                error_message="AST 搜索请传递 --lang go|python|javascript|typescript|...",
                error_retryable=True,
            )

        base_cmd = get_ast_grep_cmd()
        if not base_cmd:
            return build_response(
                action, query_meta, [], Stats(),
                warnings=["未找到 ast-grep；请安装 sg/ast-grep 或 uv"],
                ok=False,
                error_code="AST_GREP_NOT_FOUND",
                error_message="--mode ast 需要安装 ast-grep",
                error_retryable=False,
            )

        agent_patterns = read_agentignore(root)
        pushed_globs = pushdown_globs(agent_patterns, include_generated)
        glob_args: List[str] = []
        for glob in pushed_globs:
            glob_args += ["--globs", glob]

        stdin_source: Optional[str] = None
        stdin_rp: Optional[str] = None
        if search_path.is_file() and search_path.suffix.lower() not in EXT_TO_AST_LANG and lang:
            try:
                stdin_source = search_path.read_text(errors="replace")
                stdin_rp = rel_path(search_path, root)
            except OSError:
                pass

        raw_all = []
        total_raw = 0
        warnings_list: List[str] = list(preset_warnings)

        timeout = params.get("timeout", 30.0)
        for pattern in patterns:
            if stdin_source is not None:
                cmd = base_cmd + ["run", "--pattern", pattern, "--lang", lang, "--json=compact", *glob_args, "--stdin"]
            else:
                cmd = base_cmd + ["run", "--pattern", pattern, "--lang", lang, "--json=compact", *glob_args, str(search_path)]
            try:
                proc = subprocess.run(cmd, cwd=str(root), text=True, input=stdin_source, capture_output=True, timeout=timeout)
            except subprocess.TimeoutExpired:
                warnings_list.append(f"ast-grep 模式 '{pattern}' 在 {timeout} 秒后超时")
                continue

            if proc.returncode not in (0, 1):
                warnings_list.append(f"ast-grep 模式 '{pattern}' 执行失败: {proc.stderr.strip()[:200]}")
                continue

            try:
                raw = json.loads(proc.stdout or "[]")
                if isinstance(raw, list):
                    raw_all.extend(raw)
                    total_raw += len(raw)
            except json.JSONDecodeError as e:
                warnings_list.append(f"无法解析 ast-grep JSON '{pattern}': {e}")
                continue

        if not raw_all and warnings_list and not preset_warnings:
            # All patterns failed
            return build_response(
                action, query_meta, [], Stats(),
                warnings=warnings_list,
                ok=False,
                error_code="AST_GREP_FAILED",
                error_message="ast-grep 搜索失败或超时",
                error_retryable=True,
            )

        filter_counts: Counter[str] = Counter()
        results_by_key: Dict[Tuple[str, int, int, str], Dict[str, Any]] = {}
        content_truncated_count = 0
        context_lines = params.get("context", 2) or 2

        for item in raw_all:
            if not isinstance(item, dict):
                continue
            file_text = item.get("file") or ""
            if not file_text:
                continue
            if file_text == "STDIN" and stdin_rp:
                rp = stdin_rp
            else:
                rp = rel_path(Path(file_text), root)
            reason = classify_filter(rp, agent_patterns, include_generated)
            if reason:
                filter_counts[reason] += 1
                continue
            line, col = one_based_pos(item)
            text = (item.get("text") or item.get("lines") or "").strip("\r\n")

            # Deduplication key
            key = (rp, line, col, text)
            if key in results_by_key:
                continue

            meta = item.get("metaVariables") if isinstance(item.get("metaVariables"), dict) else {}
            symbol = None
            single = meta.get("single") if isinstance(meta.get("single"), dict) else {}
            for preferred in ("NAME", "IDENT", "FUNC", "TYPE"):
                val = single.get(preferred)
                if isinstance(val, dict) and val.get("text"):
                    symbol = val.get("text")
                    break
            if not symbol:
                symbol = infer_symbol(text)
            end_line = one_based_end_line_from_ast(item)

            result_item = {
                "kind": "match",
                "file": rp,
                "line": line,
                "column": col,
                "end_line": end_line,
                "coordinate_system": COORD,
                "score": score_path(rp, params.get("query", ""), params.get("context_file")),
                "source": "ast-grep",
                "language": item.get("language") or lang,
                "symbol": symbol,
                "snippet": text[:DEFAULT_MAX_CONTEXT_CHARS],
                "context": [] if effective_include_content else [line for line in (item.get("lines") or text).splitlines()[: max(1, context_lines * 2 + 1)]],
                "_raw_text": text,
            }
            if params.get("include_meta", False):
                result_item["meta_variables"] = meta

            results_by_key[key] = result_item

        all_results = sorted(results_by_key.values(), key=lambda r: (-r["score"], r["file"], r["line"]))
        truncated = len(all_results) > max_results
        returned = all_results[:max_results]

        content_truncated_count = 0
        for r in returned:
            text = r.pop("_raw_text")
            if effective_include_content:
                is_truncated = attach_content_fields(r, text, "ast-node", max_content_chars)
                if is_truncated:
                    content_truncated_count += 1

        if truncated:
            warnings_list.append(f"AST 结果已在 {max_results} 条条目处截断；请缩小模式或路径范围。")
        if filter_counts:
            warnings_list.append("已过滤的噪声路径：" + ", ".join(f"{k}={v}" for k, v in sorted(filter_counts.items())))
        if content_truncated_count > 0:
            warnings_list.append(f"{content_truncated_count} 个结果的内容被 --max-content-chars={max_content_chars} 截断。")

        stats = Stats(
            total_raw=total_raw,
            returned=len(returned),
            filtered=sum(filter_counts.values()),
            truncated=truncated,
            content_truncated_count=content_truncated_count,
            filter_reasons=dict(sorted(filter_counts.items())),
            pushdown_excludes=len(pushed_globs),
        )

        return build_response(action, query_meta, returned, stats, warnings=warnings_list)


def run_ast_grep(args: argparse.Namespace) -> int:
    """Backward-compatible wrapper: builds Query, runs AstGrepSearchEngine, prints output."""
    query = Query.from_args(args, getattr(args, "action", "search"))
    engine = AstGrepSearchEngine()
    response = engine.execute(query)
    return print_output(response, args, 0 if response.ok else 2)
