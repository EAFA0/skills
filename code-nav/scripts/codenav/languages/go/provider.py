"""Go language provider — symbol classification, AST rules, LSP config."""

import re
from pathlib import Path
from typing import Any, Dict, Optional

from codenav.languages.base import LanguageProvider, LspConfig

GO_OUTLINE_RULES = """id: outline
language: go
rule:
  any:
    - kind: function_declaration
    - kind: method_declaration
    - kind: type_declaration
    - kind: type_spec
    - kind: const_declaration
    - kind: const_spec
    - kind: var_declaration
    - kind: var_spec
"""

GO_AST_PRESETS = {
    "functions": "func $$$",
    "types": "type $NAME $$$",
    "interfaces": "type $NAME interface { $$$ }",
}

GO_GROUP_DECL_KINDS = {"const_declaration", "var_declaration", "type_declaration"}
GO_SPEC_KINDS = {"const_spec", "var_spec", "type_spec"}


class GoProvider(LanguageProvider):
    """Go language capabilities."""

    @property
    def language_id(self) -> str:
        return "go"

    def detect(self, path: Path) -> bool:
        if path.suffix == ".go":
            return True
        if path.is_dir():
            return False
        return False

    def get_outline_rules(self) -> Optional[str]:
        return GO_OUTLINE_RULES

    def get_ast_presets(self) -> Dict[str, Any]:
        return GO_AST_PRESETS

    def get_lsp_config(self) -> Optional[LspConfig]:
        return LspConfig(
            binary="gopls",
            listen_arg_template="-listen={addr}",
            listen_timeout_arg="-listen.timeout",
            listen_timeout_default="30m",
            remote_arg_template="-remote={addr}",
            version_args=["version"],
        )

    def classify_symbol(self, text: str, ast_kind: str = "") -> str:
        return _go_decl_kind(text, ast_kind)

    def infer_symbol_name(self, line: str) -> Optional[str]:
        return _infer_go_symbol(line)


def _go_decl_kind(text: str, ast_kind: str = "") -> str:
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
        return "type_group" if re.match(r"^type\s*\(", first) else _go_decl_kind(stripped, "type_spec")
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
        return _go_decl_kind(re.sub(r"^type\s+", "", stripped, count=1), "type_spec")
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


def _infer_go_symbol(line: str) -> Optional[str]:
    patterns = [
        r"\btype\s+(\w+)",
        r"\bfunc\s+(?:\([^)]*\)\s*)?(\w+)",
        r"\binterface\s+(\w+)",
    ]
    for pat in patterns:
        m = re.search(pat, line)
        if m:
            return m.group(1)
    return None
