"""Deterministic examples using production routing, validation and receipt code."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .executor import ExecutorUnavailable, Generation
from .ledger import Ledger
from .router import route
from .savings import handoff_tokens


class _Fixture:
    model = "simulated-local"

    def __init__(self, text: str | None):
        self.text = text
        self.calls = 0

    def generate(self, prompt: str) -> Generation:
        self.calls += 1
        if self.text is None:
            raise ExecutorUnavailable("simulated local model unavailable")
        return Generation(self.text, self.model, None, 0.0)


def demo(as_json: bool = False) -> int:
    task = "Write unit tests for total()"
    source = "def total(items):\n    return sum(items)\n"
    draft = "from shop import total\n\ndef test_empty():\n    assert total([]) == 0\n"
    cases = [
        ("Test draft", task, draft, "accepted", 1),
        ("System design", "Design a distributed order service", None, "high_complexity", 0),
        ("Copied function", task, source + draft, "validation_failed", 1),
        (
            "Sensitive output",
            "Convert this config to YAML",
            "password: synthetic123",
            "sensitive_output",
            1,
        ),
        ("Missing model", task, None, "model_unavailable", 1),
    ]
    checks = []
    with TemporaryDirectory(prefix="arbiter-demo-") as directory:
        ledger = Ledger(Path(directory) / "receipts.jsonl")
        for name, request, text, reason, calls in cases:
            model = _Fixture(text)
            result = route(request, source, executor=model, ledger=ledger)
            expected = "local" if reason == "accepted" else "host"
            ok = (
                result["decision"] == expected
                and model.calls == calls
                and ledger.entries()[-1]["reason"] == reason
                and (result["output"] is not None) == (expected == "local")
            )
            checks.append(
                {
                    "case": name,
                    "decision": result["decision"],
                    "reason": result["reason"],
                    "passed": ok,
                }
            )
        summary = ledger.summary()

    # Compare equivalent calls. Only a short reference crosses the tool boundary.
    module = source + "".join(f"\ndef item_{n}():\n    return {n}\n" for n in range(180))
    inline = route(task, module, executor=_Fixture(draft), ledger=None)
    ref = route(
        task, payload_ref="shop", shares={"shop": module}, executor=_Fixture(draft), ledger=None
    )
    comparison = {
        "inline_handoff": inline["handoff_tokens"],
        "reference_handoff": ref["handoff_tokens"],
        "accepted_output": ref["output_tokens"],
        "net_inline": inline["output_tokens"] - inline["handoff_tokens"],
        "net_reference": ref["output_tokens"] - ref["handoff_tokens"],
    }
    passed = (
        all(row["passed"] for row in checks)
        and summary["receipts"] == len(cases)
        and summary["ledger_verified"]
        and inline["decision"] == ref["decision"] == "local"
        and inline["output"] == ref["output"]
        and inline["input_tokens"] == ref["input_tokens"]
        and ref["handoff_tokens"] == handoff_tokens(task, "shop")
        and comparison["net_inline"] < 0 < comparison["net_reference"]
    )
    if as_json:
        print(
            json.dumps(
                {
                    "simulated": True,
                    "checks": checks,
                    "ledger": summary,
                    "comparison": comparison,
                    "passed": passed,
                },
                indent=2,
            )
        )
    else:
        print("Arbiter-MCP | Offline demo with simulated model responses")
        print("The host is your coding agent. Local drafts undergo static checks only.\n")
        for row in checks:
            status = "PASS" if row["passed"] else "FAIL"
            print(f"[{status}] {row['case']} -> {row['decision']}  ({row['reason']})")
        print(
            f"\nTemporary ledger | {summary['receipts']} receipts"
            f" | verified = {summary['ledger_verified']}"
        )
        print("\nSame module, same draft | estimated host output tokens")
        print(f"Draft length = {comparison['accepted_output']} tokens")
        for label, key in (("Paste the module", "inline"), ("Use its shared name", "reference")):
            print(
                f"{label} | handoff {comparison[key + '_handoff']:,}"
                f" | net {comparison['net_' + key]:+,}"
            )
        print("Net = draft length minus handoff. Tool overhead and review time are excluded.")
        print("\nPASS" if passed else "\nFAIL")
    return 0 if passed else 1
