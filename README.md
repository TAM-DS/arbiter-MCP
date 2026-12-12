# Arbiter-MCP

**Spend frontier tokens on hard problems, not on boilerplate.**

Python MCP server · optional Rust policy gate (PyO3) · local models via Ollama · $0 API spend

Arbiter is an MCP server for coding agents such as Claude Code. When the agent has a routine subtask (unit tests, docstrings, type hints, a rename, a commit message), it can hand it to Arbiter. Arbiter decides whether a free model running on your own machine can do the job. If it can, and the output passes validation, the agent gets the result at $0 API spend. If not, Arbiter says so and the agent does the work itself.

Arbiter never calls a paid API. The worst any of its decisions can do is leave the host agent to do the work it would have done anyway, plus the tokens it spent handing the subtask off. That handoff is real, and [it decides whether Arbiter saves anything](#does-it-save-money-net-of-the-handoff).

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

Arbiter proposes a route. Validation decides whether local output is good enough. The host agent and its user decide what happens.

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

### Live runs on a laptop: `qwen2.5-coder:7b`, MacBook Air M5

28 of the 40 subtasks go to the local model; the 12 HIGH ones stay with the host. Median local time is **about 2 seconds**, at $0 API spend.

| | Run 1 recorded | Run 1 re-scored with new checks | Run 2 (new checks + prompt) |
| --- | --- | --- | --- |
| Local outputs passing validation | 28/28 | 21/28 | **23/28** |
| Rejections that were justified | n/a | 7/7 | **5/5** |
| Problems that still passed (hand review) | 8 | 2 | **3** |

**Run 1's 28/28 was hollow.** Most outputs got only a "not empty" check. A hand review found unit tests that tested a pasted copy of the function, "add type hints" that changed a signature, "add docstrings" that dropped most of a file, and outputs that repeated a secret. Four static checks were built from those failures ([`docs/eval-log.md`](docs/eval-log.md)).

**Run 2** used those checks plus a unit-test prompt that asks the model to import the code. All five rejections were real problems. Three problems still passed:
- **A unit test with a wrong expected value** (`== 40` where the answer is 35). It parses, defines tests and imports the code, so no static check can see it. Only running the tests would catch it, and Arbiter deliberately never runs model output. That's the boundary of static validation, so treat local test output as a draft to run, not a result to trust.
- A password repeated unquoted in YAML: a known gate gap.
- The known routing miss: a judgment question with no trigger word.

Results files: [run 1](results/live_qwen2.5-coder_7b_run1.json) · [run 2](results/live_qwen2.5-coder_7b_run2.json).

### Does it save money? Net of the handoff

"$0 API spend" is true of the local model. It isn't the whole bill. To use Arbiter, the host agent writes the task and payload into the tool call, and those are **frontier output tokens**, the expensive kind. Then it reads the result back as input. So the honest question is: did the output the host didn't have to write outweigh what it cost to hand the work off?

Counted on live run 2 with the same 4-characters-per-token estimate Arbiter uses ([`scripts/savings_estimate.py`](scripts/savings_estimate.py), [`results/savings_qwen2.5-coder_7b_run2.json`](results/savings_qwen2.5-coder_7b_run2.json)):

| Live run 2 | Subtasks | Output tokens the host didn't write | Handoff tokens | Net |
| --- | --- | --- | --- | --- |
| Local passes, payload under 1,000 tokens | 22 | 1,731 | 457 | **+1,274** |
| Local pass, ~5,000-token payload (`t31`) | 1 | 160 | 5,085 | **−4,925** |
| Kept with host or rejected (handoff still paid) | 17 | 0 | 5,438 | **−5,438** |
| All 40 | 40 | 1,891 | 10,980 | **−9,089** |

**What this says:**
- **Arbiter pays off when the input is short and the output is long**: unit tests for a small function, scaffolding, regex, SQL. 13 of the 23 local passes saved tokens net.
- **A large payload sinks it.** Unit tests for a 5,000-token file cost the host about 5,000 tokens to send and saved 160. The 700-function docstring task (`t32`, rejected) cost about as much to send and saved nothing.
- **Every call pays its handoff, even when the host keeps the work.** In real use the host decides what to send, so this eval, which sends all 40 subtasks, is a worst case for that row.
- **The volumes here are tiny.** +1,274 net output tokens is cents at any current frontier price. The point of the table is the shape of the result, not the dollar figure.

That's why `savings_report` now reports savings both ways: gross, and net of the handoff on every call. The fix the numbers point to is on the [roadmap](#roadmap): let the host pass a file path instead of the file's contents.

## Why Rust, and exactly where

Arbiter is Python, apart from one component that has a real reason to be Rust: the policy gate. Every payload passes through it, so its worst case matters more than its average.

**The reason is a guarantee, not speed.** Python's `re` module backtracks. Some patterns with nested repetition take exponential time on a hostile input, a failure mode called ReDoS. Rust's `regex` crate is built on finite automata and guarantees time linear in the input for every pattern. It doesn't support lookaround, which is part of how it keeps that promise, so the two Python rules that use lookahead are written in Rust as a match plus a check.

Measured on this machine ([`scripts/bench_gate.py`](scripts/bench_gate.py), [`results/bench_gate.json`](results/bench_gate.json)):

| Worst case: `^(a+)+$` on `aaa…a!` | Python `re` | Rust `regex` |
| --- | --- | --- |
| 19 characters | 8 ms | 0.06 ms |
| 23 characters | 126 ms | 0.07 ms |
| 25 characters | 512 ms | 0.09 ms |

Python's time quadruples with every two characters. Rust's barely moves. To be fair: **none of Arbiter's built-in rules has this shape.** The guarantee matters once rules become configurable, because then someone else writes the patterns.

| Speed: same rules, identical findings | Python | Rust |
| --- | --- | --- |
| 4 KB payload | 0.31 ms | 0.02 ms (~14×) |
| 100 KB payload | 7.9 ms | 0.58 ms (~14×) |
| 1 MB payload | 81 ms | 5.7 ms (~14×) |

Also to be fair: when a subtask goes to the local model, generation takes seconds, so a few hundred microseconds saved in the gate makes no visible difference. The speedup counts for `classify_subtask` previews and for very large payloads, not for routed calls.

**How it fits together:**
- **One rule set, two engines.** `gate.py` is the reference. `gate-rs/` is a PyO3 extension that Python imports directly, the same pattern pydantic-core and Hugging Face tokenizers use. No subprocess, no IPC.
- **Parity is tested, not assumed.** `tests/test_gate_parity.py` requires identical findings on the 40 eval payloads plus 500 fuzzed strings that mix secrets, Unicode and every line separator Python recognizes. (Rust had to reimplement Python's `splitlines()` to keep line numbers identical.)
- **It releases the GIL while scanning**, so other Python threads keep running during a large scan.
- **It's optional.** Without the extension, Arbiter runs on the Python engine. `ARBITER_GATE=rust|python|auto` chooses explicitly, and CI runs the whole suite on both.

Known limitation, shared by both engines: the card-number rule allows spaces and dashes between digits, so a run of SSN-like numbers on one line can, rarely, form a Luhn-valid number and be flagged as a card. That errs toward flagging.

## The three tools

| Tool | What it does | Writes |
| --- | --- | --- |
| `route_subtask` | Gate, classify, try the local model, validate, return `local` with output or `host` with a reason | One receipt |
| `classify_subtask` | Preview the decision and the gate's findings without running anything | Nothing |
| `savings_report` | Totals: routed locally, kept with host, local tokens, handoff tokens, cost avoided gross and net of the handoff, whether the ledger verifies | Nothing |

## Design decisions

- **Explainable rules, not a learned router.** Every decision returns its reasons ("task mentions root cause", "payload ~7,000 tokens exceeds 6,000"), so a person can disagree with a rule rather than argue with a score.
- **Validation is static.** Code is parsed with `ast`, never run. Unit tests must define `test_` functions and must import the code under test rather than copy it. Docstring, comment, type-hint and formatting edits must preserve behavior: the output's syntax tree, ignoring docstrings and annotations, must match the input's. Local output also passes back through the gate. These checks catch structural damage; they don't prove an answer is correct.
- **Local means local.** The executor refuses any host that isn't a loopback address, so a misconfigured URL can't send a payload off the machine.
- **The gate flags; it doesn't pretend.** The host agent has already seen the payload. The gate labels sensitive content, adds a "do not forward" advisory and keeps matched text out of every receipt. That is what will matter once a remote tier exists.
- **No default prices.** Rates change, and a default would quietly go stale. Savings stay `null` until you put your provider's current published rates in `arbiter.toml` (see [`arbiter.example.toml`](arbiter.example.toml)). Token counts are always reported.
- **Savings are counted net, not just gross.** Every receipt records the handoff tokens the host spent calling Arbiter, including calls that end with `host`. A saving that ignores what it cost to get it isn't a saving.
- **Receipts are tamper-evident.** Each ledger line carries the hash of the line before it. Payloads are stored only as SHA-256 digests.

## What is and is not tested

| Claim | Evidence |
| --- | --- |
| Exactly three tools; preview and report are read-only | `tests/test_invariants.py` |
| No `eval`/`exec`, no subprocess, no paid-API client anywhere in `src/` | `tests/test_invariants.py` (AST scan) |
| Each gate rule fires; findings never contain the secret | `tests/test_gate.py` |
| Rust and Python gates return identical findings (540 inputs) | `tests/test_gate_parity.py` |
| Rust gate: lookahead replacements, Luhn, masking, `splitlines` parity | `cargo test` (5 tests) |
| Rust gate holds linear time on a ReDoS pattern; Python does not | `scripts/bench_gate.py` (measured, not asserted) |
| HIGH work never reaches the local model | `tests/test_router.py` |
| Invalid output, missing tests, or no local model all fall back to `host` | `tests/test_router.py` |
| Tests that copy the code, edits that change behavior, and outputs that leak a secret all fall back to `host` | `tests/test_validate_checks.py` |
| The new checks catch the failures from live run 1 | `scripts/rescore_live.py`: 21/28, 6 of 8 caught |
| Live run 2 with the new checks | 23/28; 5 of 5 rejections justified; 3 problems passed ([`docs/eval-log.md`](docs/eval-log.md)) |
| Receipts never store the payload or a matched secret | `tests/test_router.py` |
| Every call records its handoff; net savings charge it, and a host decision is a net cost | `tests/test_router.py`, `tests/test_savings.py`, `tests/test_ledger.py` |
| Editing or deleting a ledger entry is detected | `tests/test_ledger.py` |
| Remote executor hosts are refused | `tests/test_validate_executor.py` |
| Validation does not execute code | `tests/test_validate_executor.py` |
| Works end to end over MCP stdio | Run by hand with the MCP Python client. **No automated test yet.** |
| Local-model output quality | Two live runs, every output hand-reviewed. **Not in CI**: it needs a local model. |

80 Python tests and 5 Rust tests, all offline. CI runs the Python suite on 3.11–3.13. A separate job builds the Rust gate, runs `cargo fmt`, `clippy -D warnings` and `cargo test`, then reruns the full Python suite on the Rust engine with parity required.

## Quick start

```bash
# 1. A local model
ollama pull qwen2.5-coder:7b

# 2. Arbiter
pip install -e ".[dev]"
pytest -q
python scripts/run_eval.py
python scripts/savings_estimate.py results/live_qwen2.5-coder_7b_run2.json

# Optional: the Rust gate (needs a Rust toolchain)
pip install ./gate-rs
python scripts/bench_gate.py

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

- **Pass a file path instead of the file's contents.** The handoff numbers above show inline payloads are where the savings go. A path costs the host a few tokens; Arbiter would read the file locally, read-only.
- Tell the host up front when a payload would cost more to send than the work is worth, using `classify_subtask` before any tokens are spent on the full call.
- `qwen2.5-coder:14b` on the same 40 subtasks, for a cost-versus-quality comparison.
- An opt-in, sandboxed way for the *user* to run generated tests, outside Arbiter, to catch wrong assertions.
- Catch unquoted secrets (`password: value`) in both gate engines.
- Stronger validation for MEDIUM text tasks, which today only checks that the output isn't empty.
- Configurable gate rules (TOML). Rust's linear-time engine is what makes user-written patterns safe to accept.

## Built with

Built with Claude Code. Part of a series of governed AI reference builds: [FirstSync](https://github.com/TAM-DS/firstsync), [BingeBook](https://github.com/TAM-DS/bingebook), [DeadBolt](https://github.com/TAM-DS/deadbolt).

Apache 2.0 · Tracy Anne Griffin Manning
