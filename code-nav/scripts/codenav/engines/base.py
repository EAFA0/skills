"""Abstract engine interfaces for code-nav.

All engines return EngineResponse; CLI layer is responsible for output formatting.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from codenav.core.models import EngineResponse, Query, Stats


class BaseEngine(ABC):
    """Minimal engine contract."""

    @abstractmethod
    def execute(self, query: Query) -> EngineResponse:
        ...


class SearchEngine(BaseEngine, ABC):
    """Engine for text/AST search queries."""

    @abstractmethod
    def execute(self, query: Query) -> EngineResponse:
        ...


class NavigationEngine(BaseEngine, ABC):
    """Engine for semantic navigation (definition, implementation, references)."""

    @abstractmethod
    def execute(self, query: Query) -> EngineResponse:
        ...


class OutlineEngine(BaseEngine, ABC):
    """Engine for file structure outline."""

    @abstractmethod
    def execute(self, query: Query) -> EngineResponse:
        ...


def build_response(
    action: str,
    query: Dict[str, Any],
    results: List[Dict[str, Any]],
    stats: Stats,
    warnings: Optional[List[str]] = None,
    ok: bool = True,
    error_code: Optional[str] = None,
    error_message: Optional[str] = None,
    error_retryable: bool = False,
) -> EngineResponse:
    """Factory for EngineResponse with optional error."""
    from codenav.core.models import ErrorInfo

    error = None
    if error_code:
        error = ErrorInfo(code=error_code, message=error_message or error_code, retryable=error_retryable)

    return EngineResponse(
        ok=ok,
        action=action,
        query=query,
        results=results,
        stats=stats,
        warnings=warnings or [],
        error=error,
    )
