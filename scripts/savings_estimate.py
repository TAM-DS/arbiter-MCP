"""Frontier tokens a saved live run avoided, gross and net of the handoff. No model, no network.

    python scripts/savings_estimate.py results/live_qwen2.5-coder_7b_run2.json
    python scripts/savings_estimate.py results/live_qwen2.5-coder_7b_run2.json --config arbiter.toml

For every subtask that passed validation, the host would otherwise have written the
output itself. To use Arbiter it instead writes the task and payload into the tool
call, then reads the output back. This script counts both sides with the same
4-characters-per-token estimate Arbiter uses, and splits local passes by payload size,
because that is what decides the result: a large payload costs the host as much to
send as the work would have cost to do.

Subtasks kept with the host, or rejected by validation, still cost their handoff and
are counted. Dollars appear only with ``--config`` pointing at your own current rates:
Arbiter ships no prices. Writes ``results/savings_<run file name>``.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from arbiter.classify import classify  # noqa: E402
from arbiter.savings import (  # noqa: E402
    estimate_tokens,
    handoff_tokens,
    load_rates,
    net_frontier_cost,
)

LARGE_PAYLOAD = 1_000  # tokens; a threshold for reporting only, not a routing rule


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("run", type=Path, help="a results/live_*.json file")
    ap.add_argument("--config", type=Path, help="arbiter.toml with your current rates")
    args = ap.parse_args()

    live = json.loads(args.run.read_text())
    rates = load_rates(args.config) if args.config else None
    tasks = {r["id"]: r for r in map(json.loads, (ROOT / "eval" / "subtasks.jsonl").open())}

    rows = []
    for run in live["runs"]:
        t = tasks[run["id"]]
        kind = classify(t["task"], t["payload"], t["kind"]).effective_kind
        handoff = handoff_tokens(t["task"], t["payload"])
        out = estimate_tokens(run["output"] or "") if run["decision"] == "local" else 0
        rows.append(
            {
                "id": run["id"],
                "decision": run["decision"],
                "kind": kind,
                "payload_tokens": estimate_tokens(t["payload"]),
                "handoff_tokens": handoff,
                "output_tokens_avoided": out,
                "net_output_tokens": out - handoff,
                "est_net_cost": net_frontier_cost(out, handoff, rates),
            }
        )

    def totals(sel: list[dict]) -> dict:
        priced = [r["est_net_cost"] for r in sel if r["est_net_cost"] is not None]
        return {
            "subtasks": len(sel),
            "local": sum(r["decision"] == "local" for r in sel),
            "output_tokens_avoided": sum(r["output_tokens_avoided"] for r in sel),
            "handoff_tokens": sum(r["handoff_tokens"] for r in sel),
            "net_output_tokens": sum(r["net_output_tokens"] for r in sel),
            "net_positive_local": sum(
                r["decision"] == "local" and r["net_output_tokens"] > 0 for r in sel
            ),
            "est_net_cost": round(sum(priced), 6) if priced else None,
        }

    local = [r for r in rows if r["decision"] == "local"]
    report = {
        "source": args.run.name,
        "model": live.get("model"),
        "token_estimate": "4 characters per token, same as Arbiter",
        "rates": None if rates is None else rates.__dict__,
        "all_subtasks": totals(rows),
        "local_only": totals(local),
        "large_payload_threshold_tokens": LARGE_PAYLOAD,
        "local_small_payload": totals([r for r in local if r["payload_tokens"] < LARGE_PAYLOAD]),
        "local_large_payload": totals([r for r in local if r["payload_tokens"] >= LARGE_PAYLOAD]),
        "kept_or_rejected": totals([r for r in rows if r["decision"] != "local"]),
        "rows": rows,
    }
    out_path = ROOT / "results" / f"savings_{args.run.name.removeprefix('live_')}"
    out_path.write_text(json.dumps(report, indent=2) + "\n")

    names = ("local_small_payload", "local_large_payload", "local_only", "kept_or_rejected")
    for name in (*names, "all_subtasks"):
        s = report[name]
        print(
            f"{name:22} n={s['subtasks']:>2}  avoided={s['output_tokens_avoided']:>5}  "
            f"handoff={s['handoff_tokens']:>5}  net={s['net_output_tokens']:>6}  "
            f"net-positive local={s['net_positive_local']}"
        )
    print(f"\nwrote {out_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
