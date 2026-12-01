from pathlib import Path
from codenav.engines.extract import is_type_like_symbol, find_smallest_enclosing, extract_node_content, extract_fallback_content

def test_extract_fallback_content(tmp_path: Path):
    f = tmp_path / "test.go"
    f.write_text("package main\n\ntype Foo struct {\n    Bar int\n}\n\nfunc (f *Foo) Hello() {\n    println(f.Bar)\n}\n\nfunc main() {\n    f := Foo{}\n    f.Hello()\n}\n")
    
    # Test function with braces
    content = extract_fallback_content(f, 7)
    assert content == "func (f *Foo) Hello() {\n    println(f.Bar)\n}"
    
    # Test simple field without braces
    content = extract_fallback_content(f, 4)
    # It should extract at most 5 lines
    assert content == "    Bar int\n}\n\nfunc (f *Foo) Hello() {\n    println(f.Bar)"

def test_is_type_like_symbol():
    assert is_type_like_symbol({"symbol_kind": "class"}) is True
    assert is_type_like_symbol({"symbol_kind": "struct"}) is True
    assert is_type_like_symbol({"symbol_kind": "interface"}) is True
    assert is_type_like_symbol({"symbol_kind": "type"}) is True
    assert is_type_like_symbol({"symbol_kind": "function"}) is False
    assert is_type_like_symbol({"symbol_kind": "method"}) is False

def test_find_smallest_enclosing():
    nodes = [
        {
            "name": "MyClass",
            "symbol_kind": "class",
            "line": 10,
            "end_line": 30,
            "children": [
                {
                    "name": "my_method",
                    "symbol_kind": "method",
                    "line": 15,
                    "end_line": 25,
                    "children": []
                }
            ]
        },
        {
            "name": "my_func",
            "symbol_kind": "function",
            "line": 40,
            "end_line": 50,
            "children": []
        }
    ]

    # Inside method
    best = find_smallest_enclosing(nodes, 20)
    assert best is not None
    assert best["name"] == "my_method"

    # Inside class but outside method
    best = find_smallest_enclosing(nodes, 28)
    assert best is not None
    assert best["name"] == "MyClass"

    # Inside function
    best = find_smallest_enclosing(nodes, 45)
    assert best is not None
    assert best["name"] == "my_func"

    # Outside
    best = find_smallest_enclosing(nodes, 5)
    assert best is None

def test_extract_node_content(tmp_path: Path):
    f = tmp_path / "test.py"
    f.write_text("line1\nline2\nline3\nline4\nline5\n")
    
    content = extract_node_content(f, 2, 4)
    assert content == "line2\nline3\nline4"
    
    # Out of bounds
    assert extract_node_content(f, 0, 4) is None
    assert extract_node_content(f, 2, 10) is None
