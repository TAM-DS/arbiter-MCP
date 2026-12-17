"""Allow the installed package to run without relying on the shell PATH."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
