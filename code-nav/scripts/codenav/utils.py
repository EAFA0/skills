"""Backward-compatible utils — delegates to codenav.core modules."""

from typing import Any, Dict, List, Optional

# Re-export from core for backward compatibility
from codenav.core.pathutils import rel_path, repo_root, resolve_path  # noqa: F401
from codenav.core.models import EngineResponse, Stats  # noqa: F401
from codenav.core.output import attach_content_fields, print_output  # noqa: F401


def envelope(action: str, query: Dict[str, Any], results: List[Dict[str, Any]],
             stats: Optional[Dict[str, Any]] = None,
             warnings: Optional[List[str]] = None, ok: bool = True,
             error: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Legacy envelope builder — returns a plain dict for backward compatibility."""
    base_stats = {"total_raw": 0, "returned": len(results), "filtered": 0,
                  "truncated": False, "content_truncated_count": 0}
    if stats:
        base_stats.update(stats)
    out = {"ok": ok, "action": action, "query": query, "results": results,
           "stats": base_stats, "warnings": warnings or []}
    if error:
        out["error"] = error
    return out


def print_json(data: Dict[str, Any], exit_code: int = 0) -> int:
    """Legacy JSON printer — delegates to core.output."""
    import json
    print(json.dumps(data, ensure_ascii=False, indent=2))
    return exit_code
