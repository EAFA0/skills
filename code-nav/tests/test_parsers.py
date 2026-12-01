import pytest
from codenav.parsers import (
    parse_location, ast_lang_for, ast_pattern_for, symbol_declaration_regex,
    go_decl_kind, infer_symbol
)

def test_parse_location():
    assert parse_location("file.py:10:5") == ("file.py", 10, "5")
    assert parse_location("file.py:10:UserService") == ("file.py", 10, "UserService")
    with pytest.raises(ValueError):
        parse_location("file.py:10")

def test_ast_lang_for(tmp_path):
    f = tmp_path / "test.py"
    f.write_text("def hello(): pass")
    assert ast_lang_for(f, None) == "python"
    
    # Explicit override
    assert ast_lang_for(f, "javascript") == "javascript"

def test_ast_pattern_for():
    pats, warns = ast_pattern_for("python", "", "functions")
    assert pats == ["def $$$"]
    assert len(warns) == 0

    pats2, warns2 = ast_pattern_for("python", "", "unknown")
    assert pats2 == []
    assert len(warns2) == 1
    assert "不支持" in warns2[0]

    pats3, warns3 = ast_pattern_for("python", "", "imports")
    assert pats3 == ["import $$$", "from $$$ import $$$"]
    assert len(warns3) == 0

def test_symbol_declaration_regex():
    reg = symbol_declaration_regex("MyClass")
    import re
    assert re.search(reg, "class MyClass:")
    assert re.search(reg, "func (r *Receiver) MyClass()")
    assert not re.search(reg, "MyClass2")

def test_go_decl_kind():
    assert go_decl_kind("func hello() {", "function_declaration") == "function"
    assert go_decl_kind("type MyStruct struct {", "type_spec") == "struct"
    assert go_decl_kind("const (\n A = 1\n)", "const_declaration") == "const_group"
    
    # Fallback logic
    assert go_decl_kind("func hello() {") == "function"
    assert go_decl_kind("type MyStruct struct {") == "struct"

def test_infer_symbol():
    assert infer_symbol("class User:") == "User"
    assert infer_symbol("def get_user():") == "get_user"
    assert infer_symbol("type MyType struct") == "MyType"
    assert infer_symbol("const MAX_RETRIES = 5") == "MAX_RETRIES"
    assert infer_symbol("export const myFunc = () => {}") == "myFunc"
    assert infer_symbol("func (r *Recv) DoSomething()") == "DoSomething"
