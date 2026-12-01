#!/usr/bin/env python3
import os
import subprocess
import sys
from pathlib import Path
import json
import shutil
import tempfile

# Resolve paths relative to this script
SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
CODE_NAV_SCRIPT = SCRIPT_DIR / "code-nav"
PYTHONPATH = str(SCRIPT_DIR)
TESTS_DIR = SKILL_ROOT / "tests"


def run_cmd(cmd, env=None):
    print(f"Running: {' '.join(str(c) for c in cmd)}")
    run_env = os.environ.copy()
    if env:
        run_env.update(env)
    proc = subprocess.run(cmd, text=True, capture_output=True, env=run_env)
    return proc


def assert_cmd(cmd, env=None):
    print(f"Running: {' '.join(str(c) for c in cmd)}")
    run_env = os.environ.copy()
    if env:
        run_env.update(env)
    proc = subprocess.run(cmd, text=True, capture_output=True, env=run_env)
    if proc.returncode != 0:
        if proc.stdout:
            print(proc.stdout)
        if proc.stderr:
            print(proc.stderr, file=sys.stderr)
        sys.exit(proc.returncode)
    return proc


def main():
    print("--- code-nav dev smoke test ---")

    # 1. Clean up pycache
    for p in SKILL_ROOT.rglob("__pycache__"):
        try:
            shutil.rmtree(p)
        except OSError:
            pass
    for p in SKILL_ROOT.rglob("*.pyc"):
        try:
            p.unlink()
        except OSError:
            pass

    # 2. py_compile
    proc = run_cmd(["python3", "-m", "py_compile", str(CODE_NAV_SCRIPT)])
    if proc.returncode != 0:
        print(proc.stderr)
        sys.exit(1)

    code_nav = ["python3", str(CODE_NAV_SCRIPT)]

    # 3. doctor
    proc = run_cmd(code_nav + ["doctor"])
    print("doctor status:", proc.returncode)

    # 3.1 installed-module-compatible entrypoint
    proc = assert_cmd(
        ["python3", "-m", "codenav", "version"],
        env={"PYTHONPATH": PYTHONPATH},
    )
    version_data = json.loads(proc.stdout)
    assert version_data["ok"] is True
    assert version_data["action"] == "version"

    commands_py = SCRIPT_DIR / "codenav" / "cli" / "commands.py"
    main_py = SCRIPT_DIR / "codenav" / "cli" / "main.py"
    outline_py = SCRIPT_DIR / "codenav" / "engines" / "outline.py"
    codenav_dir = SCRIPT_DIR / "codenav"

    # 4. outline-file commands.py
    proc = run_cmd(code_nav + ["outline-file", str(commands_py)])
    assert proc.returncode == 0
    data = json.loads(proc.stdout)
    symbols = [x["name"] for x in data["results"]]
    for s in ["tool_status", "handle_doctor"]:
        assert s in symbols, f"{s} not found in outline of commands.py. Got: {symbols}"

    # outline-file main.py
    proc = run_cmd(code_nav + ["outline-file", str(main_py)])
    assert proc.returncode == 0
    data = json.loads(proc.stdout)
    symbols = [x["name"] for x in data["results"]]
    for s in ["build_parser", "main"]:
        assert s in symbols, f"{s} not found in outline of main.py. Got: {symbols}"

    # outline-file outline.py (nested)
    proc = run_cmd(code_nav + ["outline-file", str(outline_py)])
    assert proc.returncode == 0
    data = json.loads(proc.stdout)
    ast_grep_func = next(
        (x for x in data["results"] if x["name"] == "outline_with_ast_grep"), None
    )
    assert ast_grep_func is not None, "outline_with_ast_grep not found"
    children_symbols = [x["name"] for x in ast_grep_func.get("children", [])]
    assert "build_node" in children_symbols, f"build_node not found in children. Got: {children_symbols}"
    assert "clean" in children_symbols, f"clean not found in children. Got: {children_symbols}"
    for c in ast_grep_func.get("children", []):
        assert c["symbol_kind"] == "nested_function", f"Expected nested_function, got {c['symbol_kind']}"
    assert ast_grep_func["end_line"] is not None

    # 5. AST presets & Imports with Temporary Fixture
    with tempfile.TemporaryDirectory() as tmpdir:
        fixture_path = Path(tmpdir) / "fixture.py"
        fixture_path.write_text("from pathlib import Path\nimport os\n\ndef my_func():\n    pass\n")

        proc = run_cmd(code_nav + [
            "search", "--mode", "ast", "--preset", "imports",
            "--lang", "python", "--path", str(fixture_path),
        ])
        assert proc.returncode == 0
        data = json.loads(proc.stdout)
        snippets = [x["snippet"] for x in data["results"]]
        assert any("from pathlib import Path" in s for s in snippets), \
            f"from ... import ... not found: {snippets}"
        assert any("import os" in s for s in snippets), f"import os not found: {snippets}"

    proc = run_cmd(code_nav + [
        "search", "--mode", "ast", "--preset", "async-functions",
        "--lang", "python", "--path", str(codenav_dir),
    ])
    assert proc.returncode == 0
    data = json.loads(proc.stdout)
    assert len(data["results"]) == 0, "async-functions should return 0 in this project"

    proc = run_cmd(code_nav + [
        "search", "--mode", "ast", "--preset", "functions",
        "--lang", "python", "--path", str(codenav_dir),
        "--max-results", "100",
    ])
    assert proc.returncode == 0
    data = json.loads(proc.stdout)
    assert len(data["results"]) > 30, "functions preset returned too few results"

    # 6. find-symbol
    proc = run_cmd(code_nav + [
        "find-symbol", "outline_file", "--path", str(codenav_dir),
    ])
    assert proc.returncode == 0
    data = json.loads(proc.stdout)
    files = [x["file"] for x in data["results"]]
    assert any("outline.py" in f for f in files), \
        f"find-symbol outline_file did not find outline.py: {files}"

    # 7. read-symbol: full body of a named symbol in one hop
    proc = run_cmd(code_nav + [
        "read-symbol", str(outline_py), "outline_with_ast_grep",
    ])
    assert proc.returncode == 0, f"read-symbol failed: {proc.stderr}"
    data = json.loads(proc.stdout)
    assert data["ok"] is True
    assert data["stats"]["returned"] == 1, f"expected 1 hit, got {data['stats']}"
    res0 = data["results"][0]
    assert res0["name"] == "outline_with_ast_grep"
    assert "def outline_with_ast_grep" in res0["content"], \
        "read-symbol content missing the function signature"
    assert res0["end_line"] is not None

    # read-symbol: missing symbol -> SYMBOL_NOT_FOUND, exit 2
    proc = run_cmd(code_nav + [
        "read-symbol", str(outline_py), "definitely_not_here_xyz",
    ])
    assert proc.returncode == 2, f"expected exit 2 for not-found, got {proc.returncode}"
    data = json.loads(proc.stdout)
    assert data["ok"] is False
    assert data["error"]["code"] == "SYMBOL_NOT_FOUND", f"got {data['error']}"

    is_full = "--full" in sys.argv
    if is_full:
        print("Running full suite...")
        assert_cmd(
            ["uv", "run", "--no-project", "--with", "pytest", "pytest", "-q", str(TESTS_DIR)],
            env={"PYTHONPATH": PYTHONPATH},
        )

    print("All smoke tests passed!")


if __name__ == "__main__":
    main()
