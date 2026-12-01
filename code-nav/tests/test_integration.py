import subprocess
import json
import tempfile
import sys
from pathlib import Path

CODE_NAV_CMD = [sys.executable, "-m", "codenav"]

def test_imports_preset_stats():
    with tempfile.TemporaryDirectory() as tmpdir:
        fixture = Path(tmpdir) / "fixture.py"
        fixture.write_text("from pathlib import Path\nimport os\n")
        
        proc = subprocess.run(
            CODE_NAV_CMD + ["search", "--mode", "ast", "--preset", "imports", "--lang", "python", "--path", str(fixture)],
            capture_output=True, text=True
        )
        assert proc.returncode == 0
        data = json.loads(proc.stdout)
        
        assert data["stats"]["returned"] == 2
        assert data["stats"]["total_raw"] >= data["stats"]["returned"]
        
        snippets = [r["snippet"] for r in data["results"]]
        assert any("from pathlib import Path" in s for s in snippets)
        assert any("import os" in s for s in snippets)

def test_outline_bypass_agentignore():
    with tempfile.TemporaryDirectory() as tmpdir:
        repo = Path(tmpdir)
        (repo / ".agentignore").write_text("ignored.py\n")
        ignored = repo / "ignored.py"
        ignored.write_text("def ignored_func(): pass\n")
        
        proc = subprocess.run(
            CODE_NAV_CMD + ["outline-file", str(ignored), "--lang", "python"],
            capture_output=True, text=True
        )
        assert proc.returncode == 0
        data = json.loads(proc.stdout)
        
        symbols = [r["name"] for r in data["results"]]
        assert "ignored_func" in symbols, f"ignored_func not found, results: {data['results']}"

def test_outline_bypasses_builtin_excludes_for_explicit_file():
    with tempfile.TemporaryDirectory() as tmpdir:
        repo = Path(tmpdir)
        subprocess.run(["git", "init"], cwd=repo, check=True)
        vendor = repo / "vendor"
        vendor.mkdir()
        fixture = vendor / "v.py"
        fixture.write_text("def vendored():\n    pass\n")

        proc = subprocess.run(
            CODE_NAV_CMD + ["outline-file", str(fixture), "--lang", "python"],
            capture_output=True,
            text=True,
        )
        assert proc.returncode == 0
        data = json.loads(proc.stdout)
        assert any(r["name"] == "vendored" for r in data["results"])

def test_ast_function_explicit_include_content():
    with tempfile.TemporaryDirectory() as tmpdir:
        fixture = Path(tmpdir) / "fixture.py"
        fixture.write_text("def helper(value):\n    normalized = str(value).strip()\n    if not normalized:\n        return 'empty'\n    return normalized.upper()\n")
        
        proc = subprocess.run(
            CODE_NAV_CMD + ["search", "--mode", "ast", "--preset", "functions", "--lang", "python", "--path", str(fixture), "--include-content"],
            capture_output=True, text=True
        )
        assert proc.returncode == 0
        data = json.loads(proc.stdout)
        assert len(data["results"]) == 1
        res = data["results"][0]
        
        assert "content" in res
        assert res["content_scope"] == "ast-node"
        assert "return normalized.upper()" in res["content"]
        assert len(res["snippet"]) <= 500
        assert res["content_truncated"] is False

def test_ast_class_auto_include_content():
    with tempfile.TemporaryDirectory() as tmpdir:
        fixture = Path(tmpdir) / "fixture.py"
        fixture.write_text("class Helper:\n    def do_work(self):\n        pass\n")
        
        proc = subprocess.run(
            CODE_NAV_CMD + ["search", "--mode", "ast", "--preset", "classes", "--lang", "python", "--path", str(fixture)],
            capture_output=True, text=True
        )
        assert proc.returncode == 0
        data = json.loads(proc.stdout)
        res = data["results"][0]
        
        assert "content" in res
        assert res["content_scope"] == "ast-node"
        assert "def do_work(self):" in res["content"]
        assert res["content_truncated"] is False
        assert res["context"] == []  # Context should be empty when content is included and it's ast-node
        assert "meta_variables" not in res  # Meta should be hidden by default

def test_ast_meta_variables_explicit():
    with tempfile.TemporaryDirectory() as tmpdir:
        fixture = Path(tmpdir) / "fixture.py"
        fixture.write_text("class Helper:\n    def do_work(self):\n        pass\n")
        
        proc = subprocess.run(
            CODE_NAV_CMD + ["search", "--mode", "ast", "--preset", "classes", "--lang", "python", "--path", str(fixture), "--include-meta"],
            capture_output=True, text=True
        )
        assert proc.returncode == 0
        data = json.loads(proc.stdout)
        res = data["results"][0]
        
        assert "meta_variables" in res

def test_rg_include_content_warning():
    with tempfile.TemporaryDirectory() as tmpdir:
        fixture = Path(tmpdir) / "fixture.py"
        fixture.write_text("def helper(value):\n    pass\n")
        
        proc = subprocess.run(
            CODE_NAV_CMD + ["find-symbol", "helper", "--path", str(fixture), "--include-content"],
            capture_output=True, text=True
        )
        assert proc.returncode == 0
        data = json.loads(proc.stdout)
        res = data["results"][0]
        
        assert res["source"] == "rg"
        assert res["content_scope"] == "line"
        assert not res["content"].endswith("\n")
        assert not res["snippet"].endswith("\n")
        assert any("rg-backed search/find-symbol only returns matched lines" in w for w in data["warnings"])

def test_content_truncation():
    with tempfile.TemporaryDirectory() as tmpdir:
        fixture = Path(tmpdir) / "huge.py"
        long_body = "    pass\n" * 1000
        fixture.write_text(f"def huge_helper():\n{long_body}")
        
        proc = subprocess.run(
            CODE_NAV_CMD + ["search", "--mode", "ast", "--preset", "functions", "--lang", "python", "--path", str(fixture), "--include-content", "--max-content-chars", "1000"],
            capture_output=True, text=True
        )
        assert proc.returncode == 0
        data = json.loads(proc.stdout)
        res = data["results"][0]
        
        assert res["content_truncated"] is True
        assert res["content_total_chars"] > res["content_chars"]
        assert data["stats"]["content_truncated_count"] == 1
        assert res["content_chars"] <= 1000
        assert len(res["content"]) <= 1000
        assert any("被 --max-content-chars=1000 截断" in w for w in data["warnings"])

def test_content_truncated_count_only_returned():
    with tempfile.TemporaryDirectory() as tmpdir:
        fixture = Path(tmpdir) / "multi.py"
        body = "def short_func():\n    pass\n\n"
        for i in range(5):
            body += f"def long_func_{i}():\n" + "    pass\n" * 100 + "\n"
        fixture.write_text(body)
        
        proc = subprocess.run(
            CODE_NAV_CMD + ["search", "--mode", "ast", "--preset", "functions", "--lang", "python", "--path", str(fixture), "--include-content", "--max-content-chars", "100", "--max-results", "1"],
            capture_output=True, text=True
        )
        assert proc.returncode == 0
        data = json.loads(proc.stdout)
        
        assert data["stats"]["returned"] == 1
        res = data["results"][0]
        # First result should be short_func which is not truncated
        if "short_func" in res["snippet"]:
            assert res["content_truncated"] is False
            assert data["stats"]["content_truncated_count"] == 0
        else:
            assert res["content_truncated"] is True
            assert data["stats"]["content_truncated_count"] == 1

def test_invalid_max_content_chars():
    proc = subprocess.run(
        CODE_NAV_CMD + ["search", "--mode", "ast", "--preset", "functions", "--include-content", "--max-content-chars", "0"],
        capture_output=True, text=True
    )
    assert proc.returncode != 0
    
    proc2 = subprocess.run(
        CODE_NAV_CMD + ["search", "--mode", "ast", "--preset", "functions", "--include-content", "--max-content-chars", "-1"],
        capture_output=True, text=True
    )
    assert proc2.returncode != 0

def test_query_echo_include_content():
    with tempfile.TemporaryDirectory() as tmpdir:
        fixture = Path(tmpdir) / "fixture.py"
        fixture.write_text("class Helper:\n    pass\n")
        
        proc = subprocess.run(
            CODE_NAV_CMD + ["search", "--mode", "ast", "--preset", "classes", "--lang", "python", "--path", str(fixture), "--max-content-chars", "1000"],
            capture_output=True, text=True
        )
        assert proc.returncode == 0
        data = json.loads(proc.stdout)
        
        query = data["query"]
        assert query["include_content"] is False
        assert query["effective_include_content"] is True
        assert query["max_content_chars"] == 1000
