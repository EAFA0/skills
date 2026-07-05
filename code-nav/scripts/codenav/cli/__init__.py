"""CLI package — re-exports from main for backward compatibility."""

from codenav.cli.main import build_parser, main  # noqa: F401
from codenav.cli.commands import handle_doctor as doctor, handle_version as print_version  # noqa: F401
