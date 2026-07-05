"""Go identifier column resolution — adjusts column positions to land on identifiers.

Handles the common Agent pattern of passing `file.go:line:1` where column 1
falls on a Go keyword (func, type, var, const) rather than the identifier.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional


GO_KEYWORDS = {
    "break", "default", "func", "interface", "select",
    "case", "defer", "go", "map", "struct",
    "chan", "else", "goto", "package", "switch",
    "const", "fallthrough", "if", "range", "type",
    "continue", "for", "import", "return", "var",
}


@dataclass
class ColumnResolution:
    original_column: int
    effective_column: int
    adjusted: bool = False
    reason: str = ""
    symbol: Optional[str] = None
    candidates: List[int] = field(default_factory=list)


def _find_identifiers(line: str) -> List[tuple[int, int, str]]:
    """Find all Go identifier positions in a line.

    Returns list of (start_col, end_col, identifier).
    """
    results = []
    for m in re.finditer(r'[A-Za-z_]\w*', line):
        token = m.group(0)
        if token not in GO_KEYWORDS:
            results.append((m.start() + 1, m.end() + 1, token))
    return results


def _find_declaration_name(line: str) -> Optional[tuple[int, int, str]]:
    """Find the declaration name in a Go declaration line.

    Handles:
    - func Name(        → Name
    - func (r Receiver) Method( → Method
    - type Name ...     → Name
    - var Name ...      → Name
    - const Name ...    → Name
    """
    stripped = line.strip()

    # func (receiver) Method(
    m = re.match(r'func\s+\([^)]*\)\s+(\w+)', stripped)
    if m:
        name = m.group(1)
        idx = stripped.find(name, m.start())
        return (idx + 1, idx + 1 + len(name), name)

    # func Name(
    m = re.match(r'func\s+(\w+)', stripped)
    if m:
        name = m.group(1)
        idx = stripped.find(name, m.start())
        return (idx + 1, idx + 1 + len(name), name)

    # type Name ...
    m = re.match(r'type\s+(\w+)', stripped)
    if m:
        name = m.group(1)
        idx = stripped.find(name, m.start())
        return (idx + 1, idx + 1 + len(name), name)

    # var Name ...
    m = re.match(r'var\s+(\w+)', stripped)
    if m:
        name = m.group(1)
        idx = stripped.find(name, m.start())
        return (idx + 1, idx + 1 + len(name), name)

    # const Name ...
    m = re.match(r'const\s+(\w+)', stripped)
    if m:
        name = m.group(1)
        idx = stripped.find(name, m.start())
        return (idx + 1, idx + 1 + len(name), name)

    return None


def _find_selector_identifier(line: str, requested_col: int) -> Optional[tuple[int, int, str]]:
    """Find the nearest identifier in a selector expression like foo.Bar."""
    idents = _find_identifiers(line)
    if not idents:
        return None

    best = None
    best_dist = float("inf")
    for start, end, name in idents:
        mid = (start + end) / 2
        dist = abs(mid - requested_col)
        if dist < best_dist:
            best = (start, end, name)
            best_dist = dist
    return best


def resolve_go_identifier_column(
    file_path: Path,
    line_no: int,
    requested_col: int,
) -> ColumnResolution:
    """Resolve the effective column for a Go identifier at a given position.

    Priority:
    1. Declaration name (func/type/var/const Name)
    2. Selector identifier (foo.Bar → nearest to requested_col)
    3. First non-keyword identifier on the line
    4. Keep original column if no identifier found
    """
    try:
        lines = file_path.read_text(errors="replace").splitlines()
        if line_no < 1 or line_no > len(lines):
            return ColumnResolution(
                original_column=requested_col,
                effective_column=requested_col,
                adjusted=False,
                reason="line out of range",
            )
        line = lines[line_no - 1]
    except OSError:
        return ColumnResolution(
            original_column=requested_col,
            effective_column=requested_col,
            adjusted=False,
            reason="file read error",
        )

    # Priority 1: declaration name
    decl = _find_declaration_name(line)
    if decl:
        start, end, name = decl
        return ColumnResolution(
            original_column=requested_col,
            effective_column=start,
            adjusted=True,
            reason="go-declaration-name",
            symbol=name,
            candidates=[start],
        )

    # Priority 2: selector identifier
    sel = _find_selector_identifier(line, requested_col)
    if sel and len(_find_identifiers(line)) >= 2:
        start, end, name = sel
        return ColumnResolution(
            original_column=requested_col,
            effective_column=start,
            adjusted=True,
            reason="go-selector-identifier",
            symbol=name,
            candidates=[start],
        )

    # Priority 3: first non-keyword identifier
    idents = _find_identifiers(line)
    if idents:
        start, end, name = idents[0]
        return ColumnResolution(
            original_column=requested_col,
            effective_column=start,
            adjusted=True,
            reason="go-first-identifier",
            symbol=name,
            candidates=[s for s, e, n in idents],
        )

    # Priority 4: keep original
    return ColumnResolution(
        original_column=requested_col,
        effective_column=requested_col,
        adjusted=False,
        reason="no identifier found",
    )
