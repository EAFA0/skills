"""Unified data models for all engines and CLI layers."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class Query:
    """Engine-agnostic query descriptor."""
    action: str
    path: Path
    root: Path
    raw_input: str = ""  # original user-provided path (before resolution)
    path_resolution: str = ""  # "absolute" | "root-relative" | "cwd-relative"
    params: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_args(cls, args: Any, action: str) -> "Query":
        """Build a Query from an argparse.Namespace.

        Prefers 'file' attribute (for file-level commands like outline-file)
        over 'path' (for directory-search commands like search).
        """
        from codenav.core.pathutils import resolve_path
        from pathlib import Path

        # Use 'file' if present (e.g. outline-file), otherwise fall back to 'path' (e.g. search)
        input_path = getattr(args, "file", None)
        if input_path is None:
            input_path = getattr(args, "path", ".")

        explicit_root = getattr(args, "root", None)
        search_path, root = resolve_path(input_path, explicit_root)

        # Determine how the path was resolved
        if explicit_root:
            path_resolution = "root-relative"
        elif Path(input_path).is_absolute():
            path_resolution = "absolute"
        else:
            path_resolution = "cwd-relative"

        params = {k: v for k, v in vars(args).items()
                  if k not in ("func", "root", "path", "file", "command", "format", "no_snippet", "lsp_command")}
        return cls(
            action=action,
            path=search_path,
            root=root,
            raw_input=str(input_path),
            path_resolution=path_resolution,
            params=params,
        )


@dataclass
class Location:
    """A single code location result."""
    kind: str  # "match" | "location" | "symbol"
    file: str
    line: int
    column: int
    coordinate_system: str = "1-based-line-column"
    end_line: Optional[int] = None
    symbol: Optional[str] = None
    snippet: str = ""
    context: List[str] = field(default_factory=list)
    score: float = 0.5
    source: str = ""
    language: Optional[str] = None
    relation: Optional[str] = None
    confidence: Optional[str] = None
    extra: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Stats:
    total_raw: int = 0
    returned: int = 0
    filtered: int = 0
    truncated: bool = False
    content_truncated_count: int = 0
    content_unavailable_count: int = 0
    filter_reasons: Dict[str, int] = field(default_factory=dict)
    pushdown_excludes: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_raw": self.total_raw,
            "returned": self.returned,
            "filtered": self.filtered,
            "truncated": self.truncated,
            "content_truncated_count": self.content_truncated_count,
            "content_unavailable_count": self.content_unavailable_count,
            "filter_reasons": self.filter_reasons,
            "pushdown_excludes": self.pushdown_excludes,
        }


@dataclass
class ErrorInfo:
    code: str
    message: str
    retryable: bool = False


@dataclass
class EngineResponse:
    """Unified response from any engine."""
    ok: bool
    action: str
    query: Dict[str, Any]
    results: List[Dict[str, Any]]
    stats: Stats
    warnings: List[str] = field(default_factory=list)
    error: Optional[ErrorInfo] = None

    def to_envelope(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "ok": self.ok,
            "action": self.action,
            "query": self.query,
            "results": self.results,
            "stats": self.stats.to_dict(),
            "warnings": self.warnings,
        }
        if self.error:
            out["error"] = {
                "code": self.error.code,
                "message": self.error.message,
                "retryable": self.error.retryable,
            }
        return out
