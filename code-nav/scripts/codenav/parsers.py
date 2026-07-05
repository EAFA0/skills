import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from codenav.constants import AST_PRESETS, EXT_TO_AST_LANG


def parse_location(loc: str) -> Tuple[str, int, str]:
    m = re.match(r"^(.*):(\d+):([^:]+)$", loc)
    if not m:
        raise ValueError("location must be <file>:<line>:<column_or_symbol>")
    return m.group(1), int(m.group(2)), m.group(3)


def detect_lang_from_file(path: Path) -> Optional[str]:
    ext_lang = EXT_TO_AST_LANG.get(path.suffix.lower())
    if ext_lang:
        return ext_lang
    try:
        first = path.read_text(errors="replace").splitlines()[0]
    except (OSError, IndexError):
        return None
    lower = first.lower()
    if "python" in lower:
        return "python"
    if "node" in lower or "deno" in lower or "bun" in lower:
        return "javascript"
    return None


def ast_lang_for(path: Path, explicit: Optional[str]) -> Optional[str]:
    if explicit:
        return explicit
    if path.is_file():
        return detect_lang_from_file(path)
    return None


def ast_pattern_for(lang: str, query: str, preset: Optional[str]) -> Tuple[List[str], List[str]]:
    warnings: List[str] = []
    if not preset:
        return [query] if query else [], warnings
    lang_presets = AST_PRESETS.get(lang, {})
    pattern = lang_presets.get(preset)
    if not pattern:
        available = sorted(lang_presets)
        warnings.append(f"语言 {lang!r} 不支持 AST 预设 {preset!r}；可用预设：{available or 'none'}")
        return [query] if query else [], warnings

    if isinstance(pattern, str):
        return [pattern], warnings
    elif isinstance(pattern, list):
        return pattern, warnings
    return [query] if query else [], warnings


def symbol_declaration_regex(query: str, lang: Optional[str] = None, kind: Optional[str] = None, match_mode: str = "exact") -> str:
    """
    Returns a regex pattern optimized for finding symbol declarations.
    """
    if match_mode == "exact":
        base_query = re.escape(query)
    elif match_mode == "prefix":
        base_query = re.escape(query) + r"\w*"
    elif match_mode == "contains":
        base_query = r"\w*" + re.escape(query) + r"\w*"
    elif match_mode == "regex":
        base_query = query
    else:
        base_query = re.escape(query)

    if kind == "func":
        return rf"^(?:async\s+)?def\s+{base_query}\b|^func\s+{base_query}\b"
    elif kind == "method":
        return rf"^(?:async\s+)?def\s+{base_query}\b|^func\s+\([^)]+\)\s+{base_query}\b"
    elif kind == "type":
        return rf"^type\s+{base_query}\b"
    elif kind == "interface":
        return rf"^type\s+{base_query}\s+interface\b|^interface\s+{base_query}\b"
    elif kind == "class":
        return rf"^class\s+{base_query}\b"
    elif kind == "const":
        return rf"^const\s+{base_query}\b"
    elif kind == "var":
        return rf"^var\s+{base_query}\b|let\s+{base_query}\b"

    # Default logic
    return rf"(?:class|interface|type|(?:async\s+)?def|func|var|let|const)\s+(?:\([^)]+\)\s+)?{base_query}\b"


def one_based_pos(obj: Dict[str, Any]) -> Tuple[int, int]:
    start = (obj.get("range") or {}).get("start") or {}
    return int(start.get("line", 0)) + 1, int(start.get("column", 0)) + 1


def one_based_end_line_from_ast(obj: Dict[str, Any]) -> Optional[int]:
    end = (obj.get("range") or {}).get("end") or {}
    if "line" not in end:
        return None
    return int(end.get("line", 0)) + 1


def go_decl_kind(text: str, ast_kind: str = "") -> str:
    stripped = text.strip()
    first = stripped.splitlines()[0].strip() if stripped else ""
    if ast_kind == "function_declaration":
        return "function"
    if ast_kind == "method_declaration":
        return "method"
    if ast_kind == "const_declaration":
        return "const_group" if re.match(r"^const\s*\(", first) else "const"
    if ast_kind == "var_declaration":
        return "var_group" if re.match(r"^var\s*\(", first) else "var"
    if ast_kind == "type_declaration":
        return "type_group" if re.match(r"^type\s*\(", first) else go_decl_kind(stripped, "type_spec")
    if ast_kind == "const_spec":
        return "const"
    if ast_kind == "var_spec":
        return "var"
    if ast_kind == "type_spec":
        if re.search(r"\binterface\s*\{", stripped):
            return "interface"
        if re.search(r"\bstruct\s*\{", stripped):
            return "struct"
        if re.match(r"^[A-Za-z_]\w*\s*=\s*", first) or re.match(r"^type\s+[A-Za-z_]\w*\s*=\s*", first):
            return "type_alias"
        return "type"
    # Fallbacks
    if re.match(r"^func\s*\(", first):
        return "method"
    if first.startswith("func "):
        return "function"
    if re.match(r"^const\s*\(", first):
        return "const_group"
    if first.startswith("const ") or re.match(r"^[A-Za-z_]\w*\s*=", first):
        return "const"
    if re.match(r"^var\s*\(", first):
        return "var_group"
    if re.match(r"^type\s*\(", first):
        return "type_group"
    if first.startswith("type "):
        return go_decl_kind(re.sub(r"^type\s+", "", stripped, count=1), "type_spec")
    if first.startswith("var ") or re.match(r"^[A-Za-z_]\w*\s+[^=]+\s*=", first):
        return "var"
    if re.search(r"\binterface\s*\{", stripped):
        return "interface"
    if re.search(r"\bstruct\s*\{", stripped):
        return "struct"
    if re.match(r"^[A-Za-z_]\w*\s*=\s*", first):
        return "type_alias"
    return "symbol"


def go_group_name(symbol_kind: str) -> str:
    return {
        "const_group": "(const group)",
        "var_group": "(var group)",
        "type_group": "(type group)",
    }.get(symbol_kind, "<group>")


def infer_symbol(line: str) -> Optional[str]:
    patterns = [
        r"\btype\s+(\w+)", r"\bfunc\s+(?:\([^)]*\)\s*)?(\w+)", r"\bclass\s+(\w+)",
        r"\bdef\s+(\w+)", r"\binterface\s+(\w+)", r"\bfunction\s+(\w+)",
        r"\b(?:const|let|var)\s+(\w+)",
        r"^(\w+)\s*\(",
        r"^(\w+)\s*(?:struct|interface|\[|=)",
        r"^(\w+)\s*(?:=|:)",
    ]
    for pat in patterns:
        m = re.search(pat, line)
        if m:
            return m.group(1)
    return None
