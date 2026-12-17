"""Command line for the offline demo, routing preview and local MCP server."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .classify import KINDS, preview
from .inputs import load_shares
from .ledger import Ledger


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="arbiter")
    sub = parser.add_subparsers(dest="cmd")
    d = sub.add_parser("demo", help="try five offline cases with simulated model responses")
    d.add_argument("--json", action="store_true", help="print machine-readable results")
    s = sub.add_parser("serve", help="run the MCP server on stdio")
    s.add_argument(
        "--share",
        metavar="NAME=FILE",
        action="append",
        default=[],
        help="opt in to a read-only UTF-8 snapshot at startup (repeatable)",
    )
    c = sub.add_parser("classify", help="preview a decision and estimate handoff tokens")
    c.add_argument("task")
    group = c.add_mutually_exclusive_group()
    group.add_argument("--payload-file", type=Path)
    group.add_argument("--payload-chars", type=int, help="estimate from length alone")
    c.add_argument("--expected-output-tokens", type=int)
    c.add_argument("--kind", choices=sorted(KINDS))
    sub.add_parser("report", help="ledger totals")
    sub.add_parser("verify", help="verify the ledger hash chain")
    args = parser.parse_args(argv)

    if args.cmd is None:
        parser.print_help()
        return 0
    if args.cmd == "demo":
        from .demo import demo

        return demo(args.json)
    if args.cmd == "serve":
        from .server import main as serve

        try:
            shares = load_shares(args.share)
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
        serve(shares)
        return 0
    if args.cmd == "classify":
        try:
            payload = args.payload_file.read_text(encoding="utf-8") if args.payload_file else ""
            out = preview(
                args.task,
                payload,
                args.kind,
                payload_chars=args.payload_chars,
                expected_output_tokens=args.expected_output_tokens,
            )
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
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
