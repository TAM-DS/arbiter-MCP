# Arbiter-MCP

[![CI](https://github.com/TAM-DS/arbiter-MCP/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/TAM-DS/arbiter-MCP/actions/workflows/ci.yml)

**When does a free local model cost more than doing the work yourself?**

In one recorded example, pasting a module into a tool call would cost an estimated 5,085 host output tokens for a 160-token test draft. Most of that request was the file itself. Arbiter can now pass a short name for a file you explicitly share, while the local model still gets the full source.

**[Try three decisions on GitHub](docs/walkthrough.md)** · [Run the offline demo](#run-the-offline-demo) · [Check the math](#what-changed-with-shared-inputs) · [Connect a model](#connect-a-local-model)

Arbiter is a Python Model Context Protocol (MCP) server. It helps a coding agent decide which routine tasks to send to a local model through Ollama. Design work stays with the host agent. If the model is missing or a draft fails validation, the host gets a reason and takes over. Arbiter records a receipt for each routing decision. An optional Rust extension runs the same policy rules as Python.

## Run the offline demo

[Download the ZIP](https://github.com/TAM-DS/arbiter-MCP/archive/refs/heads/main.zip), extract it and open a terminal in the folder containing `demo.py`. With Python 3.11 or newer, run this command on macOS or Linux.

```bash
python3 demo.py
```

On Windows, use `py -3 demo.py`. No package installation, model download, network connection or API key is needed after extraction. The demo uses **simulated model responses** with the real router, policy gate, static validators and a temporary ledger. It never touches your normal receipts.

| Example | Expected decision | Why |
| --- | --- | --- |
| A test draft imports the function | Local draft | Passes structural checks and still needs review |
| A distributed system design | Host | Requires judgment |
| Tests copy the original function | Host | They could pass even if the real code breaks |
| YAML output repeats a password | Host | The policy gate withholds the draft |
| The local model is unavailable | Host | The agent can continue without it |

Look for five passing cases, a verified ledger and a final `PASS`. [See the recorded terminal output](docs/demo-output.txt). Use `python3 demo.py --json` for machine-readable results.

## What changed with shared inputs

I replayed [40 saved results](results/live_qwen2.5-coder_7b_run2.json) using the same tasks and labels. I counted the handoff on **every** call, including rejected drafts. Two inputs were large enough to qualify for the comparison, one accepted and one rejected.

| Scenario | Local drafts accepted | Estimated output avoided | Handoff tokens | Net output tokens |
| --- | ---: | ---: | ---: | ---: |
| Original run, pasted files | 23 | 1,891 | 10,980 | −9,089 |
| Current checks, pasted files | 21 | 1,603 | 10,980 | −9,377 |
| Current checks, two shared names | 21 | 1,603 | 832 | **+771** |

**Both replay scenarios retained the same 21 drafts.** Replacing two 20,300-character payloads with `t31` and `t32` reduced the estimated handoff by 10,148 tokens. The other 38 calls stayed inline. The comparison selects eligible inputs of at least 1,000 estimated tokens before looking at their outcomes. Sharing is always opt-in.

These are estimates from saved responses at four characters per token. Previously rejected drafts stayed with the host. There was no new generation. The estimate assumes an accepted draft replaces the same amount of host output. It excludes tool framing, setup, preview calls, review, retries, electricity and the host's input cost. A draft can pass static checks and still be wrong. **Actual dollar savings remain unverified.**

[Inspect the comparison](results/comparison_qwen2.5-coder_7b_run2.json) or reproduce it with Python alone.

```bash
python3 scripts/savings_estimate.py results/live_qwen2.5-coder_7b_run2.json --compare-refs
```

## How a decision works

```mermaid
flowchart TD
    A[Task and inline text or shared name] --> B[Resolve input and flag sensitive data]
    B --> C{High complexity?}
    C -->|Yes| H[Return to host]
    C -->|No| D[Try local model]
    D -->|Unavailable| H
    D -->|Draft| E{Static and policy checks pass?}
    E -->|No| H
    E -->|Yes| F[Return draft for review]
    H --> G[Record decision and token estimates]
    F --> G
```

## Results

Offline evaluation on 40 hand-labeled subtasks, without a model or network ([`scripts/run_eval.py`](scripts/run_eval.py), [`results/eval.json`](results/eval.json)):

| Measure | Arbiter | Size-only baseline |
| --- | --- | --- |
| Complexity level correct | **95%** (38/40) | 40% (16/40) |
| Tasks classified below their label | **2** | 22 |
| Gate recall on seeded secrets and PII | **1.0** (6/6) | n/a |
| Gate false positives on clean payloads | **0** (0/34) | n/a |

The first run found a real gate bug: JSON-style `"password": "..."` keys slipped past (recall 0.83). It's fixed, a test was added, and the change is logged in [`docs/eval-log.md`](docs/eval-log.md).

**How to interpret the score.** I wrote the rules and labels. After seeing a partitioning decision classified too low, I added a rule for partitioning and sharding strategy. Accuracy rose from 37 to 38 on these same 40 examples. The two remaining misses, `t31` and `t32`, were labeled MEDIUM despite falling below the size threshold. The original labels remain unchanged. This is an in-sample result.

### Earlier live runs on a MacBook Air M5 with `qwen2.5-coder:7b`

At the time of these runs, 28 of the 40 subtasks went to the local model and 12 stayed with the host. Median local time was about two seconds. These historical results predate the changes above.

| | Run 1 recorded | Run 1 re-scored with new checks | Run 2 (new checks + prompt) |
| --- | --- | --- | --- |
| Local outputs passing validation | 28/28 | 21/28 | **23/28** |
| Rejections that were justified | n/a | 7/7 | **5/5** |
| Problems that still passed (hand review) | 8 | 2 | **3** |

**Run 1's 28/28 was hollow.** Most outputs got only a "not empty" check. A hand review found unit tests that tested a pasted copy of the function, "add type hints" that changed a signature, "add docstrings" that dropped most of a file, and outputs that repeated a secret. Four static checks were built from those failures ([`docs/eval-log.md`](docs/eval-log.md)).

**Run 2** used those checks plus a unit-test prompt that asks the model to import the code. All five rejections were real problems. Three problems still passed.

- **A unit test with a wrong expected value** (`== 40` where the answer is 35). It parses, defines tests and imports the code, so no static check can see it. Only running the tests would catch it, and Arbiter deliberately never runs model output. That's the boundary of static validation, so treat local test output as a draft to run, not a result to trust.
- A password repeated unquoted in YAML. The current gate catches this example.
- A partitioning strategy question. The current rule keeps it with the host.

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

The original evaluation sent every task through the tool, including two large inputs. That exposed how easily one long request can erase the gains on many small tasks. The [updated comparison](#what-changed-with-shared-inputs) keeps all 40 calls and changes how those two inputs cross the tool boundary.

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
- **Validation is static.** Code is parsed with `ast`, never run. The unit-test check looks for functions starting with `test` and rejects duplicate top-level definitions. It cannot prove the test exercises the intended implementation. Docstring, comment, type-hint and formatting edits must preserve behavior: the output's syntax tree, ignoring docstrings and annotations, must match the input's. Local output also passes back through the gate. These checks catch structural damage; they don't prove an answer is correct.
- **Local means local.** The executor requires a loopback address, bypasses environment proxies and refuses redirects. Use a trusted local Ollama instance and local model.
- **The gate treats inputs and outputs separately.** Inline sensitive data carries an advisory and can still reach the local model. The snapshot loader rejects flagged files. Output findings prevent a draft from being returned.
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
| Rust gate: lookahead replacements, Luhn, masking, `splitlines` parity | `cargo test` (6 tests) |
| Rust gate holds linear time on a ReDoS pattern; Python does not | `scripts/bench_gate.py` (measured, not asserted) |
| HIGH work never reaches the local model | `tests/test_router.py` |
| Invalid output, missing tests, or no local model all fall back to `host` | `tests/test_router.py` |
| Tests that copy the code, edits that change behavior, and outputs that leak a secret all fall back to `host` | `tests/test_validate_checks.py` |
| Historical checks on live run 1 | [At the time](docs/eval-log.md), 21/28 passed and 6 of 8 problems were caught |
| Live run 2 with the new checks | 23/28; 5 of 5 rejections justified; 3 problems passed ([`docs/eval-log.md`](docs/eval-log.md)) |
| Receipts never store the payload or a matched secret | `tests/test_router.py` |
| Every call records its handoff; net savings charge it, and a host decision is a net cost | `tests/test_router.py`, `tests/test_savings.py`, `tests/test_ledger.py` |
| Editing an entry or deleting one in the middle breaks the chain | `tests/test_ledger.py` |
| Remote executor hosts are refused | `tests/test_validate_executor.py` |
| Validation does not execute code | `tests/test_validate_executor.py` |
| Works end to end over MCP stdio | [Automated MCP client and server test](tests/test_mcp_stdio.py) with a loopback Ollama fixture |
| Local-model output quality | Two live runs, every output hand-reviewed. **Not in CI**: it needs a local model. |

CI installs the package on Python 3.11–3.13, runs the offline demo, exercises all three MCP tools through a real client and checks the recorded comparison. A separate job builds the Rust extension, runs Rust tests and requires Python/Rust gate parity.

The hash chain detects inconsistent records. Detecting a removed suffix or an entirely replaced ledger would require a separately trusted copy of its last hash.

## Connect a local model

The offline demo above is the fastest way to review this project. To use the MCP server, open the extracted project directory. The following example uses Python 3.12 on macOS or Linux.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install .
python -m arbiter demo
python -m arbiter classify "Write unit tests for this handler module" --payload-chars 20300 --expected-output-tokens 160
```

If the shell cannot find `arbiter`, use `python -m arbiter` from the same environment. The preview above estimates an inline handoff of 5,085 tokens and a net loss of 4,925 tokens if the draft passes. It marks the unseen payload as unscanned. Use `--payload-file` instead of `--payload-chars` to inspect a local file and estimate the cost of pasting it.

For live generation, install and start Ollama locally, then pull the model. With Claude Code installed, run the registration command once. The absolute path keeps the server tied to your Python environment.

```bash
ollama pull qwen2.5-coder:7b
claude mcp add arbiter -- "$PWD/.venv/bin/python" -m arbiter serve
```

With another MCP client, configure the same Python executable and arguments `-m arbiter serve` over standard input and output. A server started directly in the terminal waits for a client. For an interactive terminal check, use `python -m arbiter demo`.

### Share a selected input

By default, MCP clients have no file lookup. To share a file, add `--share NAME=FILE` to the server arguments at startup. For example, this command shares only the included example configuration.

```bash
python -m arbiter serve --share sample="$PWD/arbiter.example.toml"
```

Tell the agent the name `sample`. It can then pass these arguments to `classify_subtask` or `route_subtask`.

```json
{"task": "Summarize this example configuration", "payload_ref": "sample"}
```

- The operator selects each file. The server reads it once before starting. Restart to refresh a snapshot. Each file must be regular UTF-8 text up to 64 KiB. The loader rejects symlinks, duplicate names and content flagged by the gate.
- A name is a lookup into those snapshots. The MCP request cannot specify a filesystem path. Use either `payload` or `payload_ref`. The classifier and local model see the full content either way.
- Share only files the connected client may see. A model can repeat file contents in its output, and pattern checks can miss sensitive material. Keep secrets out of shared inputs.
- For a size-only preview, pass `payload_chars` and optionally `expected_output_tokens` to `classify_subtask`. The estimate covers a future routing call. Preview calls write no receipts and may themselves cost host tokens.

### Receipts and configuration

```bash
python -m arbiter report
python -m arbiter verify
```

The ledger defaults to `~/.arbiter/ledger.jsonl`. Set `ARBITER_LEDGER` to change it. `ARBITER_MODEL` defaults to `qwen2.5-coder:7b` and `ARBITER_OLLAMA_HOST` to `http://localhost:11434`. Configure your own rates in `arbiter.toml` or set `ARBITER_CONFIG` to its path. Dollar estimates are null without rates. Reports count routing calls only.

### Development and optional Rust gate

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
ruff check .
python scripts/run_eval.py
python scripts/savings_estimate.py results/live_qwen2.5-coder_7b_run2.json --compare-refs
```

With a Rust toolchain, run `python -m pip install ./gate-rs` and `python scripts/bench_gate.py`. Keep the Python and Rust packages at the same version. Automatic mode falls back to Python when the extension is missing or outdated. `ARBITER_GATE=rust` requires a matching build.

## Related work

Model routing isn't new. RouteLLM learns routers between a strong and a weak model, LiteLLM is a proxy across many providers, and OpenRouter can pick a model automatically. Arbiter is narrower. It uses a local executor and records decisions and estimated handoff costs. The connected host agent may use a paid service.

## Roadmap

- `qwen2.5-coder:14b` on the same 40 subtasks, for a cost-versus-quality comparison.
- An opt-in, sandboxed way for the *user* to run generated tests, outside Arbiter, to catch wrong assertions.
- Stronger validation for MEDIUM text tasks, which today only checks that the output isn't empty.
- Configurable gate rules (TOML). Rust's linear-time engine is what makes user-written patterns safe to accept.

## Built with

Built with Claude Code. Part of a series of governed AI reference builds: [FirstSync](https://github.com/TAM-DS/firstsync), [BingeBook](https://github.com/TAM-DS/bingebook), [DeadBolt](https://github.com/TAM-DS/deadbolt).

Apache 2.0 · Tracy Anne Griffin Manning
