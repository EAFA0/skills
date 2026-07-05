"""read-symbol engine: return the full implementation body of a named symbol.

A one-hop alternative to `outline-file` + `Read`: locate a symbol by name in a
single file and return its complete source body with truncation signals.
Reuses the ast-grep outline tree and content extraction primitives.
"""

import argparse
from pathlib import Path
from typing import Any, Dict, List, Optional

from codenav.constants import AST_OUTLINE_RULES, DEFAULT_MAX_CONTENT_CHARS
from codenav.core.models import EngineResponse, Query, Stats
from codenav.core.output import attach_content_fields, print_output
from codenav.core.pathutils import rel_path
from codenav.engines.base import OutlineEngine, build_response
from codenav.engines.extract import extract_node_content
from codenav.engines.outline import outline_with_ast_grep
from codenav.parsers import detect_lang_from_file


def _flatten(nodes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Depth-first flatten of the outline tree, preserving all nodes."""
    flat: List[Dict[str, Any]] = []
    for node in nodes:
        flat.append(node)
        children = node.get("children")
        if children:
            flat.extend(_flatten(children))
    return flat


class ReadSymbolEngine(OutlineEngine):
    """Return the full body of a symbol matched by name within a single file."""

    def execute(self, query: Query) -> EngineResponse:
        f = query.path
        root = query.root
        params = query.params
        rp = rel_path(f, root)

        name = params.get("name")
        kind = params.get("kind")
        target_line = params.get("line")
        lang = params.get("lang") or detect_lang_from_file(f)
        timeout = params.get("timeout", 30.0)
        max_content_chars = params.get("max_content_chars", DEFAULT_MAX_CONTENT_CHARS)

        query_meta: Dict[str, Any] = {
            "cwd": str(Path.cwd()),
            "root": str(root),
            "file": rp,
            "name": name,
            "lang": lang,
            "kind": kind,
            "line": target_line,
            "path_resolution": query.path_resolution or "cwd-relative",
        }

        if not f.exists() or not f.is_file():
            return build_response(
                query.action, query_meta, [], Stats(),
                warnings=[f"file not found: {rp}"], ok=False,
                error_code="FILE_READ_FAILED", error_message=f"file not found: {rp}",
            )

        if not lang or lang not in AST_OUTLINE_RULES:
            return build_response(
                query.action, {**query_meta, "engine": "ast-grep"}, [], Stats(),
                warnings=[
                    f"read-symbol 需要受支持的语言（{', '.join(sorted(AST_OUTLINE_RULES))}）；"
                    f"检测到 lang={lang or '<unknown>'}。可用 --lang 显式指定。"
                ],
                ok=False,
                error_code="UNSUPPORTED_LANGUAGE",
                error_message=f"unsupported language: {lang or '<unknown>'}",
            )

        outline_nodes, warnings, error = outline_with_ast_grep(
            f, root, rp, [], timeout, lang, apply_filters=False,
        )
        if error:
            return build_response(
                query.action, {**query_meta, "engine": "ast-grep"}, [], Stats(),
                warnings=warnings,
                ok=False,
                error_code=error.get("code", "AST_GREP_FAILED"),
                error_message=error.get("message", "ast-grep failed"),
                error_retryable=True,
            )

        candidates = [n for n in _flatten(outline_nodes or []) if n.get("name") == name]

        if kind:
            filtered = [n for n in candidates if n.get("symbol_kind") == kind]
            if filtered:
                candidates = filtered

        if target_line is not None and len(candidates) > 1:
            best = min(candidates, key=lambda n: abs((n.get("line") or 0) - target_line))
            candidates = [best]

        if not candidates:
            return build_response(
                query.action, {**query_meta, "engine": "ast-grep"}, [], Stats(),
                warnings=warnings + [
                    f"symbol '{name}' not found in {rp}; "
                    f"run 'code-nav outline-file {rp}' to list available symbols."
                ],
                ok=False,
                error_code="SYMBOL_NOT_FOUND",
                error_message=f"symbol '{name}' not found in {rp}",
            )

        results: List[Dict[str, Any]] = []
        content_truncated_count = 0
        content_unavailable_count = 0
        for node in candidates:
            start = node.get("line")
            end = node.get("end_line")
            res: Dict[str, Any] = {
                "kind": "symbol",
                "file": rp,
                "name": node.get("name"),
                "symbol_kind": node.get("symbol_kind"),
                "line": start,
                "column": node.get("column"),
                "end_line": end,
                "coordinate_system": node.get("coordinate_system"),
                "source": node.get("source", "ast-grep"),
            }
            content = extract_node_content(f, start, end) if (start and end) else None
            if content is not None:
                if attach_content_fields(res, content, "ast-node", max_content_chars):
                    content_truncated_count += 1
            else:
                content_unavailable_count += 1
                warnings.append(f"content unavailable for {rp}:{start}: failed to read source lines")
            results.append(res)

        if len(candidates) > 1:
            warnings.append(
                f"ambiguous: {len(candidates)} candidates for '{name}', "
                "pass --kind/--line to disambiguate"
            )

        stats = Stats(
            total_raw=len(candidates),
            returned=len(results),
            content_truncated_count=content_truncated_count,
            content_unavailable_count=content_unavailable_count,
        )
        return build_response(
            query.action, {**query_meta, "engine": "ast-grep"}, results, stats, warnings=warnings,
        )


def read_symbol(args: argparse.Namespace) -> int:
    """Backward-compatible wrapper: builds Query, runs ReadSymbolEngine, prints output."""
    query = Query.from_args(args, "read-symbol")
    engine = ReadSymbolEngine()
    response = engine.execute(query)
    return print_output(response, args, 0 if response.ok else 2)
