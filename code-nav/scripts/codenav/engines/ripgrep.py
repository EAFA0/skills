import re
import argparse
import json
import shutil
import subprocess
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Tuple

from codenav.constants import COORD, DEFAULT_MAX_CONTEXT_CHARS, DEFAULT_MAX_CONTENT_CHARS, DEFAULT_MAX_RESULTS
from codenav.core.models import EngineResponse, Query, Stats
from codenav.engines.base import SearchEngine, build_response
from codenav.filters import classify_filter, pushdown_globs, read_agentignore, score_path
from codenav.parsers import infer_symbol, symbol_declaration_regex
from codenav.core.output import attach_content_fields, print_output
from codenav.core.pathutils import rel_path


class RipgrepSearchEngine(SearchEngine):
    """Text/symbol search engine backed by ripgrep."""

    def execute(self, query: Query) -> EngineResponse:
        search_path = query.path
        root = query.root
        params = query.params
        action = query.action

        agent_patterns = read_agentignore(root)
        max_results = params.get("max_results") or DEFAULT_MAX_RESULTS
        warnings: List[str] = []
        filter_counts: Counter[str] = Counter()
        raw_matches = 0
        results_by_key: Dict[Tuple[str, int], Dict[str, Any]] = {}
        max_content_chars = params.get("max_content_chars", DEFAULT_MAX_CONTENT_CHARS)
        include_content = params.get("include_content", False)
        include_generated = params.get("include_generated", False)
        content_truncated_count = 0

        mode = params.get("mode", "regex")
        query_text = params.get("query", "")

        # Build query metadata for response
        query_meta: Dict[str, Any] = {
            "cwd": str(Path.cwd()),
            "root": str(root),
            "input_path": query.raw_input or str(query.path),
            "resolved_path": str(search_path),
            "path_resolution": query.path_resolution or "cwd-relative",
            "text": query_text,
            "pattern": query_text,  # may be overridden below for symbol mode
            "path": query.raw_input or str(query.path),
            "mode": mode,
            "max_results": max_results,
            "include_content": include_content,
            "effective_include_content": include_content,
            "include_generated": include_generated,
            "max_content_chars": max_content_chars,
            "no_snippet": params.get("no_snippet", False),
        }

        rg = shutil.which("rg")
        if not rg:
            return build_response(
                action, query_meta, [], Stats(),
                warnings=["未找到 ripgrep (rg)"],
                ok=False,
                error_code="RG_NOT_FOUND",
                error_message="搜索需要安装 ripgrep (rg)",
                error_retryable=False,
            )

        if not query_text and mode != "ast":
            return build_response(
                action, query_meta, [], Stats(),
                warnings=["正则/字面量/符号搜索需要查询字符串"],
                ok=False,
                error_code="QUERY_REQUIRED",
                error_message="请提供查询字符串或使用 --mode ast --preset <name>",
                error_retryable=False,
            )

        pushed_globs = pushdown_globs(agent_patterns, include_generated)

        count_only = params.get("count_only", False)
        if count_only:
            return self._execute_count_only(
                rg, query_text, mode, search_path, root, params,
                agent_patterns, pushed_globs, filter_counts, query_meta, action, max_results,
            )

        ctx_cmd = []
        before = params.get("before_context", 0) or 0
        after = params.get("after_context", 0) or 0
        ctx = params.get("context", 2) or 2
        if before > 0 or after > 0:
            if after > 0:
                ctx_cmd += ["-A", str(after)]
            if before > 0:
                ctx_cmd += ["-B", str(before)]
        else:
            ctx_cmd = ["-C", str(ctx)]

        cmd = [rg, "--json", "--line-number", "--column"] + ctx_cmd

        for glob in pushed_globs:
            cmd += ["--glob", glob]

        glob_arg = params.get("glob")
        if glob_arg:
            for g in glob_arg:
                cmd += ["--glob", g]
        include_arg = params.get("include")
        if include_arg:
            for g in include_arg:
                cmd += ["--glob", g]
        exclude_arg = params.get("exclude")
        if exclude_arg:
            for g in exclude_arg:
                cmd += ["--glob", f"!{g}"]

        search_query = query_text
        if mode == "literal":
            cmd.append("--fixed-strings")
        elif mode == "symbol":
            lang = params.get("lang")
            kind = params.get("kind")
            match_mode = params.get("match", "exact")
            search_query = symbol_declaration_regex(query_text, lang=lang, kind=kind, match_mode=match_mode)
            query_meta["pattern"] = search_query
        elif mode == "regex":
            # Normalize BRE-style alternation (e.g. "foo\|bar") to ERE (rg uses Rust regex)
            # In Rust regex, `|` is the alternation operator; `\|` matches a literal pipe.
            # Users coming from grep/BRE background often write `\|` expecting alternation.
            normalized = re.sub(r"\\\|", "|", query_text)
            if normalized != query_text:
                query_meta["normalized_from"] = query_text
                search_query = normalized
                query_meta["pattern"] = normalized

        cmd += [search_query, str(search_path)]

        timeout = params.get("timeout", 30.0)
        try:
            proc = subprocess.run(cmd, cwd=str(root), text=True, capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return build_response(
                action, query_meta, [], Stats(),
                warnings=[f"搜索在 {timeout} 秒后超时"],
                ok=False,
                error_code="SEARCH_TIMEOUT",
                error_message=f"搜索在 {timeout} 秒后超时",
                error_retryable=True,
            )

        if proc.returncode not in (0, 1):
            return build_response(
                action, query_meta, [], Stats(),
                warnings=[proc.stderr.strip()[:500]] if proc.stderr.strip() else [],
                ok=False,
                error_code="RG_FAILED",
                error_message="ripgrep 执行失败",
                error_retryable=True,
            )

        contexts: Dict[Tuple[str, int], List[str]] = defaultdict(list)
        for line in proc.stdout.splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            typ = event.get("type")
            data = event.get("data", {})
            if typ == "context":
                path_text = data.get("path", {}).get("text", "")
                line_no = data.get("line_number")
                text = data.get("lines", {}).get("text", "").rstrip("\r\n")
                if path_text and line_no:
                    rp = rel_path(Path(path_text), root)
                    contexts[(rp, line_no)].append(text[:DEFAULT_MAX_CONTEXT_CHARS])
                continue
            if typ != "match":
                continue
            raw_matches += 1
            path_text = data.get("path", {}).get("text", "")
            if not path_text:
                continue
            rp = rel_path(Path(path_text), root)
            reason = classify_filter(rp, agent_patterns, include_generated)
            if reason:
                filter_counts[reason] += 1
                continue
            line_no = int(data.get("line_number") or 1)
            submatches = data.get("submatches") or []
            col = 1
            if submatches:
                col = int(submatches[0].get("start", 0)) + 1
            text = data.get("lines", {}).get("text", "").rstrip("\r\n")
            key = (rp, line_no)

            result = {
                "kind": "match",
                "file": rp,
                "line": line_no,
                "column": col,
                "coordinate_system": COORD,
                "score": score_path(rp, query_text, params.get("context_file")),
                "source": "rg",
                "symbol": infer_symbol(text),
                "snippet": text[:DEFAULT_MAX_CONTEXT_CHARS],
                "context": [],
                "match_text": text,
            }

            results_by_key[key] = result

        context_file = params.get("context_file")
        for key, result in results_by_key.items():
            rp, line_no = key
            if include_content:
                result["context"] = []
            else:
                nearby = []
                c_before = before if before > 0 else ctx
                c_after = after if after > 0 else ctx
                for n in range(line_no - c_before, line_no + c_after + 1):
                    if n == line_no:
                        nearby.append(result["snippet"])
                    else:
                        nearby.extend(contexts.get((rp, n), []))
                result["context"] = nearby[: max(1, c_before + c_after + 1)]

            # Heuristic for python classes container if action is find-symbol
            if action == "find-symbol" and rp.endswith(".py"):
                for ctx_line in result["context"]:
                    m = re.match(r"^class\s+(\w+)", ctx_line)
                    if m:
                        result["container"] = m.group(1)
                        break

        all_results = sorted(results_by_key.values(), key=lambda r: (-r["score"], r["file"], r["line"]))
        truncated = len(all_results) > max_results
        results = all_results[:max_results]

        content_truncated_count = 0
        for r in results:
            text = r.get("match_text", "")
            if include_content:
                is_truncated = attach_content_fields(r, text, "line", max_content_chars)
                if is_truncated:
                    content_truncated_count += 1

        if action == "find-symbol" and not results:
            match_mode = params.get("match", "exact")
            warnings.append(f"find-symbol 在 --match {match_mode} 模式下未找到结果；尝试 --match prefix 或 --match contains 进行模糊匹配")
        if truncated:
            warnings.append(f"结果已在 {max_results} 条条目处截断；请缩小查询或路径范围。")
        if filter_counts:
            warnings.append("已过滤的噪声路径：" + ", ".join(f"{k}={v}" for k, v in sorted(filter_counts.items())))
        if include_content:
            warnings.append("--include-content on rg-backed search/find-symbol only returns matched lines; use search --mode ast for full node bodies.")
        if content_truncated_count > 0:
            warnings.append(f"{content_truncated_count} 个结果的内容被 --max-content-chars={max_content_chars} 截断。")

        stats = Stats(
            total_raw=raw_matches,
            returned=len(results),
            filtered=sum(filter_counts.values()),
            truncated=truncated,
            content_truncated_count=content_truncated_count,
            filter_reasons=dict(sorted(filter_counts.items())),
            pushdown_excludes=len(pushed_globs),
        )

        return build_response(action, query_meta, results, stats, warnings=warnings)

    def _execute_count_only(
        self, rg: str, query_text: str, mode: str, search_path: Path, root: Path,
        params: Dict[str, Any], agent_patterns: List[str], pushed_globs: List[str],
        filter_counts: Counter, query_meta: Dict[str, Any], action: str, max_results: int,
    ) -> EngineResponse:
        """Count-only mode: use `rg --count` for efficient per-file match counts."""
        from codenav.parsers import symbol_declaration_regex

        include_generated = params.get("include_generated", False)

        cmd = [rg, "--count", "--line-number"]

        for glob in pushed_globs:
            cmd += ["--glob", glob]
        glob_arg = params.get("glob")
        if glob_arg:
            for g in glob_arg:
                cmd += ["--glob", g]
        include_arg = params.get("include")
        if include_arg:
            for g in include_arg:
                cmd += ["--glob", g]
        exclude_arg = params.get("exclude")
        if exclude_arg:
            for g in exclude_arg:
                cmd += ["--glob", f"!{g}"]

        search_query = query_text
        if mode == "literal":
            cmd.append("--fixed-strings")
        elif mode == "symbol":
            lang = params.get("lang")
            kind = params.get("kind")
            match_mode = params.get("match", "exact")
            search_query = symbol_declaration_regex(query_text, lang=lang, kind=kind, match_mode=match_mode)
            query_meta["pattern"] = search_query
        elif mode == "regex":
            normalized = re.sub(r"\\\|", "|", query_text)
            if normalized != query_text:
                query_meta["normalized_from"] = query_text
                search_query = normalized
                query_meta["pattern"] = normalized

        cmd += [search_query, str(search_path)]

        timeout = params.get("timeout", 30.0)
        try:
            proc = subprocess.run(cmd, cwd=str(root), text=True, capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return build_response(
                action, query_meta, [], Stats(),
                warnings=[f"搜索在 {timeout} 秒后超时"],
                ok=False, error_code="SEARCH_TIMEOUT",
                error_message=f"搜索在 {timeout} 秒后超时", error_retryable=True,
            )

        if proc.returncode not in (0, 1):
            return build_response(
                action, query_meta, [], Stats(),
                warnings=[proc.stderr.strip()[:500]] if proc.stderr.strip() else [],
                ok=False, error_code="RG_FAILED", error_message="ripgrep 执行失败", error_retryable=True,
            )

        raw_matches = 0
        file_counts: List[Tuple[str, int]] = []
        for line in proc.stdout.splitlines():
            # rg --count output format: "path:count" (or "path:line:count" with --line-number)
            parts = line.rsplit(":", 1)
            if len(parts) < 2:
                continue
            try:
                count = int(parts[-1])
            except ValueError:
                continue
            path_text = parts[0]
            # Handle "path:line:count" format when --line-number is present
            if ":" in path_text and mode != "literal":
                # Could be "path:line:count", strip the line number
                sub_parts = path_text.rsplit(":", 1)
                if sub_parts[-1].isdigit():
                    path_text = sub_parts[0]
            rp = rel_path(Path(path_text), root)
            reason = classify_filter(rp, agent_patterns, include_generated)
            if reason:
                filter_counts[reason] += count
                continue
            raw_matches += count
            file_counts.append((rp, count))

        file_counts.sort(key=lambda x: -x[1])
        truncated = len(file_counts) > max_results
        top = file_counts[:max_results]

        results = [
            {"kind": "file_count", "file": f, "count": c, "source": "rg"}
            for f, c in top
        ]

        warnings: List[str] = []
        if truncated:
            warnings.append(f"结果已在 {max_results} 个文件处截断；请缩小查询或路径范围。")
        if filter_counts:
            warnings.append("已过滤的噪声路径：" + ", ".join(f"{k}={v}" for k, v in sorted(filter_counts.items())))

        stats = Stats(
            total_raw=raw_matches,
            returned=len(results),
            filtered=sum(filter_counts.values()),
            truncated=truncated,
            filter_reasons=dict(sorted(filter_counts.items())),
            pushdown_excludes=len(pushed_globs),
        )

        return build_response(action, query_meta, results, stats, warnings=warnings)


def run_rg(args: argparse.Namespace) -> int:
    """Backward-compatible wrapper: builds Query, runs RipgrepSearchEngine, prints output."""
    if args.mode == "ast":
        from codenav.engines.astgrep import run_ast_grep
        return run_ast_grep(args)

    query = Query.from_args(args, getattr(args, "action", "search"))
    engine = RipgrepSearchEngine()
    response = engine.execute(query)
    return print_output(response, args, 0 if response.ok else 2)


def find_symbol(args: argparse.Namespace) -> int:
    """Backward-compatible wrapper for find-symbol command."""
    args.query = args.name
    args.mode = "symbol"
    args.lang = None
    args.preset = None
    args.context_file = None
    args.action = "find-symbol"
    return run_rg(args)
