import json
from typing import Any, Dict, List

from codenav.core.models import EngineResponse


def attach_content_fields(result: Dict[str, Any], text: str, scope: str, max_chars: int) -> bool:
    is_truncated = len(text) > max_chars
    result["content_scope"] = scope
    if is_truncated:
        result["content"] = text[:max_chars]
    else:
        result["content"] = text
    result["content_truncated"] = is_truncated
    result["content_chars"] = len(result["content"])
    result["content_total_chars"] = len(text)
    return is_truncated


def _print_json(data: Dict[str, Any]) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def _print_text_format(data: Dict[str, Any], fmt: str) -> None:
    if fmt == "files":
        files: List[str] = []
        for r in data.get("results", []):
            f = r.get("file")
            if f and f not in files:
                files.append(f)
        for f in files:
            print(f)

    elif fmt == "text":
        for r in data.get("results", []):
            if r.get("kind") == "file_count":
                f = r.get("file", "")
                count = r.get("count", 0)
                print(f"{count}\t{f}")
            elif r.get("kind") in ("match", "location", "symbol"):
                f = r.get("file", "")
                line = r.get("line", "")
                col = r.get("column", "")
                snippet = r.get("snippet", "") or r.get("name", "")
                print(f"{f}:{line}:{col}:{snippet}")

    elif fmt == "tree":
        def print_tree(nodes: List[Dict[str, Any]], prefix: str = ""):
            for i, node in enumerate(nodes):
                is_last = i == len(nodes) - 1
                connector = "\u2514\u2500\u2500 " if is_last else "\u251c\u2500\u2500 "
                name = node.get("name", "")
                kind = node.get("symbol_kind", "")
                line = node.get("line", "")
                end_line = node.get("end_line", "")
                range_str = f"{line}-{end_line}" if end_line else f"{line}"
                print(f"{prefix}{connector}[{kind}] {name} ({range_str})")

                children = node.get("children", [])
                if children:
                    child_prefix = prefix + ("    " if is_last else "\u2502   ")
                    print_tree(children, child_prefix)

        for r in data.get("results", []):
            if r.get("kind") == "symbol":
                print_tree([r], "")


def print_output(response: Any, args: Any, exit_code: int = 0) -> int:
    """Unified output entry point. Accepts EngineResponse or legacy dict."""
    if isinstance(response, EngineResponse):
        data = response.to_envelope()
    elif isinstance(response, dict):
        data = response
    else:
        raise TypeError(f"print_output expects EngineResponse or dict, got {type(response)}")

    no_snippet = getattr(args, "no_snippet", False)
    if no_snippet:
        for r in data.get("results", []):
            r.pop("snippet", None)
            r.pop("context", None)
        if "query" in data and isinstance(data["query"], dict):
            data["query"]["no_snippet"] = True

    fmt = getattr(args, "format", "json")
    if fmt in ("text", "files", "tree") and data.get("ok"):
        _print_text_format(data, fmt)
    else:
        _print_json(data)

    return exit_code
