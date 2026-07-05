"""Allow `python -m codenav` to behave like the installed CLI."""

from codenav.cli.main import main


if __name__ == "__main__":
    raise SystemExit(main())
