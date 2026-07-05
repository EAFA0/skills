"""Language provider abstraction.

Each language registers a LanguageProvider that supplies:
- LSP configuration (server binary, startup args)
- AST outline rules (for ast-grep)
- AST presets (for search --mode ast --preset)
- Symbol classification logic
- File detection
"""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, List, Optional


class LspConfig:
    """Configuration for a language server daemon."""

    def __init__(
        self,
        binary: str,
        listen_arg_template: str = "-listen={addr}",
        listen_timeout_arg: Optional[str] = None,
        listen_timeout_default: str = "30m",
        remote_arg_template: str = "-remote={addr}",
        version_args: Optional[List[str]] = None,
    ):
        self.binary = binary
        self.listen_arg_template = listen_arg_template
        self.listen_timeout_arg = listen_timeout_arg
        self.listen_timeout_default = listen_timeout_default
        self.remote_arg_template = remote_arg_template
        self.version_args = version_args or ["version"]


class LanguageProvider(ABC):
    """Abstract base for language-specific capabilities."""

    @property
    @abstractmethod
    def language_id(self) -> str:
        ...

    @abstractmethod
    def detect(self, path: Path) -> bool:
        """Return True if this provider handles the given file/directory."""
        ...

    def get_outline_rules(self) -> Optional[str]:
        """YAML rules for ast-grep outline scan. None means not supported."""
        return None

    def get_ast_presets(self) -> Dict[str, Any]:
        """AST search presets for this language."""
        return {}

    def get_lsp_config(self) -> Optional[LspConfig]:
        """LSP daemon configuration. None means LSP not supported."""
        return None

    def classify_symbol(self, text: str, ast_kind: str = "") -> str:
        """Classify a symbol from its declaration text and AST kind."""
        return "symbol"

    def infer_symbol_name(self, line: str) -> Optional[str]:
        """Extract symbol name from a line of code."""
        return None
