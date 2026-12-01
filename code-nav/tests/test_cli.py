import argparse
from unittest.mock import patch

from codenav.cli import doctor, build_parser

def test_timeout_defaults():
    parser = build_parser()
    
    # Test definition-at
    args = parser.parse_args(["definition-at", "main.go:3:2"])
    assert args.timeout == 30.0
    
    # Test implementors-at
    args = parser.parse_args(["implementors-at", "main.go:3:2"])
    assert args.timeout == 30.0
    
    # Test search
    args = parser.parse_args(["search", "foo"])
    assert args.timeout == 30.0

def test_doctor(capsys):
    args = argparse.Namespace()
    
    with patch("codenav.cli.commands.shutil.which") as mock_which:
        # Mock some tools as available
        mock_which.side_effect = lambda cmd: "/usr/bin/" + cmd if cmd in ("rg", "gopls") else None
        
        # Patch print_output to just return the dict
        with patch("codenav.cli.commands.print_output") as mock_print_output:
            mock_print_output.side_effect = lambda data, args, code=0: (data.to_envelope() if hasattr(data, 'to_envelope') else data, code)
            
            res, code = doctor(args)
            assert code == 0
            assert res["ok"] is True
            assert res["action"] == "doctor"
            
            tools = {t["name"]: t["available"] for t in res["results"] if t["kind"] == "tool"}
            assert tools["rg"] is True
            assert tools["gopls"] is True
            
            # Since ast-grep is missing, there should be a warning
            assert any("ast-grep" in w for w in res["warnings"])
            assert any("Missing tools — install commands" in w for w in res["warnings"])
            assert any("uv tool install ast-grep-cli" in w for w in res["warnings"])
