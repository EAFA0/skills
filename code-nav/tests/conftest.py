"""Pytest configuration for code-nav tests.

Ensures the codenav package is importable both in the test process
and in subprocesses launched by integration tests.
"""

import os
import sys
from pathlib import Path

import pytest

# Add scripts/ to PYTHONPATH so `python -m codenav` works in subprocesses
SCRIPTS_DIR = Path(__file__).parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

# Also set env var for subprocess-based tests
_pythonpath = os.environ.get("PYTHONPATH", "")
if str(SCRIPTS_DIR) not in _pythonpath:
    os.environ["PYTHONPATH"] = str(SCRIPTS_DIR) + (":" + _pythonpath if _pythonpath else "")


@pytest.fixture(autouse=True)
def reset_ast_grep_cache():
    """Reset the module-level ast-grep binary cache around every test.

    get_ast_grep_cmd() memoizes its result. Tests that patch shutil.which
    (e.g. doctor tests) would otherwise leak a cached None into later tests
    that rely on the real binary.
    """
    import codenav.engines.astgrep as astgrep_mod

    original_checked = astgrep_mod._ast_grep_checked
    original_cmd = astgrep_mod._verified_ast_grep_cmd
    astgrep_mod._ast_grep_checked = False
    astgrep_mod._verified_ast_grep_cmd = None
    yield
    astgrep_mod._ast_grep_checked = original_checked
    astgrep_mod._verified_ast_grep_cmd = original_cmd
