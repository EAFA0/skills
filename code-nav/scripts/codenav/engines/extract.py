from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from codenav.engines.outline import outline_with_ast_grep
from codenav.core.output import attach_content_fields

TYPE_LIKE_SYMBOL_KINDS = {
    "class",
    "interface",
    "struct",
    "type",
    "type_alias",
    "type_group",
}

def is_type_like_symbol(symbol: Dict[str, Any]) -> bool:
    return symbol.get("symbol_kind") in TYPE_LIKE_SYMBOL_KINDS

def find_smallest_enclosing(nodes: List[Dict[str, Any]], line: int) -> Optional[Dict[str, Any]]:
    best = None
    for node in nodes:
        start = node.get("line")
        end = node.get("end_line")
        if not start or not end:
            continue
        if start <= line <= end:
            child = find_smallest_enclosing(node.get("children", []), line)
            candidate = child or node
            if best is None or (candidate["end_line"] - candidate["line"]) < (best["end_line"] - best["line"]):
                best = candidate
    return best

def extract_node_content(file: Path, start_line: int, end_line: int) -> Optional[str]:
    try:
        lines = file.read_text(errors="replace").splitlines()
        if 1 <= start_line <= len(lines) and start_line <= end_line <= len(lines):
            return "\n".join(lines[start_line - 1 : end_line])
    except OSError:
        pass
    return None

def extract_fallback_content(file: Path, start_line: int, max_lines: int = 15) -> Optional[str]:
    try:
        lines = file.read_text(errors="replace").splitlines()
        if not (1 <= start_line <= len(lines)):
            return None

        end_line = min(start_line + max_lines - 1, len(lines))
        text_lines = lines[start_line - 1 : end_line]

        brace_count = 0
        found_brace = False
        actual_end_idx = len(text_lines)

        for i, line_text in enumerate(text_lines):
            for char in line_text:
                if char == '{':
                    brace_count += 1
                    found_brace = True
                elif char == '}':
                    brace_count -= 1

            if found_brace and brace_count == 0:
                actual_end_idx = i + 1
                break

            # If we haven't found an opening brace in the first 3 lines,
            # assume it's a simple declaration (like a field or var) without braces.
            if not found_brace and i >= 2:
                break

        # If no brace found, return at most 5 lines for simple definitions
        if not found_brace:
            actual_end_idx = min(5, len(text_lines))

        return "\n".join(text_lines[:actual_end_idx])
    except OSError:
        pass
    return None

def enrich_locations_with_content(
    results: List[Dict[str, Any]],
    root: Path,
    *,
    include_content: bool,
    auto_type_like: bool,
    max_content_chars: int,
    timeout: float,
) -> Tuple[List[Dict[str, Any]], List[str], Dict[str, int]]:
    warnings: List[str] = []
    stats_diff = {
        "content_truncated_count": 0,
        "content_attached_count": 0,
        "content_unavailable_count": 0,
    }

    # Group results by file to avoid parsing the same file multiple times
    file_to_results: Dict[str, List[Dict[str, Any]]] = {}
    for r in results:
        file_to_results.setdefault(r["file"], []).append(r)

    for rp, file_results in file_to_results.items():
        file_path = root / rp
        if not file_path.exists() or not file_path.is_file():
            continue

        outline_nodes = []
        try:
            # Determine lang from file suffix if possible
            from codenav.parsers import detect_lang_from_file
            lang = detect_lang_from_file(file_path)
            if not lang:
                lang = "go" if file_path.suffix == ".go" else ("python" if file_path.suffix == ".py" else "")

            # Use outline_with_ast_grep. We pass apply_filters=False to ensure it parses.
            # We don't need regex fallback since we need reliable end_line for extraction.
            outline_res, _, _ = outline_with_ast_grep(file_path, root, rp, [], timeout, lang, apply_filters=False)
            outline_nodes = outline_res or []
        except Exception:
            pass

        for res in file_results:
            line = res.get("line")
            if not line:
                continue

            enclosing_node = find_smallest_enclosing(outline_nodes, line)
            if not enclosing_node:
                if include_content or auto_type_like:
                    content = extract_fallback_content(file_path, line)
                    if content is not None:
                        res["context"] = []
                        attach_content_fields(res, content, "fallback", max_content_chars)
                        stats_diff["content_attached_count"] += 1
                        if res.get("content_truncated"):
                            stats_diff["content_truncated_count"] += 1
                    else:
                        warnings.append(f"content unavailable for {rp}:{line}: no enclosing AST node with end_line")
                        stats_diff["content_unavailable_count"] += 1
                continue

            should_attach = False
            if include_content:
                should_attach = True
            elif auto_type_like and is_type_like_symbol(enclosing_node):
                should_attach = True

            if should_attach:
                content = extract_node_content(file_path, enclosing_node["line"], enclosing_node["end_line"])
                if content is not None:
                    # Clear context to avoid duplication
                    res["context"] = []
                    attach_content_fields(res, content, "ast-node", max_content_chars)
                    stats_diff["content_attached_count"] += 1
                    if res.get("content_truncated"):
                        stats_diff["content_truncated_count"] += 1
                else:
                    warnings.append(f"content unavailable for {rp}:{line}: failed to read source lines")
                    stats_diff["content_unavailable_count"] += 1

    return results, warnings, stats_diff
