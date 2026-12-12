"""Re-score a saved live run with the current validators. No model, no network.

    python scripts/rescore_live.py results/live_qwen2.5-coder_7b.json

Applies today's kind inference, validation and output gate to the outputs the local
model already produced. Use it to see what a validator change would have caught
before paying the time for a fresh live run. Writes nothing.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from arbiter import gate  # noqa: E402
from arbiter.classify import classify  # noqa: E402
from arbiter.validate import validate  # noqa: E402


def main() -> int:
    live = json.loads(Path(sys.argv[1]).read_text())
    tasks = {r["id"]: r for r in map(json.loads, (ROOT / "eval" / "subtasks.jsonl").open())}
    passed = 0
    tried = 0
    for run in live["runs"]:
        if run["output"] is None:
            continue
        tried += 1
        t = tasks[run["id"]]
        kind = classify(t["task"], t["payload"], t["kind"]).effective_kind
        check = validate(kind, run["output"], t["payload"])
        leaks = sorted({f.rule for f in gate.scan(check.output)})
        ok = check.ok and not leaks
        passed += ok
        status = "pass" if ok else "FAIL"
        why = f"output contains {', '.join(leaks)}" if check.ok and leaks else check.detail
        print(f"{run['id']}: {status}  [{kind or '-'}] {check.check}: {why}")
    print(
        f"\n{passed}/{tried} pass with current validators (was "
        f"{live['passed_validation']}/{live['sent_to_local_model']} when recorded)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
