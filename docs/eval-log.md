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
