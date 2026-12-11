"""Command line: run the server, preview a decision, read the ledger."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import gate
from .classify import KINDS, classify
from .ledger import Ledger


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="arbiter")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("serve", help="run the MCP server on stdio")
    c = sub.add_parser("classify", help="preview a routing decision")
    c.add_argument("task")
    c.add_argument("--payload-file", type=Path)
    c.add_argument("--kind", choices=sorted(KINDS))
    sub.add_parser("report", help="ledger totals")
    sub.add_parser("verify", help="verify the ledger hash chain")
    args = parser.parse_args(argv)

    if args.cmd == "serve":
        from .server import main as serve

        serve()
        return 0
    if args.cmd == "classify":
        payload = args.payload_file.read_text() if args.payload_file else ""
        findings = gate.scan(f"{args.task}\n{payload}")
        out = {
            "complexity": classify(args.task, payload, args.kind).to_dict(),
            "sensitivity": gate.sensitivity(findings),
            "findings": [f.to_dict() for f in findings],
        }
        print(json.dumps(out, indent=2))
        return 0
    if args.cmd == "report":
        print(json.dumps(Ledger().summary(), indent=2))
        return 0
    ok, detail = Ledger().verify()
    print(detail)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
