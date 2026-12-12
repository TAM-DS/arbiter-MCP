"""Run the labeled subtasks through a real local model. Needs Ollama on this machine.

    ollama pull qwen2.5-coder:7b
    python scripts/live_eval.py --model qwen2.5-coder:7b --tag run3

Writes results/live_<model>.json. HIGH subtasks are skipped: Arbiter keeps them with
the host and never sends them to the local model. Validation is static (syntax and
structure); it says the output is well formed, not that it is correct. Read a sample.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from arbiter.executor import OllamaExecutor  # noqa: E402
from arbiter.ledger import Ledger  # noqa: E402
from arbiter.router import route  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen2.5-coder:7b")
    ap.add_argument("--tag", default="", help="suffix for the results file, e.g. run3")
    args = ap.parse_args()
    rows = [json.loads(line) for line in (ROOT / "eval" / "subtasks.jsonl").open()]
    ex = OllamaExecutor(model=args.model)
    ledger = Ledger(Path(tempfile.mkdtemp()) / "live.jsonl")
    runs = []
    for r in rows:
        res = route(r["task"], r["payload"], r["kind"], executor=ex, ledger=ledger)
        runs.append(
            {
                "id": r["id"],
                "level": res["complexity"]["level"],
                "decision": res["decision"],
                "reason": res.get("reason"),
                "seconds": res.get("local_seconds"),
                "output": res["output"],
            }
        )
        print(f"{r['id']}: {res['decision']:5} {res.get('reason')}")
    tried = [x for x in runs if x["seconds"] is not None]
    local = [x for x in runs if x["decision"] == "local"]
    summary = {
        "model": args.model,
        "subtasks": len(runs),
        "sent_to_local_model": len(tried),
        "passed_validation": len(local),
        "pass_rate": round(len(local) / len(tried), 3) if tried else None,
        "median_seconds": statistics.median(x["seconds"] for x in tried) if tried else None,
        "ledger_verified": ledger.verify()[0],
        "runs": runs,
    }
    name = args.model.replace(":", "_").replace("/", "_")
    out = ROOT / "results" / f"live_{name}{'_' + args.tag if args.tag else ''}.json"
    out.write_text(json.dumps(summary, indent=2) + "\n")
    print(f"\n{len(local)}/{len(tried)} local outputs passed validation -> {out.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
