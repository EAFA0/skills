import json
import os
import re
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = PROJECT_ROOT / "pyproject.toml"


def pyproject_text() -> str:
    return PYPROJECT.read_text()


def pyproject_version() -> str:
    match = re.search(r'^version = "([^"]+)"$', pyproject_text(), re.MULTILINE)
    assert match is not None
    return match.group(1)


def test_pyproject_declares_installable_cli():
    text = pyproject_text()

    assert 'name = "code-nav"' in text
    assert 'code-nav = "codenav.cli.main:main"' in text
    assert 'where = ["scripts"]' in text


def test_package_version_matches_pyproject():
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))
    try:
        import codenav

        assert codenav.__version__ == pyproject_version()
    finally:
        sys.path.pop(0)


def test_python_module_entrypoint_works():
    proc = subprocess.run(
        [sys.executable, "-m", "codenav", "version"],
        cwd=str(PROJECT_ROOT),
        env={**os.environ, "PYTHONPATH": str(PROJECT_ROOT / "scripts")},
        text=True,
        capture_output=True,
        check=False,
    )

    assert proc.returncode == 0, proc.stderr
    data = json.loads(proc.stdout)
    assert data["ok"] is True
    assert data["action"] == "version"


def test_console_entrypoint_target_imports():
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))
    try:
        from codenav.cli.main import main

        assert callable(main)
    finally:
        sys.path.pop(0)
