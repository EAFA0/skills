import json
import pytest
import io
from unittest.mock import patch, MagicMock

from codenav.cli import main

def run_cli(*args):
    stdout = io.StringIO()
    stderr = io.StringIO()
    with patch("sys.stdout", stdout), patch("sys.stderr", stderr):
        try:
            returncode = main(list(args))
        except SystemExit as e:
            returncode = e.code
    
    mock_res = MagicMock()
    mock_res.returncode = returncode
    mock_res.stdout = stdout.getvalue()
    mock_res.stderr = stderr.getvalue()
    return mock_res

@pytest.fixture
def mock_repo(tmp_path):
    # Keep repository-root path assertions isolated from any parent Git worktree.
    (tmp_path / ".git").mkdir()

    f = tmp_path / "main.go"
    f.write_text("package main\n\nfunc PointDeductAmount() {}\nfunc PointRate() {}\nfunc FillOrderPointInfo() {}\n")
    
    test_f = tmp_path / "main_test.go"
    test_f.write_text("package main\n\nfunc TestPointDeductAmount() {}\n")
    
    f2 = tmp_path / "other.py"
    f2.write_text("def PointDeductAmount():\n    pass\n")
    
    return tmp_path

def test_search_literal_vs_regex(mock_repo):
    # literal search for PointDeductAmount|PointRate (should find nothing because | is literal)
    res = run_cli("search", "PointDeductAmount|PointRate", "--mode", "literal", "--path", str(mock_repo))
    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert len(data["results"]) == 0
    
    # regex search for PointDeductAmount|PointRate
    res = run_cli("search", "PointDeductAmount|PointRate", "--mode", "regex", "--path", str(mock_repo))
    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert len(data["results"]) > 0
    assert any("PointDeductAmount" in r["snippet"] for r in data["results"])
    assert any("PointRate" in r["snippet"] for r in data["results"])

def test_search_context_lines(mock_repo):
    # -A 1 -B 1
    res = run_cli("search", "PointRate", "--mode", "literal", "--path", str(mock_repo), "-A", "1", "-B", "1")
    assert res.returncode == 0
    data = json.loads(res.stdout)
    res_node = data["results"][0]
    assert "context" in res_node
    assert len(res_node["context"]) >= 3 # before, match, after

def test_search_glob_filtering(mock_repo):
    # --include *.go
    res = run_cli("search", "PointDeductAmount", "--mode", "literal", "--path", str(mock_repo), "--include", "*.go")
    data = json.loads(res.stdout)
    files = [r["file"] for r in data["results"]]
    assert "main.go" in files
    assert "main_test.go" in files
    assert "other.py" not in files

    # --exclude *_test.go
    res = run_cli("search", "PointDeductAmount", "--mode", "literal", "--path", str(mock_repo), "--include", "*.go", "--exclude", "*_test.go")
    data = json.loads(res.stdout)
    files = [r["file"] for r in data["results"]]
    assert "main.go" in files
    assert "main_test.go" not in files

def test_search_truncation(mock_repo):
    # max-results 1
    res = run_cli("search", "PointDeductAmount", "--mode", "literal", "--path", str(mock_repo), "--max-results", "1")
    data = json.loads(res.stdout)
    assert len(data["results"]) == 1
    assert data["stats"]["truncated"] is True
    assert any("截断" in w for w in data["warnings"])

def test_find_symbol_contract(mock_repo):
    # exact
    res = run_cli("find-symbol", "PointRate", "--path", str(mock_repo))
    data = json.loads(res.stdout)
    assert len(data["results"]) == 1

    # prefix
    res = run_cli("find-symbol", "Point", "--match", "prefix", "--path", str(mock_repo))
    data = json.loads(res.stdout)
    assert len(data["results"]) > 0

    # contains
    res = run_cli("find-symbol", "Point", "--match", "contains", "--path", str(mock_repo))
    data = json.loads(res.stdout)
    assert len(data["results"]) >= 3

    # kind func
    res = run_cli("find-symbol", "PointDeductAmount", "--kind", "func", "--path", str(mock_repo))
    data = json.loads(res.stdout)
    assert len(data["results"]) > 0

    # find something not existing
    res = run_cli("find-symbol", "NotExistSymbol", "--path", str(mock_repo))
    data = json.loads(res.stdout)
    assert data["ok"] is True
    assert len(data["results"]) == 0


def test_regex_alternation_normalization(mock_repo):
    """BRE-style \\| should be normalized to ERE | for alternation."""
    # With backslash-pipe (grep BRE habit)
    res = run_cli("search", "PointDeductAmount\\|PointRate", "--mode", "regex", "--path", str(mock_repo))
    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert data["ok"] is True
    assert data["query"].get("normalized_from") == "PointDeductAmount\\|PointRate"
    assert data["query"]["pattern"] == "PointDeductAmount|PointRate"
    assert len(data["results"]) > 0
    assert any("PointDeductAmount" in r["snippet"] for r in data["results"])
    assert any("PointRate" in r["snippet"] for r in data["results"])

    # Plain pipe should also work (no normalization needed)
    res = run_cli("search", "PointDeductAmount|PointRate", "--mode", "regex", "--path", str(mock_repo))
    data = json.loads(res.stdout)
    assert "normalized_from" not in data["query"]
    assert len(data["results"]) > 0


def test_count_only(mock_repo):
    """--count-only should return per-file match counts."""
    res = run_cli("search", "PointDeductAmount", "--mode", "literal", "--path", str(mock_repo), "--count-only")
    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert data["ok"] is True
    assert len(data["results"]) > 0
    for r in data["results"]:
        assert r["kind"] == "file_count"
        assert "file" in r
        assert "count" in r
        assert isinstance(r["count"], int)
        assert r["count"] > 0
    # main.go has 1 match, main_test.go has 1 match
    files = {r["file"]: r["count"] for r in data["results"]}
    assert "main.go" in files
    assert "main_test.go" in files
    assert files["main.go"] == 1
    assert files["main_test.go"] == 1


def test_count_only_text_format(mock_repo):
    """--count-only with --format text should print count\\tfile."""
    res = run_cli("search", "PointDeductAmount", "--mode", "literal", "--path", str(mock_repo),
                  "--count-only", "--format", "text")
    assert res.returncode == 0
    lines = res.stdout.strip().splitlines()
    assert len(lines) > 0
    for line in lines:
        parts = line.split("\t")
        assert len(parts) == 2
        assert int(parts[0]) > 0


def test_multi_path_search(tmp_path):
    """--path can be specified multiple times; results merged across paths."""
    repo1 = tmp_path / "repo1"
    repo2 = tmp_path / "repo2"
    repo1.mkdir()
    repo2.mkdir()
    (repo1 / "a.go").write_text("package a\nfunc SharedFunc() {}\nfunc OnlyInA() {}\n")
    (repo2 / "b.go").write_text("package b\nfunc SharedFunc() {}\nfunc OnlyInB() {}\n")

    res = run_cli("search", "SharedFunc", "--mode", "literal",
                  "--path", str(repo1), "--path", str(repo2))
    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert data["ok"] is True
    assert data["query"].get("paths") == [str(repo1), str(repo2)]
    files = {r["file"] for r in data["results"]}
    assert any("a.go" in f for f in files)
    assert any("b.go" in f for f in files)


def test_multi_path_find_symbol(tmp_path):
    """find-symbol with multiple --path should merge results."""
    repo1 = tmp_path / "repo1"
    repo2 = tmp_path / "repo2"
    repo1.mkdir()
    repo2.mkdir()
    (repo1 / "a.go").write_text("package a\nfunc MyHandler() {}\n")
    (repo2 / "b.go").write_text("package b\nfunc MyHandler() {}\n")

    res = run_cli("find-symbol", "MyHandler",
                  "--path", str(repo1), "--path", str(repo2))
    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert data["ok"] is True
    assert len(data["results"]) >= 2


def test_generated_dir_default_filter_and_include_generated(tmp_path):
    """kitex_gen/ is filtered by default; --include-generated restores it."""
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    (repo / "kitex_gen").mkdir()
    (repo / "kitex_gen" / "foo.go").write_text(
        "package foo\n\nfunc PreOrderGenerated() {}\n"
    )
    (repo / "main.go").write_text("package main\n\nfunc PreOrderGenerated() {}\n")

    # Directory search: generated dir is pushdown-excluded by default.
    res = run_cli("search", "PreOrderGenerated", "--mode", "literal", "--path", str(repo))
    assert res.returncode == 0
    data = json.loads(res.stdout)
    files = [r["file"] for r in data["results"]]
    assert "main.go" in files
    assert all("kitex_gen" not in f for f in files)

    res = run_cli("search", "PreOrderGenerated", "--mode", "literal",
                  "--path", str(repo), "--include-generated")
    assert res.returncode == 0
    data = json.loads(res.stdout)
    files = [r["file"] for r in data["results"]]
    assert any("kitex_gen" in f for f in files)

    # Explicit file path bypasses pushdown, so classify_filter must account it.
    res = run_cli("search", "PreOrderGenerated", "--mode", "literal",
                  "--path", str(repo / "kitex_gen" / "foo.go"))
    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert data["results"] == []
    assert data["stats"]["filter_reasons"].get("generated", 0) >= 1

    res = run_cli("search", "PreOrderGenerated", "--mode", "literal",
                  "--path", str(repo / "kitex_gen" / "foo.go"), "--include-generated")
    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert any("kitex_gen" in r["file"] for r in data["results"])

    # find-symbol follows the same contract.
    res = run_cli("find-symbol", "PreOrderGenerated", "--path", str(repo))
    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert all("kitex_gen" not in r["file"] for r in data["results"])

    res = run_cli("find-symbol", "PreOrderGenerated", "--path", str(repo), "--include-generated")
    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert any("kitex_gen" in r["file"] for r in data["results"])

    res = run_cli("find-symbol", "PreOrderGenerated",
                  "--path", str(repo / "kitex_gen" / "foo.go"))
    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert data["results"] == []
    assert data["stats"]["filter_reasons"].get("generated", 0) >= 1
