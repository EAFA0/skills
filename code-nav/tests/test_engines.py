"""Unit tests for engine base classes and engine contracts.

Validates that all engines follow the BaseEngine / SearchEngine / OutlineEngine contract,
and that direct engine invocation (not via CLI) produces correct EngineResponse objects.
"""
import json
import io
from pathlib import Path
from unittest.mock import patch

import pytest

from codenav.core.models import EngineResponse, Query, Stats
from codenav.engines.base import (
    BaseEngine,
    SearchEngine,
    OutlineEngine,
    NavigationEngine,
    build_response,
)


# ---------------------------------------------------------------------------
# Base class hierarchy tests
# ---------------------------------------------------------------------------

class TestEngineBaseClasses:
    """Verify the engine class hierarchy and abstract base contracts."""

    def test_search_engine_is_base_engine(self):
        assert issubclass(SearchEngine, BaseEngine)

    def test_outline_engine_is_base_engine(self):
        assert issubclass(OutlineEngine, BaseEngine)

    def test_navigation_engine_is_base_engine(self):
        assert issubclass(NavigationEngine, BaseEngine)

    def test_ripgrep_is_search_engine(self):
        from codenav.engines.ripgrep import RipgrepSearchEngine
        assert issubclass(RipgrepSearchEngine, SearchEngine)
        assert issubclass(RipgrepSearchEngine, BaseEngine)

    def test_astgrep_is_search_engine(self):
        from codenav.engines.astgrep import AstGrepSearchEngine
        assert issubclass(AstGrepSearchEngine, SearchEngine)
        assert issubclass(AstGrepSearchEngine, BaseEngine)

    def test_file_outline_is_outline_engine(self):
        from codenav.engines.outline import FileOutlineEngine
        assert issubclass(FileOutlineEngine, OutlineEngine)
        assert issubclass(FileOutlineEngine, BaseEngine)

    def test_gopls_is_navigation_engine(self):
        from codenav.languages.go.lsp import GoplsNavigationEngine
        assert issubclass(GoplsNavigationEngine, NavigationEngine)
        assert issubclass(GoplsNavigationEngine, BaseEngine)


# ---------------------------------------------------------------------------
# build_response factory tests
# ---------------------------------------------------------------------------

class TestBuildResponse:
    """Verify the build_response factory function."""

    def test_ok_defaults(self):
        resp = build_response(
            action="search",
            query={"text": "foo"},
            results=[{"file": "a.go"}],
            stats=Stats(total_raw=1, returned=1),
        )
        assert isinstance(resp, EngineResponse)
        assert resp.ok is True
        assert resp.action == "search"
        assert resp.query == {"text": "foo"}
        assert len(resp.results) == 1
        assert resp.stats.total_raw == 1
        assert resp.error is None
        assert resp.warnings == []

    def test_with_warnings(self):
        resp = build_response(
            action="search",
            query={},
            results=[],
            stats=Stats(),
            warnings=["warn1", "warn2"],
        )
        assert resp.warnings == ["warn1", "warn2"]

    def test_error_case(self):
        resp = build_response(
            action="search",
            query={},
            results=[],
            stats=Stats(),
            ok=False,
            error_code="NOT_FOUND",
            error_message="nothing found",
            error_retryable=True,
        )
        assert resp.ok is False
        assert resp.error is not None
        assert resp.error.code == "NOT_FOUND"
        assert resp.error.message == "nothing found"
        assert resp.error.retryable is True

    def test_to_envelope_matches_envelope_util(self):
        """build_response -> to_envelope() must produce same shape as utils.envelope."""
        from codenav.utils import envelope

        stats = Stats(total_raw=5, returned=3, filtered=2, truncated=True)
        resp = build_response(
            action="search",
            query={"text": "foo"},
            results=[{"file": "a.go"}],
            stats=stats,
            warnings=["warn"],
        )
        env = resp.to_envelope()

        legacy = envelope(
            action="search",
            query={"text": "foo"},
            results=[{"file": "a.go"}],
            stats=stats.to_dict(),
            warnings=["warn"],
        )

        assert set(env.keys()) == set(legacy.keys())
        assert env["action"] == legacy["action"]
        assert env["query"] == legacy["query"]
        assert env["results"] == legacy["results"]
        assert env["stats"] == legacy["stats"]
        assert env["warnings"] == legacy["warnings"]


# ---------------------------------------------------------------------------
# RipgrepSearchEngine direct invocation tests
# ---------------------------------------------------------------------------

class TestRipgrepSearchEngineDirect:
    """Direct invocation of RipgrepSearchEngine (not via CLI)."""

    @pytest.fixture
    def sample_repo(self, tmp_path):
        f = tmp_path / "repo"
        f.mkdir()
        (f / "main.go").write_text("package main\n\nfunc Hello() {}\nfunc World() {}\n")
        (f / "util.py").write_text("def hello():\n    pass\n")
        return f

    def test_execute_returns_engine_response(self, sample_repo):
        from codenav.engines.ripgrep import RipgrepSearchEngine

        query = Query(
            action="search",
            path=sample_repo,
            root=sample_repo,
            raw_input=".",
            path_resolution="root-relative",
            params={
                "query": "Hello",
                "mode": "literal",
                "max_results": 10,
                "context": 2,
                "before_context": 0,
                "after_context": 0,
                "glob": None,
                "include": None,
                "exclude": None,
                "include_content": False,
                "max_content_chars": 2000,
                "lang": None,
                "kind": None,
                "match": "exact",
                "context_file": None,
                "timeout": 30.0,
            },
        )
        engine = RipgrepSearchEngine()
        resp = engine.execute(query)
        assert isinstance(resp, EngineResponse)
        assert resp.ok is True
        assert resp.action == "search"
        assert len(resp.results) > 0
        assert isinstance(resp.stats, Stats)
        assert resp.stats.total_raw > 0
        assert resp.stats.returned > 0

    def test_query_metadata_in_response(self, sample_repo):
        from codenav.engines.ripgrep import RipgrepSearchEngine

        query = Query(
            action="search",
            path=sample_repo,
            root=sample_repo,
            raw_input=".",
            path_resolution="root-relative",
            params={
                "query": "Hello",
                "mode": "literal",
                "max_results": 10,
                "context": 2,
                "before_context": 0,
                "after_context": 0,
                "glob": None,
                "include": None,
                "exclude": None,
                "include_content": False,
                "max_content_chars": 2000,
                "context_file": None,
                "timeout": 30.0,
            },
        )
        engine = RipgrepSearchEngine()
        resp = engine.execute(query)

        q = resp.query
        assert q["text"] == "Hello"
        assert q["mode"] == "literal"
        assert "root" in q
        assert "resolved_path" in q
        assert "path_resolution" in q
        assert q["path_resolution"] == "root-relative"

    def test_glob_filtering(self, sample_repo):
        from codenav.engines.ripgrep import RipgrepSearchEngine

        query = Query(
            action="search",
            path=sample_repo,
            root=sample_repo,
            raw_input=".",
            path_resolution="root-relative",
            params={
                "query": "hello",
                "mode": "regex",
                "max_results": 10,
                "context": 2,
                "before_context": 0,
                "after_context": 0,
                "glob": ["*.py"],
                "include": None,
                "exclude": None,
                "include_content": False,
                "max_content_chars": 2000,
                "context_file": None,
                "timeout": 30.0,
            },
        )
        engine = RipgrepSearchEngine()
        resp = engine.execute(query)
        files = {r["file"] for r in resp.results}
        assert "util.py" in files
        assert "main.go" not in files

    def test_max_results_truncation(self, sample_repo):
        from codenav.engines.ripgrep import RipgrepSearchEngine

        query = Query(
            action="search",
            path=sample_repo,
            root=sample_repo,
            raw_input=".",
            path_resolution="root-relative",
            params={
                "query": "func",
                "mode": "literal",
                "max_results": 1,
                "context": 0,
                "before_context": 0,
                "after_context": 0,
                "glob": None,
                "include": None,
                "exclude": None,
                "include_content": False,
                "max_content_chars": 2000,
                "context_file": None,
                "timeout": 30.0,
            },
        )
        engine = RipgrepSearchEngine()
        resp = engine.execute(query)
        assert resp.stats.truncated is True
        assert len(resp.results) == 1
        assert any("截断" in w for w in resp.warnings)

    def test_no_query_error(self, sample_repo):
        from codenav.engines.ripgrep import RipgrepSearchEngine

        query = Query(
            action="search",
            path=sample_repo,
            root=sample_repo,
            raw_input=".",
            path_resolution="root-relative",
            params={
                "query": "",
                "mode": "regex",
                "max_results": 10,
                "context": 2,
                "before_context": 0,
                "after_context": 0,
                "include_content": False,
                "max_content_chars": 2000,
                "context_file": None,
                "timeout": 30.0,
            },
        )
        engine = RipgrepSearchEngine()
        resp = engine.execute(query)
        assert resp.ok is False
        assert resp.error is not None
        assert resp.error.code == "QUERY_REQUIRED"

    def test_find_symbol_action(self, sample_repo):
        from codenav.engines.ripgrep import RipgrepSearchEngine

        query = Query(
            action="find-symbol",
            path=sample_repo,
            root=sample_repo,
            raw_input=".",
            path_resolution="root-relative",
            params={
                "query": "Hello",
                "mode": "symbol",
                "match": "exact",
                "max_results": 10,
                "context": 2,
                "before_context": 0,
                "after_context": 0,
                "include_content": False,
                "max_content_chars": 2000,
                "lang": None,
                "kind": None,
                "context_file": None,
                "timeout": 30.0,
            },
        )
        engine = RipgrepSearchEngine()
        resp = engine.execute(query)
        assert resp.ok is True
        assert resp.action == "find-symbol"
        assert len(resp.results) >= 1


# ---------------------------------------------------------------------------
# AstGrepSearchEngine direct invocation tests
# ---------------------------------------------------------------------------

class TestAstGrepSearchEngineDirect:
    """Direct invocation of AstGrepSearchEngine (not via CLI)."""

    @pytest.fixture
    def sample_repo(self, tmp_path):
        f = tmp_path / "repo"
        f.mkdir()
        (f / "main.py").write_text(
            "class Service:\n"
            "    def method(self):\n"
            "        pass\n"
            "\n"
            "def hello():\n"
            "    pass\n"
        )
        return f

    def test_execute_returns_engine_response(self, sample_repo):
        from codenav.engines.astgrep import AstGrepSearchEngine

        query = Query(
            action="search",
            path=sample_repo / "main.py",
            root=sample_repo,
            raw_input="main.py",
            path_resolution="root-relative",
            params={
                "query": "def $NAME($$$ARGS):\n  $$$BODY",
                "lang": "python",
                "max_results": 10,
                "context": 2,
                "preset": None,
                "include_content": False,
                "max_content_chars": 2000,
                "include_meta": False,
                "context_file": None,
                "timeout": 30.0,
            },
        )
        engine = AstGrepSearchEngine()
        resp = engine.execute(query)
        assert isinstance(resp, EngineResponse)
        assert resp.ok is True
        assert resp.action == "search"
        assert len(resp.results) > 0
        assert isinstance(resp.stats, Stats)

    def test_preset_functions(self, sample_repo):
        from codenav.engines.astgrep import AstGrepSearchEngine

        query = Query(
            action="search",
            path=sample_repo / "main.py",
            root=sample_repo,
            raw_input="main.py",
            path_resolution="root-relative",
            params={
                "query": "",
                "lang": "python",
                "max_results": 10,
                "context": 2,
                "preset": "functions",
                "include_content": False,
                "max_content_chars": 2000,
                "include_meta": False,
                "context_file": None,
                "timeout": 30.0,
            },
        )
        engine = AstGrepSearchEngine()
        resp = engine.execute(query)
        assert resp.ok is True
        assert len(resp.results) >= 2  # method + hello

    def test_preset_classes(self, sample_repo):
        from codenav.engines.astgrep import AstGrepSearchEngine

        query = Query(
            action="search",
            path=sample_repo / "main.py",
            root=sample_repo,
            raw_input="main.py",
            path_resolution="root-relative",
            params={
                "query": "",
                "lang": "python",
                "max_results": 10,
                "context": 2,
                "preset": "classes",
                "include_content": False,
                "max_content_chars": 2000,
                "include_meta": False,
                "context_file": None,
                "timeout": 30.0,
            },
        )
        engine = AstGrepSearchEngine()
        resp = engine.execute(query)
        assert resp.ok is True
        assert resp.query["effective_include_content"] is True
        if resp.results:
            assert "content" in resp.results[0]

    def test_no_lang_error(self, tmp_path):
        from codenav.engines.astgrep import AstGrepSearchEngine

        query = Query(
            action="search",
            path=tmp_path,
            root=tmp_path,
            raw_input=".",
            path_resolution="root-relative",
            params={
                "query": "def $NAME",
                "lang": None,
                "max_results": 10,
                "context": 2,
                "preset": None,
                "include_content": False,
                "max_content_chars": 2000,
                "context_file": None,
                "timeout": 30.0,
            },
        )
        engine = AstGrepSearchEngine()
        resp = engine.execute(query)
        assert resp.ok is False
        assert resp.error is not None
        assert resp.error.code == "AST_LANG_REQUIRED"

    def test_no_pattern_error(self, sample_repo):
        from codenav.engines.astgrep import AstGrepSearchEngine

        query = Query(
            action="search",
            path=sample_repo / "main.py",
            root=sample_repo,
            raw_input="main.py",
            path_resolution="root-relative",
            params={
                "query": "",
                "lang": "python",
                "max_results": 10,
                "context": 2,
                "preset": None,
                "include_content": False,
                "max_content_chars": 2000,
                "context_file": None,
                "timeout": 30.0,
            },
        )
        engine = AstGrepSearchEngine()
        resp = engine.execute(query)
        assert resp.ok is False
        assert resp.error is not None
        assert resp.error.code == "AST_PATTERN_REQUIRED"


# ---------------------------------------------------------------------------
# Query model tests (including raw_input)
# ---------------------------------------------------------------------------

class TestQueryModel:
    """Tests for Query model, including the new raw_input field."""

    def test_from_args_populates_raw_input(self, tmp_path):
        import argparse

        repo = tmp_path / "repo"
        repo.mkdir()
        (repo / "main.go").write_text("package main")

        args = argparse.Namespace(
            path="repo", root=None,
            func=lambda: None, format="json", no_snippet=False,
            query="test", mode="regex", max_results=10,
            context=2, timeout=30,
        )
        query = Query.from_args(args, "search")
        assert hasattr(query, "raw_input")
        assert query.raw_input == "repo"

    def test_from_args_with_root(self, tmp_path):
        import argparse

        repo = tmp_path / "repo"
        repo.mkdir()

        args = argparse.Namespace(
            path=".", root=str(repo),
            func=lambda: None, format="json", no_snippet=False,
            query="test", mode="regex", max_results=10,
            context=2, timeout=30,
        )
        query = Query.from_args(args, "search")
        assert query.raw_input == "."
        assert query.path_resolution == "root-relative"
        assert query.root == repo

    def test_params_exclude_cli_attrs(self, tmp_path):
        """Query.params should exclude CLI-only attributes like func/root/path/format."""
        import argparse

        args = argparse.Namespace(
            path=str(tmp_path), root=None, func=lambda: None,
            format="json", no_snippet=False, command="search",
            lsp_command="definition",
            query="foo", mode="regex", max_results=10,
            context=2, timeout=30,
        )
        query = Query.from_args(args, "search")
        for excluded in ("func", "root", "path", "file", "format",
                         "no_snippet", "command", "lsp_command"):
            assert excluded not in query.params
        assert query.params["mode"] == "regex"
        assert query.params["query"] == "foo"
        assert query.params["max_results"] == 10

    def test_params_preserves_search_options(self, tmp_path):
        import argparse

        args = argparse.Namespace(
            path=str(tmp_path), root=None,
            func=lambda: None, format="json", no_snippet=False,
            query="x", mode="symbol", kind="func", match="prefix",
            max_results=5, context=3, glob=["*.go"], include=[],
            exclude=[], include_content=True, max_content_chars=500,
            timeout=15,
        )
        query = Query.from_args(args, "find-symbol")
        assert query.params["mode"] == "symbol"
        assert query.params["kind"] == "func"
        assert query.params["match"] == "prefix"
        assert query.params["max_results"] == 5
        assert query.params["include_content"] is True
        assert query.params["max_content_chars"] == 500
        assert query.params["glob"] == ["*.go"]


# ---------------------------------------------------------------------------
# Legacy wrapper consistency tests
# ---------------------------------------------------------------------------

class TestLegacyWrapperConsistency:
    """Verify legacy wrapper functions produce the same output as direct engine calls."""

    def test_run_rg_matches_engine(self, tmp_path):
        import argparse
        from codenav.engines.ripgrep import RipgrepSearchEngine, run_rg
        from codenav.core.output import print_output

        repo = tmp_path / "repo"
        repo.mkdir()
        (repo / "main.py").write_text("def hello():\n    pass\n")

        args = argparse.Namespace(
            path=str(repo), root=None,
            query="hello", mode="literal",
            max_results=10, context=2,
            before_context=0, after_context=0,
            glob=None, include=None, exclude=None,
            timeout=30.0, include_content=False,
            max_content_chars=2000, lang=None, kind=None,
            match="exact", context_file=None,
            action="search",
            format="json", no_snippet=False,
            func=lambda: None,
        )

        # Direct engine call
        query = Query.from_args(args, "search")
        engine = RipgrepSearchEngine()
        engine_resp = engine.execute(query)
        engine_out = io.StringIO()
        with patch("sys.stdout", engine_out):
            print_output(engine_resp, args)

        # Legacy wrapper call
        wrapper_out = io.StringIO()
        with patch("sys.stdout", wrapper_out):
            run_rg(args)

        engine_data = json.loads(engine_out.getvalue())
        wrapper_data = json.loads(wrapper_out.getvalue())

        assert engine_data["action"] == wrapper_data["action"]
        assert engine_data["ok"] == wrapper_data["ok"]
        assert len(engine_data["results"]) == len(wrapper_data["results"])
        assert engine_data["stats"]["total_raw"] == wrapper_data["stats"]["total_raw"]
        assert engine_data["query"]["text"] == wrapper_data["query"]["text"]

    def test_find_symbol_matches_engine(self, tmp_path):
        import argparse
        from codenav.engines.ripgrep import RipgrepSearchEngine, find_symbol
        from codenav.core.output import print_output

        repo = tmp_path / "repo"
        repo.mkdir()
        (repo / "main.py").write_text("def hello():\n    pass\n")

        args = argparse.Namespace(
            path=str(repo), root=None,
            name="hello",
            max_results=10, context=2,
            before_context=0, after_context=0,
            glob=None, include=None, exclude=None,
            timeout=30.0, include_content=False,
            max_content_chars=2000, lang=None, kind=None,
            match="exact", context_file=None,
            action="find-symbol",
            format="json", no_snippet=False,
            func=lambda: None,
        )

        # Direct engine call (equivalent to what find_symbol sets up)
        engine_args = argparse.Namespace(
            path=str(repo), root=None,
            query="hello", mode="symbol",
            lang=None, preset=None, context_file=None,
            max_results=10, context=2,
            before_context=0, after_context=0,
            glob=None, include=None, exclude=None,
            timeout=30.0, include_content=False,
            max_content_chars=2000, kind=None, match="exact",
            action="find-symbol",
            format="json", no_snippet=False,
            func=lambda: None,
        )
        query = Query.from_args(engine_args, "find-symbol")
        engine = RipgrepSearchEngine()
        engine_resp = engine.execute(query)
        engine_out = io.StringIO()
        with patch("sys.stdout", engine_out):
            print_output(engine_resp, engine_args)

        # Legacy wrapper call
        wrapper_out = io.StringIO()
        with patch("sys.stdout", wrapper_out):
            find_symbol(args)

        engine_data = json.loads(engine_out.getvalue())
        wrapper_data = json.loads(wrapper_out.getvalue())

        assert engine_data["action"] == "find-symbol"
        assert wrapper_data["action"] == "find-symbol"
        assert engine_data["ok"] == wrapper_data["ok"]
        assert len(engine_data["results"]) == len(wrapper_data["results"])
