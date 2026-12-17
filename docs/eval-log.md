# Evaluation log

Every change to the eval set, the rules or the gate after a run is recorded here with
its reason. Scores are reported as they came out.

## Run 1 (December 11, 2026): offline, 40 hand-labeled subtasks

- Complexity accuracy: Arbiter **92%** (37/40), size-only baseline **40%** (16/40).
- Under-routed (hard work sent too low): Arbiter 3, baseline 22.
- Gate: recall **0.83** (5/6), precision 1.0, 0 false positives.
- Gate miss: `t36`, a JSON config with `"password": "..."`. The secret-assignment rule
  expected `password =` or `password:` right after the word, so the closing quote of a
  JSON key broke the match.

## Change 1: the gate accepts a quote after the key name

Real bug, found by the eval. The rule now allows an optional `'` or `"` between the
key name and `:`/`=`. Test added: `test_json_style_secret_key`. No labels changed.

## Change 2: Ollama context window set explicitly

Not found by the offline eval, found while reading the executor. Ollama's default
context window is smaller than Arbiter's 6,000-token large-payload threshold, and it
truncates without an error. The executor now sends `num_ctx: 8192`.

## Run 2 (same day, after both changes)

- Complexity: unchanged, **92%** vs **40%**.
- Gate: recall **1.0** (6/6), precision 1.0, 0 false positives.

### The three complexity misses, kept in the score

- `t30` "Choose the right partitioning strategy for this table": expected HIGH, got
  MEDIUM. A real miss. Judgment-heavy work with no trigger word falls through to the
  MEDIUM default, which means a local attempt with weak (non-empty) validation. This is
  the router's main known weakness.
- `t31`, `t32`: expected MEDIUM, got LOW. My labels assumed these payloads crossed the
  large-payload threshold. They are about 4,900 tokens, under the 6,000 limit, so the
  rule did what it says. These are label errors on my side. I left them in the score
  rather than relabel after seeing results.

Caveat on all of the above: I wrote both the rules and the labels, so this set measures
whether the rules do what I intended, not how they hold up on someone else's tasks.

## Live run 1 (December 11, 2026): qwen2.5-coder:7b on a MacBook Air M5, 24 GB

Run by Tracy with `scripts/live_eval.py`. Saved as recorded in
[`results/live_qwen2.5-coder_7b_run1.json`](../results/live_qwen2.5-coder_7b_run1.json).

- 28 of 40 subtasks sent to the local model (12 HIGH kept with the host).
- **28/28 passed validation. That number was hollow.** 25 of the 28 got only the
  `non_empty` check, because code validation ran only when the host passed an explicit
  `kind`, and most eval tasks don't.
- Median local time 2.1 s; slowest 15.7 s (the ~4,900-token payload).

### Hand review of all 28 outputs (my judgment)

- **14 good as-is**: docstrings, comments, rename, formatting, YAML conversion,
  dataclass, checklist, short explanations.
- **6 usable with edits**: `t03` added an `Item` class that wasn't asked for; `t08`
  wrapped the code in setup instructions; `t12` regex requires a time, so a plain date
  fails; `t14` assumes MySQL; `t18` has placeholder names; `t38` is thin.
- **8 problems the validator missed**:
  - `t01`, `t31`, `t33`: the unit tests paste the function into the test file and test
    the copy, so the real code is never exercised.
  - `t32`: "add docstrings" returned 1 function where the input had 700.
  - `t34`: "add type hints" changed `notify()` to `notify(emails)` and dropped a line.
  - `t33`, `t35`: the output repeats a secret (an AWS key into a test file, an SSN into
    a summary).
  - `t36`: the YAML output repeats a password.
  - `t30`: the known routing miss; a generic textbook answer to a judgment question.

## Change 3: four static checks, built from the hand review

All static. None executes model output.

1. **Kind inferred from wording** (`classify.infer_kind`), used only to pick validation.
   It never changes the complexity level, so offline routing scores are unchanged.
2. **Behavior preserved** for docstring, comments, type_hints and format: the output's
   syntax tree, with docstrings, annotations and `typing` imports removed, must equal
   the input's.
3. **Tests import the code**: unit tests that redefine a function or class from the
   input fail.
4. **Output gate**: local output is scanned with the same gate; any finding sends the
   subtask back to the host. The unit-test prompt now also asks the model to import
   the code under test. That prompt change takes effect on the next live run.

## Re-score of live run 1 with the new checks

`python scripts/rescore_live.py results/live_qwen2.5-coder_7b_run1.json`, same outputs:

- **21/28 pass** (was 28/28).
- Caught 6 of the 8 problems: `t01`, `t31`, `t33` (copied code), `t32` (dropped code),
  `t34` (changed signature), `t35` (SSN in output).
- Also failed `t03` for adding a class. Strict, and I think correct: the task was to
  add hints, not code.
- **Still missed 2**:
  - `t30` is a routing miss, not a validation miss.
  - `t36` writes `password: s3cretpassw0rd` unquoted in YAML. The gate's
    secret-assignment rule requires a quoted value, so it doesn't see it. Known gap.

The re-score replays old outputs. The real number comes from a fresh live run, which
also picks up the new unit-test prompt.

## Live run 2 (same evening): new checks and the new unit-test prompt

Same model, same laptop. Saved as recorded in
[`results/live_qwen2.5-coder_7b_run2.json`](../results/live_qwen2.5-coder_7b_run2.json).

- **23/28 passed**; median local time 1.9 s.
- **All 5 rejections were justified**: `t03`, `t32`, `t34` changed the code
  (behavior_preserved); `t33` put the AWS key in a test file and `t35` put the SSN in a
  summary (output gate).
- **The prompt change worked.** `t01` and `t31` now import the code under test instead
  of pasting a copy, so they pass for the right reason.

### Hand review of the 23 passes (my judgment)

- **13 good as-is**: `t02`, `t04`, `t05`, `t06`, `t07`, `t10`, `t11`, `t13`, `t15`,
  `t16`, `t17`, `t39`, `t40`.
- **7 usable with edits**: `t09` and `t31` import from a placeholder module name the
  model could not know; `t08` wraps the code in setup steps; `t12` regex requires a
  time; `t14` assumes MySQL; `t18` has placeholder names; `t38` is thin.
- **3 problems that passed**:
  - **`t01` asserts a wrong value.** `total([Item(10, 2), Item(5, 3)]) == 40`; the right
    answer is 35. The test would fail when run. No static check can see this: it
    parses, defines tests and imports the code. Catching it means executing the tests,
    which Arbiter deliberately never does. This is the boundary of static validation.
  - `t36`: password repeated unquoted in YAML (known gate gap).
  - `t30`: the known routing miss.

### What the two runs say together

| | Run 1 recorded | Run 1 re-scored | Run 2 |
| --- | --- | --- | --- |
| Passed validation | 28/28 | 21/28 | **23/28** |
| Rejections that were justified | n/a | 7/7 | **5/5** |
| Problems that still passed (hand review) | 8 | 2 | **3** |

## Savings analysis (December 12, 2026): net of the handoff

`python scripts/savings_estimate.py results/live_qwen2.5-coder_7b_run2.json`. No model,
no network; it re-counts the recorded run with Arbiter's 4-characters-per-token estimate.

Until now, savings counted only the work the local model did. They ignored what the
host pays to use Arbiter: it writes the task and payload into the tool call (frontier
output tokens) and reads the result back. Counted both ways on run 2:

- 22 local passes with payloads under 1,000 tokens: 1,731 output tokens avoided, 457
  handoff tokens, **+1,274 net**. 13 of the 23 local passes were net-positive.
- `t31` (unit tests for a ~5,000-token file): 160 avoided, 5,085 handoff, **-4,925**.
- 17 subtasks kept with the host or rejected still paid 5,438 handoff tokens (most of it
  `t32`, the 700-function file).
- All 40: 1,891 avoided, 10,980 handoff, **-9,089 net**. The eval sends every subtask,
  so that last row is a worst case; in real use the host chooses what to send.

What changed because of it: receipts now record `handoff_tokens` and
`est_net_frontier_cost`, and `savings_report` reports net figures beside the gross
ones. No routing rule, label or validator changed, so every earlier score stands.
Next: accept a file path instead of inline contents (roadmap).


## December 17, 2026 · Named inputs and two policy changes

The original 40 labels and both recorded live runs remain unchanged.

- The earlier classifier sent `t30`, a partitioning decision, to a local model. Partitioning and sharding strategy now qualify as design work. The same 40 tasks scored 38 correct, up from 37. The two size-label disagreements remain in the score. This is a targeted regression check on a known set.
- The output gate missed the unquoted YAML credential in `t36`. Both gate engines now catch a single unquoted value of at least eight characters in this form. This rule is a pattern check with limited coverage.
- Of 23 previously accepted drafts in run 2, 22 passed the current validators. Current routing also keeps `t30` with the host, leaving 21 accepted in the replay. Original rejections remain with the host because their drafts were unavailable. One retained draft still asserts an incorrect expected value.

### Estimated handoff cost

The [comparison](../results/comparison_qwen2.5-coder_7b_run2.json) uses the original task text and saved responses. Input eligibility uses payload size and policy findings, independently of the routing outcome. The two qualifying payloads, `t31` and `t32`, are 20,300 characters each. The host can refer to each by its three-character ID if the operator has shared it.

| Same 40 tasks | Accepted | Estimated output avoided | Estimated handoff | Net output tokens |
| --- | ---: | ---: | ---: | ---: |
| Historical inline | 23 | 1,891 | 10,980 | −9,089 |
| Updated checks, inline | 21 | 1,603 | 10,980 | −9,377 |
| Updated checks, named inputs | 21 | 1,603 | 832 | +771 |

Net output tokens equal estimated draft length avoided minus the task and inline content or name sent in all 40 calls. The comparison excludes setup, keys, tool framing, previews, input costs, retries, review and power. It assumes unchanged local responses and gives each accepted draft full credit, even when a human would edit it. No new live generation or provider billing took place.

Reproduce with `python scripts/savings_estimate.py results/live_qwen2.5-coder_7b_run2.json --compare-refs`.
