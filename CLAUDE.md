# Arbiter-MCP: instructions for Claude Code

Arbiter is an MCP server that routes routine subtasks to a free local model and keeps
hard ones with the host agent. Read `README.md` before changing behaviour.

## The invariant

**Arbiter proposes a route. Validation decides whether local output is good enough. The
host agent and its user decide what happens.**

- Exactly three tools, listed in `server.TOOL_NAMES`. `tests/test_invariants.py`
  enforces it. Never add a tool that writes files (other than the receipt ledger),
  executes code, calls a paid API or reaches beyond this machine.
- The executor talks only to loopback hosts. Do not relax `_is_loopback`.
- Validation is static. Never execute model output, not even in a sandbox, inside
  `src/`. `scripts/live_eval.py` does not execute it either.
- Receipts hold metadata only. Never write a payload, model output or matched secret
  to the ledger. Gate findings carry rule names and masked previews.
- No default prices. Savings stay `null` until the user sets current rates.
- Savings are reported net of the handoff (task + payload the host writes into the call)
  as well as gross. Never report a gross saving without the net beside it.
- Two gate engines, one rule set. `gate.py` (Python) is the reference; `gate-rs/`
  (Rust, via PyO3) must return identical findings. Change a rule in both, then run
  `tests/test_gate_parity.py`. Never ship a rule in one engine only.

## Evaluation rules

- `results/*.json` is written only by `scripts/run_eval.py`, `scripts/live_eval.py`,
  `scripts/bench_gate.py` and `scripts/savings_estimate.py`. Benchmarks are machine-dependent: report ratios.
- A label or rule change made after a run is logged in `docs/eval-log.md` with its
  reason. Misses stay in the score and get explained.

## Commands

```bash
pip install -e ".[dev]"
pytest -q                    # offline, no network, no model
ruff check .
python scripts/run_eval.py   # offline scoring
python scripts/live_eval.py  # needs Ollama running locally
python scripts/savings_estimate.py results/live_qwen2.5-coder_7b_run2.json  # net savings

# Rust gate (optional)
cd gate-rs && cargo fmt --check && cargo clippy --all-targets -- -D warnings && cargo test
pip install ./gate-rs
ARBITER_GATE=rust ARBITER_REQUIRE_NATIVE=1 pytest -q
python scripts/bench_gate.py
```
