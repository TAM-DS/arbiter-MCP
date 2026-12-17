# Would you delegate this task?

Three decisions from Arbiter-MCP. Open each answer to see how the router works. This walkthrough uses recorded examples and requires no installation.

## 1. You need a short test for a large file

The file contains 20,300 characters. A coding agent can paste it into a request or refer to a snapshot its operator has shared as `t31`. The recorded draft is about 160 tokens long.

<details>
<summary><strong>Which option uses fewer host output tokens?</strong></summary>

| Estimated tokens | Paste the file | Send the name |
| --- | ---: | ---: |
| Task | 10 | 10 |
| File or reference | 5,075 | 1 |
| Total handoff | 5,085 | 11 |
| Draft output avoided if usable | 160 | 160 |
| **Net** | **−4,925** | **+149** |

The same file still goes to the local model. Sending the name saves the host from writing the file into the tool call. If the agent must spend substantial time correcting the draft, the small gain can disappear.

[Inspect the full comparison](../results/comparison_qwen2.5-coder_7b_run2.json)

</details>

## 2. The generated tests look convincing

The draft defines a copy of the function and tests that copy. The file parses as Python.

<details>
<summary><strong>Would you accept it?</strong></summary>

**Return it to the host.** A test can keep passing against the copied function after the real one breaks. Arbiter compares the top-level definitions in the source and draft. It withholds the draft when those names overlap.

There is still a limit. In a recorded run a test imported the function correctly but expected 40 when the answer was 35. A static check missed that error. Review and run generated tests in your own development environment before trusting them.

[Inspect the validator](../src/arbiter/validate.py) · [Read the original review](eval-log.md)

</details>

## 3. A routine conversion repeats a password

The draft converted the example configuration to YAML and repeated a credential without quotes. An earlier check missed it.

<details>
<summary><strong>What does the host see now?</strong></summary>

**A reason to take over.** The output gate flags the assignment and withholds the response. The ledger records the rule and outcome. The original file and generated value stay out of the receipt. The Python and Rust tests cover this case.

The same fallback applies if the local model stops responding. A high-complexity design task stays with the host before any model call.

[See the five demo cases](demo-output.txt) · [Inspect the end-to-end MCP test](../tests/test_mcp_stdio.py)

</details>

## Build for the 1%

Counting only successful calls hides the cost of failed handoffs. Across 40 recorded tasks the updated checks kept 19 with the host. One of those was the other large file. Using a short name reduced the cost of that rejected call, too.

The replay estimates **+771 net host output tokens** across all 40 tasks with two shared names. This estimate uses four characters per token and assumes accepted drafts replace equivalent host output. It excludes the cost of setup, tool framing, preview calls, review and retries. It does not measure realized dollar savings.

[Run the offline demo](../README.md#run-the-offline-demo) · [Review the calculations](../README.md#what-changed-with-shared-inputs) · [Check GitHub Actions](https://github.com/TAM-DS/arbiter-MCP/actions/workflows/ci.yml)
