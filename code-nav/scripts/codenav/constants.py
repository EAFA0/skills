from typing import Set

COORD = "1-based-line-column"
DEFAULT_MAX_RESULTS = 20
DEFAULT_MAX_CONTEXT_CHARS = 500
DEFAULT_MAX_CONTENT_CHARS = 8000

BUILTIN_EXCLUDES = [
    ".git/",
    "vendor/",
    "node_modules/",
    "site-packages/",
    "dist/",
    "build/",
    "coverage/",
    ".next/",
    ".turbo/",
    ".venv/",
    "venv/",
    "__pycache__/",
]

GENERATED_PATTERNS = [
    "*.pb.go",
    "*_gen.go",
    "*.generated.*",
    "*_pb2.py",
    "*.min.js",
    "*.min.css",
    "*.snap",
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "poetry.lock",
]

GENERATED_DIRS = [
    "kitex_gen/",
]

SOURCE_EXTS: Set[str] = {
    ".go", ".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".kt", ".rs",
    ".c", ".cc", ".cpp", ".h", ".hpp", ".cs", ".rb", ".php", ".swift",
}

AST_OUTLINE_RULES = {
    "go": """id: outline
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
""",
    "python": """id: outline
language: python
rule:
  any:
    - kind: function_definition
    - kind: class_definition
""",
    "javascript": """id: outline
language: javascript
rule:
  any:
    - kind: function_declaration
    - kind: class_declaration
    - kind: lexical_declaration
    - kind: variable_declaration
    - kind: method_definition
""",
    "typescript": """id: outline
language: typescript
rule:
  any:
    - kind: function_declaration
    - kind: class_declaration
    - kind: interface_declaration
    - kind: type_alias_declaration
    - kind: lexical_declaration
    - kind: variable_declaration
    - kind: method_definition
"""
}

EXT_TO_AST_LANG = {
    ".go": "go",
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".java": "java",
    ".rs": "rust",
    ".c": "c",
    ".cc": "cpp",
    ".cpp": "cpp",
    ".h": "c",
    ".hpp": "cpp",
}

AST_PRESETS = {
    "python": {
        "functions": "def $$$",
        "classes": "class $$$",
        "async-functions": "async def $$$",
        "imports": ["import $$$", "from $$$ import $$$"],
        "calls": "$_($$$)",
    },
    "go": {
        "functions": "func $$$",
        "types": "type $NAME $$$",
        "interfaces": "type $NAME interface { $$$ }",
    },
    "javascript": {
        "functions": "function $$$",
        "classes": "class $$$",
    },
    "typescript": {
        "functions": "function $$$",
        "classes": "class $$$",
        "interfaces": "interface $NAME { $$$ }",
    },
}

GO_GROUP_DECL_KINDS = {"const_declaration", "var_declaration", "type_declaration"}
GO_SPEC_KINDS = {"const_spec", "var_spec", "type_spec"}
