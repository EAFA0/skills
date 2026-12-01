import fnmatch
import os
from pathlib import Path
from typing import Iterable, List, Optional

from codenav.constants import BUILTIN_EXCLUDES, GENERATED_DIRS, GENERATED_PATTERNS, SOURCE_EXTS


def norm_for_match(path: str) -> str:
    return path.replace(os.sep, "/").lstrip("./")


def read_agentignore(root: Path) -> List[str]:
    ignore = root / ".agentignore"
    patterns: List[str] = []
    if not ignore.exists():
        return patterns
    try:
        for raw in ignore.read_text(errors="replace").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            patterns.append(line)
    except OSError:
        pass
    return patterns


def pattern_matches(path: str, pattern: str) -> bool:
    p = norm_for_match(path)
    pat = pattern.strip().replace(os.sep, "/")
    if not pat:
        return False
    if pat.endswith("/"):
        target = pat.rstrip("/")
        return p == target or p.startswith(target + "/") or ("/" + target + "/") in ("/" + p + "/")
    if pat.startswith("/"):
        return fnmatch.fnmatch(p, pat.lstrip("/"))
    return fnmatch.fnmatch(p, pat) or fnmatch.fnmatch(Path(p).name, pat) or fnmatch.fnmatch(p, "**/" + pat)


def globs_for_pushdown(pattern: str) -> List[str]:
    pat = pattern.strip().replace(os.sep, "/")
    if not pat or pat.startswith("!"):
        return []
    anchored = pat.startswith("/")
    if anchored:
        pat = pat.lstrip("/")
    if pat.endswith("/"):
        body = pat.rstrip("/") + "/**"
        return ["!" + body] if anchored else ["!" + body, "!**/" + body]
    if "/" not in pat:
        if any(ch in pat for ch in "*?["):
            return ["!" + pat, "!**/" + pat]
        return ["!" + pat, "!**/" + pat, "!**/" + pat + "/**"]
    return ["!" + pat]


def pushdown_globs(agent_patterns: Iterable[str], include_generated: bool = False) -> List[str]:
    globs: List[str] = []
    patterns = [*BUILTIN_EXCLUDES]
    if not include_generated:
        patterns += [*GENERATED_DIRS, *GENERATED_PATTERNS]
    patterns += [*agent_patterns]
    for pat in patterns:
        globs.extend(globs_for_pushdown(pat))
    # Preserve order but avoid duplicate args.
    return list(dict.fromkeys(globs))


def classify_filter(path: str, agent_patterns: Iterable[str], include_generated: bool = False) -> Optional[str]:
    p = norm_for_match(path)
    parts = p.split("/")
    for ex in BUILTIN_EXCLUDES:
        token = ex.strip("/")
        if token in parts:
            if token in {"vendor"}:
                return "vendor"
            if token in {"node_modules", "site-packages", ".venv", "venv"}:
                return "dependency"
            if token in {"dist", "build", "coverage", ".next", ".turbo", "__pycache__"}:
                return "build-artifact"
            return "excluded"
    if not include_generated:
        for generated_dir in GENERATED_DIRS:
            if pattern_matches(p, generated_dir):
                return "generated"
        for pat in GENERATED_PATTERNS:
            if pattern_matches(p, pat):
                return "generated"
    for pat in agent_patterns:
        if pattern_matches(p, pat):
            return ".agentignore"
    return None


def score_path(path: str, query: str, context_file: Optional[str] = None) -> float:
    p = norm_for_match(path)
    score = 0.5
    base = Path(p).name
    q = query.lower()
    if q and q in base.lower():
        score += 0.2
    if any(p.startswith(prefix) for prefix in ("internal/", "pkg/", "src/", "app/", "cmd/")):
        score += 0.12
    if Path(p).suffix in SOURCE_EXTS:
        score += 0.08
    if p.endswith(("_test.go", "_test.py", ".test.ts", ".spec.ts", ".spec.tsx")):
        score -= 0.08
    if context_file:
        cdir = str(Path(context_file).parent).replace(os.sep, "/")
        if cdir != "." and p.startswith(cdir.rstrip("/") + "/"):
            score += 0.12
    return round(max(0.0, min(score, 1.0)), 3)
