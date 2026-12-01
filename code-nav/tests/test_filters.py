from codenav.filters import (
    norm_for_match, pattern_matches, globs_for_pushdown,
    classify_filter, pushdown_globs, score_path
)

def test_norm_for_match():
    assert norm_for_match("./a/b.txt") == "a/b.txt"
    assert norm_for_match("a/b.txt") == "a/b.txt"

def test_pattern_matches():
    assert pattern_matches("a/b/c.txt", "*.txt") is True
    assert pattern_matches("a/b/c.txt", "a/") is True
    assert pattern_matches("a/b/c.txt", "a/b/") is True
    assert pattern_matches("a/b/c.txt", "b/") is True
    assert pattern_matches("a/b/c.txt", "*.md") is False

def test_globs_for_pushdown():
    assert globs_for_pushdown("*.txt") == ["!*.txt", "!**/*.txt"]
    assert globs_for_pushdown("vendor/") == ["!vendor/**", "!**/vendor/**"]
    assert globs_for_pushdown("/vendor/") == ["!vendor/**"]

def test_classify_filter():
    assert classify_filter("vendor/a.txt", []) == "vendor"
    assert classify_filter("node_modules/a.txt", []) == "dependency"
    assert classify_filter("dist/b.js", []) == "build-artifact"
    assert classify_filter("some_file.pb.go", []) == "generated"
    assert classify_filter("normal/file.py", ["ignored/"]) is None
    assert classify_filter("ignored/file.py", ["ignored/"]) == ".agentignore"

def test_classify_filter_generated_dirs_and_override():
    assert classify_filter("kitex_gen/base/base.go", []) == "generated"
    assert classify_filter("kitex_gen/base/base.go", [], include_generated=True) is None
    assert classify_filter("some_file.pb.go", [], include_generated=True) is None
    # .agentignore and builtin excludes still apply with include_generated
    assert classify_filter("ignored/file.py", ["ignored/"], include_generated=True) == ".agentignore"
    assert classify_filter("vendor/a.txt", [], include_generated=True) == "vendor"

def test_pushdown_globs_include_generated():
    default_globs = pushdown_globs([])
    assert "!kitex_gen/**" in default_globs
    assert "!*.pb.go" in default_globs

    included_globs = pushdown_globs([], include_generated=True)
    assert "!kitex_gen/**" not in included_globs
    assert "!*.pb.go" not in included_globs
    # builtin excludes always apply
    assert "!vendor/**" in included_globs

    ignored_globs = pushdown_globs(["custom_gen/"], include_generated=True)
    assert "!custom_gen/**" in ignored_globs

def test_score_path():
    assert score_path("src/app/main.go", "main") > 0.5
    assert score_path("vendor/main.go", "test") <= 0.7
    assert score_path("app_test.go", "app") < score_path("app.go", "app")
