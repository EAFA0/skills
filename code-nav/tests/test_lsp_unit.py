"""Unit tests for codenav.languages.go.lsp — sanitize_gopls_stderr and helpers."""

from codenav.languages.go.lsp import sanitize_gopls_stderr


def test_sanitize_empty_stderr():
    clean, suppressed = sanitize_gopls_stderr("")
    assert clean == ""
    assert suppressed == 0


def test_sanitize_none_stderr():
    clean, suppressed = sanitize_gopls_stderr(None)
    assert clean == ""
    assert suppressed == 0


def test_sanitize_benign_orphaned_files():
    stderr = "2026/06/08 11:47:04 warning: while diagnosing orphaned files: session is shut down\n"
    clean, suppressed = sanitize_gopls_stderr(stderr)
    assert "orphaned files" not in clean
    assert suppressed == 1


def test_sanitize_benign_session_shut_down():
    stderr = "session is shut down\n"
    clean, suppressed = sanitize_gopls_stderr(stderr)
    assert "session is shut down" not in clean
    assert suppressed == 1


def test_sanitize_mixed_benign_and_real():
    stderr = (
        "session is shut down\n"
        "gopls: could not find package\n"
        "while diagnosing orphaned files: session is shut down\n"
    )
    clean, suppressed = sanitize_gopls_stderr(stderr)
    assert "session is shut down" not in clean
    assert "orphaned files" not in clean
    assert "could not find package" in clean
    assert suppressed == 2


def test_sanitize_only_real_errors():
    stderr = "gopls: internal error: nil pointer dereference\n"
    clean, suppressed = sanitize_gopls_stderr(stderr)
    assert "nil pointer dereference" in clean
    assert suppressed == 0


def test_sanitize_multiple_benign_lines():
    stderr = (
        "session is shut down\n"
        "session is shut down\n"
        "session is shut down\n"
    )
    clean, suppressed = sanitize_gopls_stderr(stderr)
    assert clean == ""
    assert suppressed == 3


def test_sanitize_empty_lines_ignored():
    stderr = "\n\nsession is shut down\n\n\n"
    clean, suppressed = sanitize_gopls_stderr(stderr)
    assert clean == ""
    assert suppressed == 1
