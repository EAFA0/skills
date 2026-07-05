"""LSP routing — resolve file paths to registered LSP daemons.

Determines which gopls daemon (if any) should handle a navigation request
based on file path, cwd, and optional explicit --root.
"""

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from codenav.lsp.registry import find_all_matching_roots, longest_prefix_match


@dataclass
class RoutingResult:
    """Result of resolving a file to an LSP daemon."""
    resolved_file: Path
    root: Path
    entry: Optional[Dict[str, Any]] = None
    path_resolution: str = ""  # "explicit-root" | "registry-absolute" | "registry-cwd-relative" | "none"
    candidates: List[Dict[str, Any]] = field(default_factory=list)
    ambiguous: bool = False


def route_navigation(
    file_path: str,
    cwd: Optional[Path] = None,
    explicit_root: Optional[str] = None,
) -> RoutingResult:
    """Resolve a file path to a registered LSP daemon.

    Priority:
    1. explicit --root
    2. absolute path → longest-prefix match in registry
    3. cwd-relative → resolve to absolute → longest-prefix match
    4. not found → return empty result
    """
    if cwd is None:
        cwd = Path.cwd()

    p = Path(file_path)

    # Priority 1: explicit --root
    if explicit_root:
        root_path = Path(explicit_root).resolve()
        if p.is_absolute():
            resolved = p
        else:
            resolved = (root_path / p).resolve()
        entry = longest_prefix_match(str(resolved))
        return RoutingResult(
            resolved_file=resolved,
            root=root_path,
            entry=entry,
            path_resolution="explicit-root",
        )

    # Priority 2: absolute path
    if p.is_absolute():
        resolved = p.resolve()
        entry = longest_prefix_match(str(resolved))
        if entry:
            return RoutingResult(
                resolved_file=resolved,
                root=Path(entry["root"]),
                entry=entry,
                path_resolution="registry-absolute",
            )
        return RoutingResult(
            resolved_file=resolved,
            root=Path(os.path.commonpath([str(resolved), str(resolved.parent)])),
            path_resolution="none",
        )

    # Priority 3: cwd-relative
    resolved = (cwd / p).resolve()
    entry = longest_prefix_match(str(resolved))
    if entry:
        return RoutingResult(
            resolved_file=resolved,
            root=Path(entry["root"]),
            entry=entry,
            path_resolution="registry-cwd-relative",
        )

    # Priority 4: check for ambiguous
    candidates = find_all_matching_roots(str(resolved))
    if len(candidates) > 1:
        return RoutingResult(
            resolved_file=resolved,
            root=Path(os.path.commonpath([str(resolved), str(resolved.parent)])),
            candidates=candidates,
            ambiguous=True,
            path_resolution="none",
        )

    return RoutingResult(
        resolved_file=resolved,
        root=Path(os.path.commonpath([str(resolved), str(resolved.parent)])),
        path_resolution="none",
    )


def go_root_detect(path: Path) -> Optional[Path]:
    """Detect Go module root from a file or directory path.

    Returns the directory containing go.mod, or None.
    """
    cur = path.resolve()
    if cur.is_file():
        cur = cur.parent

    # Check current directory first
    if (cur / "go.mod").exists():
        return cur

    # Walk up
    for parent in cur.parents:
        if (parent / "go.mod").exists():
            return parent

    return None
