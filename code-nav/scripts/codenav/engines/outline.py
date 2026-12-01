import argparse
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from codenav.constants import AST_OUTLINE_RULES, COORD
from codenav.core.models import EngineResponse, Query, Stats
from codenav.engines.astgrep import ast_grep_scan_inline
from codenav.engines.base import OutlineEngine, build_response
from codenav.filters import classify_filter
from codenav.parsers import detect_lang_from_file, go_decl_kind, go_group_name, infer_symbol, one_based_end_line_from_ast, one_based_pos
from codenav.core.output import print_output
from codenav.core.pathutils import rel_path


def outline_with_ast_grep(file_path: Path, root: Path, rp: str, agent_patterns: Iterable[str],
                          timeout: float, lang: str, apply_filters: bool = False) -> Tuple[Optional[List[Dict[str, Any]]], List[str], Optional[Dict[str, Any]]]:
    rules_yaml = AST_OUTLINE_RULES.get(lang)
    if not rules_yaml:
        return None, [f"No AST outline rules for language: {lang}"], None

    # Explicit-path reads bypass filters, so generated globs must not be pushed down
    # (e.g. kitex_gen/ files would otherwise be excluded from the ast-grep scan).
    raw, warnings, error = ast_grep_scan_inline(
        rules_yaml, lang, file_path, root, timeout, [], include_generated=True,
    )
    if error:
        return None, warnings, error

    matches = sorted(raw or [], key=lambda x: x.get("range", {}).get("byteOffset", {}).get("start", 0))

    def build_node(item):
        text = (item.get("text") or item.get("lines") or "").strip()
        line, col = one_based_pos(item)
        end_line = one_based_end_line_from_ast(item)
        ast_kind = item.get("kind") or item.get("nodeKind") or ""

        symbol = infer_symbol(text)
        if lang == "go":
            symbol_kind = go_decl_kind(text, ast_kind)
            if symbol_kind.endswith("_group"):
                symbol = go_group_name(symbol_kind)
        else:
            symbol_kind = "symbol"
            if text.startswith("async def "):
                symbol_kind = "async_function"
            elif text.startswith("func ") or text.startswith("def ") or text.startswith("function "):
                symbol_kind = "function"
            elif text.startswith("class "):
                symbol_kind = "class"
            elif text.startswith("type ") or text.startswith("interface "):
                symbol_kind = "type"
            elif text.startswith("const "):
                symbol_kind = "const"
            elif text.startswith("var ") or text.startswith("let "):
                symbol_kind = "var"
            elif ast_kind == "decorated_definition" or text.startswith("@"):
                symbol_kind = "decorator"

        if not symbol:
            symbol = "<anonymous>"

        return {
            "kind": "symbol",
            "file": rp,
            "name": symbol,
            "symbol_kind": symbol_kind,
            "line": line,
            "column": col,
            "end_line": end_line,
            "coordinate_system": COORD,
            "children": [],
            "_byte_start": item.get("range", {}).get("byteOffset", {}).get("start", 0),
            "_byte_end": item.get("range", {}).get("byteOffset", {}).get("end", 0),
            "_ast_kind": ast_kind,
            "source": "ast-grep"
        }

    nodes = []
    for item in matches:
        if not isinstance(item, dict):
            continue
        item_rp = rel_path(Path(item.get("file", "")), root) if item.get("file") else rp
        if apply_filters and classify_filter(item_rp, agent_patterns):
            continue
        nodes.append(build_node(item))

    root_nodes = []
    stack = []
    for node in nodes:
        while stack and stack[-1]["_byte_end"] <= node["_byte_start"]:
            stack.pop()

        if stack:
            # Avoid duplicate wrapping if parent and child have same name and line
            parent = stack[-1]
            if parent["name"] == node["name"] and parent["line"] == node["line"]:
                # skip adding duplicate nested spec
                continue
            if parent.get("symbol_kind") == "var_group" and node.get("symbol_kind") == "const":
                node["symbol_kind"] = "var"

            # Refine Python nested structures
            if lang == "python":
                if parent.get("symbol_kind") == "class" and node.get("symbol_kind") in ("function", "async_function"):
                    node["symbol_kind"] = "method"
                elif parent.get("symbol_kind") in ("function", "async_function", "method", "nested_function") and node.get("symbol_kind") in ("function", "async_function"):
                    node["symbol_kind"] = "nested_function"

            parent["children"].append(node)
        else:
            root_nodes.append(node)

        stack.append(node)

    def clean(n_list):
        for n in n_list:
            n.pop("_byte_start", None)
            n.pop("_byte_end", None)
            n.pop("_ast_kind", None)
            clean(n.get("children", []))

    clean(root_nodes)
    return root_nodes, warnings, None


class FileOutlineEngine(OutlineEngine):
    """Outline engine that extracts file structure via ast-grep or regex fallback."""

    def execute(self, query: Query) -> EngineResponse:
        f = query.path
        root = query.root
        params = query.params
        rp = rel_path(f, root)

        # Determine path resolution
        input_file = params.get("file") or params.get("input_file") or str(f)
        path_resolution = query.path_resolution or "cwd-relative"

        lang = params.get("lang") or detect_lang_from_file(f)
        regex_fallback = params.get("regex_fallback", False)
        timeout = params.get("timeout", 30.0)

        query_meta: Dict[str, Any] = {
            "cwd": str(Path.cwd()),
            "root": str(root),
            "input_file": input_file,
            "resolved_file": str(f),
            "file": rp,
            "path_resolution": path_resolution,
            "lang": lang,
            "no_snippet": params.get("no_snippet", False),
        }

        warnings: List[str] = []

        # Try to read the file
        try:
            lines = f.read_text(errors="replace").splitlines()
        except OSError as e:
            return build_response(
                query.action, query_meta, [], Stats(),
                warnings=[str(e)], ok=False,
                error_code="FILE_READ_FAILED", error_message=str(e),
            )

        # AST-based outline (default for supported languages)
        if lang in AST_OUTLINE_RULES and not regex_fallback:
            ast_results, ast_warnings, ast_error = outline_with_ast_grep(
                f, root, rp, [], timeout, lang, apply_filters=False,
            )
            warnings.extend(ast_warnings)
            if ast_error:
                if ast_error.get("code") == "AST_GREP_NOT_FOUND":
                    ast_error["message"] = (
                        "Install ast-grep to enable parser-backed outline. "
                        "Run code-nav doctor for install hints."
                    )
                extra_warn = (
                    f"{lang} 大纲需要 ast-grep 以保证基于解析器的可靠性；"
                    "仅在可以接受降级结果时传递 --regex-fallback。"
                    "运行 code-nav doctor 获取安装提示。"
                )
                return build_response(
                    query.action, {**query_meta, "engine": "ast-grep"},
                    [], Stats(),
                    warnings=warnings + [extra_warn],
                    ok=False,
                    error_code=ast_error.get("code", "AST_GREP_FAILED"),
                    error_message=ast_error.get("message", "ast-grep failed"),
                    error_retryable=True,
                )
            stats = Stats(
                total_raw=len(ast_results or []),
                returned=len(ast_results or []),
            )
            return build_response(
                query.action, {**query_meta, "engine": "ast-grep"},
                ast_results or [], stats, warnings=warnings,
            )

        # Regex fallback
        regexes: List[Tuple[str, str]] = []
        if lang == "go":
            warnings.append(
                "Go 大纲正在使用正则回退；建议使用基于解析器的 ast-grep 大纲。"
                "运行 code-nav doctor 获取安装提示。"
            )
            regexes = [
                ("function", r"^func\s+(?:\([^)]*\)\s*)?(\w+)\s*\("),
                ("type", r"^type\s+(\w+)\s+"),
                ("const", r"^const\s+(\w+)"),
                ("var", r"^var\s+(\w+)"),
            ]
        elif lang == "python":
            regexes = [
                ("class", r"^class\s+(\w+)"),
                ("function", r"^def\s+(\w+)\s*\("),
                ("async_function", r"^async\s+def\s+(\w+)\s*\("),
            ]
        elif lang in {"javascript", "typescript"}:
            regexes = [
                ("class", r"^(?:export\s+)?class\s+(\w+)"),
                ("function", r"^(?:export\s+)?(?:async\s+)?function\s+(\w+)\s*\("),
                ("function", r"^(?:export\s+)?(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?\(?[^=]*=>"),
                ("interface", r"^(?:export\s+)?interface\s+(\w+)"),
            ]
        else:
            regexes = [("symbol", r"^\s*(?:class|def|func|function|interface|type)\s+(\w+)")]
            warnings.append(
                f"扩展名为 {f.suffix.lower() or '<none>'} 的大纲使用通用模式；"
                "请传递 --lang 以获得更好的符号类型"
            )

        results: List[Dict[str, Any]] = []
        for idx, raw in enumerate(lines, start=1):
            stripped = raw.strip()
            if not stripped or stripped.startswith(("//", "#")):
                continue
            for kind, pat in regexes:
                m = re.search(pat, stripped)
                if m:
                    col = raw.find(m.group(1)) + 1
                    results.append({
                        "kind": "symbol",
                        "file": rp,
                        "name": m.group(1),
                        "symbol_kind": kind,
                        "line": idx,
                        "column": max(col, 1),
                        "end_line": None,
                        "coordinate_system": COORD,
                        "children": [],
                    })
                    break

        # Fill end_line for regex fallback
        for i, r in enumerate(results):
            if i + 1 < len(results):
                r["end_line"] = results[i + 1]["line"] - 1
            else:
                r["end_line"] = len(lines)

        stats = Stats(total_raw=len(results), returned=len(results))
        return build_response(
            query.action, {**query_meta, "engine": "regex"},
            results, stats, warnings=warnings,
        )


def outline_file(args: argparse.Namespace) -> int:
    """Backward-compatible wrapper: builds Query, runs FileOutlineEngine, prints output."""
    query = Query.from_args(args, "outline-file")
    engine = FileOutlineEngine()
    response = engine.execute(query)
    return print_output(response, args, 0 if response.ok else 2)
