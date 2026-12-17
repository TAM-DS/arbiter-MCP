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
Arbiter ships no prices. Use ``--compare-refs`` to write a separate comparison
using current checks, leaving the historical reports intact.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from arbiter import gate  # noqa: E402
from arbiter.classify import HIGH, classify  # noqa: E402
from arbiter.inputs import MAX_BYTES  # noqa: E402
from arbiter.savings import (  # noqa: E402
    estimate_tokens,
    handoff_tokens,
    load_rates,
    net_frontier_cost,
)
from arbiter.validate import validate  # noqa: E402

LARGE_PAYLOAD = 1_000  # tokens; a threshold for reporting only, not a routing rule


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("run", type=Path, help="a results/live_*.json file")
    ap.add_argument("--config", type=Path, help="arbiter.toml with your current rates")
    ap.add_argument(
        "--compare-refs",
        action="store_true",
        help="compare inline and named inputs on saved outputs, without a model",
    )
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

    if args.compare_refs:
        # Select by size and policy before looking at outcomes. A rejected call pays too.
        refs = {
            t["id"]: t["id"]
            for t in tasks.values()
            if LARGE_PAYLOAD <= estimate_tokens(t["payload"])
            and len(t["payload"].encode()) <= MAX_BYTES
            and not gate.scan(t["payload"])
        }
        comparison = {
            "source": args.run.name,
            "method": "Saved responses only. Hold previous rejections with the host. "
            "Estimate task and payload or reference at four characters/token. "
            "Exclude previews, setup, tool envelope, review, retries and energy.",
            "reference_min_tokens": LARGE_PAYLOAD,
            "reference_ids": sorted(refs),
            "rates": None if rates is None else rates.__dict__,
            "recorded_inline": totals(rows),
        }
        newly_held = []
        current_inline, current_refs = [], []
        for row, run in zip(rows, live["runs"], strict=True):
            t = tasks[row["id"]]
            output = run["output"]
            # The historical run did not retain drafts rejected at the time.
            if row["decision"] == "local":
                cls = classify(t["task"], t["payload"], t["kind"])
                check = validate(cls.effective_kind, output, t["payload"])
                if cls.level == HIGH or not check.ok or gate.scan(check.output):
                    newly_held.append(row["id"])
            avoided = 0 if row["id"] in newly_held else row["output_tokens_avoided"]
            for dest, ref in ((current_inline, None), (current_refs, refs.get(row["id"]))):
                handoff = handoff_tokens(t["task"], t["payload"], payload_ref=ref)
                dest.append(
                    {
                        "decision": "host" if row["id"] in newly_held else row["decision"],
                        "output_tokens_avoided": avoided,
                        "handoff_tokens": handoff,
                        "net_output_tokens": avoided - handoff,
                        "est_net_cost": net_frontier_cost(avoided, handoff, rates),
                    }
                )
        comparison["newly_held"] = newly_held
        comparison["current_checks_inline"] = totals(current_inline)
        comparison["current_checks_refs"] = totals(current_refs)
        out_path = ROOT / "results" / f"comparison_{args.run.name.removeprefix('live_')}"
        out_path.write_text(json.dumps(comparison, indent=2) + "\n")
        print(out_path.relative_to(ROOT))
        for name in ("recorded_inline", "current_checks_inline", "current_checks_refs"):
            print(name, comparison[name])
        return 0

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
