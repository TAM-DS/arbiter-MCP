"""From a checkout or extracted ZIP, run the offline demo with just Python."""

import sys
from pathlib import Path

if __name__ == "__main__":
    if sys.version_info < (3, 11):  # noqa: UP036 - also run from an uninstalled checkout
        sys.exit("Arbiter needs Python 3.11 or newer. Try python3.12 demo.py")
    sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
    from arbiter.cli import main

    raise SystemExit(main(["demo", *sys.argv[1:]]))
