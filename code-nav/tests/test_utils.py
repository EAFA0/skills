from pathlib import Path
from codenav.utils import rel_path, envelope

def test_rel_path():
    root = Path("/a/b/c")
    path = Path("/a/b/c/d/e.txt")
    assert rel_path(path, root) == "d/e.txt"
    
    # Not relative
    path2 = Path("/x/y/z.txt")
    assert rel_path(path2, root) == "/x/y/z.txt"

def test_envelope():
    res = envelope("search", {"q": "test"}, [{"file": "a.txt"}])
    assert res["ok"] is True
    assert res["action"] == "search"
    assert res["query"] == {"q": "test"}
    assert len(res["results"]) == 1
    assert res["stats"]["returned"] == 1
    assert "error" not in res
    
    # Error case
    res2 = envelope("search", {}, [], ok=False, error={"code": "ERR"})
    assert res2["ok"] is False
    assert res2["error"]["code"] == "ERR"
