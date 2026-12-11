# Arbiter-MCP

**Spend frontier tokens on hard problems, not on boilerplate.**

Arbiter is an MCP server for coding agents such as Claude Code. When the agent has a routine subtask (unit tests, docstrings, type hints, a rename, a commit message), it can hand it to Arbiter. Arbiter decides whether a free model running on your own machine can do the job. If it can, and the output passes validation, the agent gets the result at $0 API spend. If not, Arbiter says so and the agent does the work itself.

Arbiter never calls a paid API. The worst any of its decisions can do is leave the host agent to do the work it would have done anyway.

```
host agent ──route_subtask──▶ policy gate ──▶ classifier ──▶ HIGH? ──yes──▶ "host": do it yourself
                               secrets/PII     rules with     │
                               flagged         reasons        no
                                                              ▼
                                       local model (Ollama, loopback only)
                                                              ▼
                                       static validation ──fail──▶ "host", with the reason
                                                              │ pass
                                                              ▼
                                       "local": validated output + receipt
                                                              ▼
                                       hash-chained ledger (metadata only)
```

The model proposes a route. Validation decides whether local output is good enough. The host agent and its user decide what happens.

## Results

Offline evaluation on 40 hand-labeled subtasks, no model and no network ([`scripts/run_eval.py`](scripts/run_eval.py), [`results/eval.json`](results/eval.json)):

| Measure | Arbiter | Size-only baseline |
| --- | --- | --- |
| Complexity level correct | **92%** (37/40) | 40% (16/40) |
| Hard work sent too low | **3** | 22 |
| Gate recall on seeded secrets and PII | **1.0** (6/6) | n/a |
| Gate false positives on clean payloads | **0** (0/34) | n/a |

The first run found a real gate bug: JSON-style `"password": "..."` keys slipped past (recall 0.83). It's fixed, a test was added, and the change is logged in [`docs/eval-log.md`](docs/eval-log.md).

**What the misses mean.** One is a real weakness: "Choose the right partitioning strategy" contains no trigger word, so it falls to MEDIUM and gets a local attempt with weak validation. The other two are my own label errors. I left them in the score rather than relabel after seeing results. I also wrote both the rules and the labels, so this set measures whether the rules do what I intended, not how they hold up on someone else's tasks.

**Not yet measured:** how well a local model actually does these subtasks. [`scripts/live_eval.py`](scripts/live_eval.py) runs the same 40 subtasks through Ollama and records the validation pass rate and latency. It needs a local model, so it isn't run in CI.

## The three tools

| Tool | What it does | Writes |
| --- | --- | --- |
| `route_subtask` | Gate, classify, try the local model, validate, return `local` with output or `host` with a reason | One receipt |
| `classify_subtask` | Preview the decision and the gate's findings without running anything | Nothing |
| `savings_report` | Totals: routed locally, kept with host, local tokens, estimated cost avoided, whether the ledger verifies | Nothing |

## Design decisions

- **Explainable rules, not a learned router.** Every decision returns its reasons ("task mentions root cause", "payload ~7,000 tokens exceeds 6,000"), so a person can disagree with a rule rather than argue with a score.
- **Validation is static.** Code is parsed with `ast`; unit tests must contain `test_` functions. Arbiter never executes model output. Static checks show that output is well formed, not that it is correct.
- **Local means local.** The executor refuses any host that isn't a loopback address, so a misconfigured URL can't send a payload off the machine.
- **The gate flags; it doesn't pretend.** The host agent has already seen the payload. The gate labels sensitive content, adds a "do not forward" advisory and keeps matched text out of every receipt. That is what will matter once a remote tier exists.
- **No default prices.** Rates change, and a default would quietly go stale. Savings stay `null` until you put your provider's current published rates in `arbiter.toml` (see [`arbiter.example.toml`](arbiter.example.toml)). Token counts are always reported.
- **Receipts are tamper-evident.** Each ledger line carries the hash of the line before it. Payloads are stored only as SHA-256 digests.

## What is and is not tested

| Claim | Evidence |
| --- | --- |
| Exactly three tools; preview and report are read-only | `tests/test_invariants.py` |
| No `eval`/`exec`, no subprocess, no paid-API client anywhere in `src/` | `tests/test_invariants.py` (AST scan) |
| Each gate rule fires; findings never contain the secret | `tests/test_gate.py` |
| HIGH work never reaches the local model | `tests/test_router.py` |
| Invalid output, missing tests, or no local model all fall back to `host` | `tests/test_router.py` |
| Receipts never store the payload or a matched secret | `tests/test_router.py` |
| Editing or deleting a ledger entry is detected | `tests/test_ledger.py` |
| Remote executor hosts are refused | `tests/test_validate_executor.py` |
| Validation does not execute code | `tests/test_validate_executor.py` |
| Works end to end over MCP stdio | Run by hand with the MCP Python client. **No automated test yet.** |
| Local-model output quality | **Not measured yet.** Run `scripts/live_eval.py` with Ollama. |

57 tests, all offline. CI runs them on Python 3.11–3.13 and checks that `results/eval.json` matches a fresh run.

## Quick start

```bash
# 1. A local model
ollama pull qwen2.5-coder:7b

# 2. Arbiter
pip install -e ".[dev]"
pytest -q
python scripts/run_eval.py

# 3. Register with Claude Code
claude mcp add arbiter -- arbiter serve
```

Environment variables: `ARBITER_MODEL` (default `qwen2.5-coder:7b`), `ARBITER_OLLAMA_HOST` (default `http://localhost:11434`, loopback only), `ARBITER_LEDGER` (default `~/.arbiter/ledger.jsonl`), `ARBITER_CONFIG` (default `arbiter.toml`).

```bash
arbiter classify "write unit tests for total()" --kind unit_tests
arbiter report
arbiter verify
```

## Related work

Model routing isn't new. RouteLLM learns routers between a strong and a weak model, LiteLLM is a proxy across many providers, and OpenRouter can pick a model automatically. Arbiter is narrower. It runs as an MCP tool inside the agent, it keeps everything on your machine at $0, it applies a policy gate before routing, and it leaves an auditable receipt for every decision.

## Roadmap

- Run `live_eval.py` on `qwen2.5-coder:7b` and publish the pass rate, misses included.
- Stronger validation for MEDIUM text tasks, which today only checks that the output isn't empty.
- An optional small Rust policy gate, as a learning project, measured against the Python one.

## Built with

Built with Claude Code. Part of a series of governed AI reference builds: [FirstSync](https://github.com/TAM-DS/firstsync), [BingeBook](https://github.com/TAM-DS/bingebook), [DeadBolt](https://github.com/TAM-DS/deadbolt).

Apache 2.0 · Tracy Anne Griffin Manning
