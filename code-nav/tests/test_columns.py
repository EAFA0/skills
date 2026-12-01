"""Unit tests for codenav.languages.go.columns — Go identifier column resolution."""

from pathlib import Path

from codenav.languages.go.columns import (
    resolve_go_identifier_column,
    _find_identifiers,
    _find_declaration_name,
    _find_selector_identifier,
)


def test_find_identifiers_returns_non_keyword_tokens():
    line = "func CheckReservedAmountForPostOrder(ctx context.Context) error {"
    idents = _find_identifiers(line)
    names = [n for _, _, n in idents]
    assert "func" not in names
    assert "CheckReservedAmountForPostOrder" in names
    assert "ctx" in names
    assert "context" in names
    assert "Context" in names
    assert "error" in names


def test_find_identifiers_empty_line():
    assert _find_identifiers("") == []
    assert _find_identifiers("   ") == []


def test_find_declaration_name_func():
    start, end, name = _find_declaration_name("func CheckReservedAmountForPostOrder(ctx context.Context) error {")
    assert name == "CheckReservedAmountForPostOrder"
    assert start > 1  # not column 1


def test_find_declaration_name_func_with_receiver():
    start, end, name = _find_declaration_name("func (s *Service) GetUser(id int) *User {")
    assert name == "GetUser"


def test_find_declaration_name_type():
    start, end, name = _find_declaration_name("type User struct {")
    assert name == "User"


def test_find_declaration_name_var():
    start, end, name = _find_declaration_name("var DefaultTimeout = 30 * time.Second")
    assert name == "DefaultTimeout"


def test_find_declaration_name_const():
    start, end, name = _find_declaration_name("const MaxRetries = 3")
    assert name == "MaxRetries"


def test_find_declaration_name_not_declaration():
    result = _find_declaration_name("x := foo.Bar()")
    assert result is None


def test_find_selector_identifier_nearest():
    line = "return s.client.GetUser(id)"
    idents = _find_identifiers(line)
    assert len(idents) >= 3  # return, s, client, GetUser, id

    # Request column near "client"
    start, end, name = _find_selector_identifier(line, 15)
    assert name in ("client", "GetUser")


def test_find_selector_identifier_no_idents():
    result = _find_selector_identifier("   ", 5)
    assert result is None


def test_resolve_go_identifier_column_declaration_name(tmp_path):
    f = tmp_path / "main.go"
    f.write_text("package main\nfunc CheckReservedAmountForPostOrder(ctx context.Context) error {\n    return nil\n}\n")

    result = resolve_go_identifier_column(f, 2, 1)
    assert result.adjusted is True
    assert result.reason == "go-declaration-name"
    assert result.symbol == "CheckReservedAmountForPostOrder"
    assert result.effective_column > 1


def test_resolve_go_identifier_column_first_identifier(tmp_path):
    f = tmp_path / "main.go"
    f.write_text("package main\n    result := someFunc()\n")

    result = resolve_go_identifier_column(f, 2, 1)
    assert result.adjusted is True
    # Line has 2+ identifiers (result, someFunc) → triggers selector rule
    assert result.reason in ("go-first-identifier", "go-selector-identifier")
    assert result.symbol is not None


def test_resolve_go_identifier_column_no_identifier(tmp_path):
    f = tmp_path / "main.go"
    f.write_text("package main\n\n    }\n\n")

    result = resolve_go_identifier_column(f, 3, 1)
    assert result.adjusted is False
    assert result.reason == "no identifier found"
    assert result.effective_column == 1


def test_resolve_go_identifier_column_line_out_of_range(tmp_path):
    f = tmp_path / "main.go"
    f.write_text("package main\nfunc Foo() {}\n")

    result = resolve_go_identifier_column(f, 999, 1)
    assert result.adjusted is False
    assert result.reason == "line out of range"


def test_resolve_go_identifier_column_file_read_error(tmp_path):
    f = tmp_path / "nonexistent.go"

    result = resolve_go_identifier_column(f, 1, 1)
    assert result.adjusted is False
    assert result.reason == "file read error"


def test_resolve_go_identifier_column_type_declaration(tmp_path):
    f = tmp_path / "main.go"
    f.write_text("package main\ntype User struct {\n    ID int\n}\n")

    result = resolve_go_identifier_column(f, 2, 1)
    assert result.adjusted is True
    assert result.reason == "go-declaration-name"
    assert result.symbol == "User"


def test_resolve_go_identifier_column_var_declaration(tmp_path):
    f = tmp_path / "main.go"
    f.write_text("package main\nvar DefaultPort = 8080\n")

    result = resolve_go_identifier_column(f, 2, 1)
    assert result.adjusted is True
    assert result.reason == "go-declaration-name"
    assert result.symbol == "DefaultPort"


def test_resolve_go_identifier_column_const_declaration(tmp_path):
    f = tmp_path / "main.go"
    f.write_text("package main\nconst MaxConnections = 100\n")

    result = resolve_go_identifier_column(f, 2, 1)
    assert result.adjusted is True
    assert result.reason == "go-declaration-name"
    assert result.symbol == "MaxConnections"


def test_resolve_go_identifier_column_already_on_identifier(tmp_path):
    """If column is already on an identifier, should still adjust to declaration name."""
    f = tmp_path / "main.go"
    f.write_text("package main\nfunc Foo() {}\n")

    # Column 6 should be "Foo" — already an identifier
    result = resolve_go_identifier_column(f, 2, 6)
    # Still adjusts because declaration name rule triggers first
    assert result.adjusted is True
    assert result.symbol == "Foo"
