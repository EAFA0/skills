from pathlib import Path
from typing import Optional, Tuple


def repo_root(start: Path) -> Path:
    cur = start.resolve()
    if cur.is_file():
        cur = cur.parent
    for p in [cur, *cur.parents]:
        if (p / ".git").exists():
            return p
    cwd = Path.cwd().resolve()
    try:
        cur.relative_to(cwd)
        return cwd
    except ValueError:
        return cur


def resolve_path(args_path: str, args_root: Optional[str] = None) -> Tuple[Path, Path]:
    cwd = Path.cwd()
    p = Path(args_path)

    if args_root:
        root_path = Path(args_root).resolve()
        if p.is_absolute():
            resolved_path = p
        else:
            resolved_path = (root_path / p).resolve()
    else:
        if p.is_absolute():
            resolved_path = p
        else:
            resolved_path = (cwd / p).resolve()
        root_path = repo_root(resolved_path)

    return resolved_path, root_path


def rel_path(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except Exception:
        return path.as_posix()
