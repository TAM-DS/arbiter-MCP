"""Arbiter's MCP server: three tools, stdio transport.

The tools route, classify and report. None of them writes files outside the receipt
ledger, executes model output, calls a paid API or reaches beyond this machine.
``tests/test_invariants.py`` holds the server to that list.
"""

from __future__ import annotations

import os
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from .classify import KINDS, preview
from .executor import DEFAULT_HOST, DEFAULT_MODEL, OllamaExecutor
from .inputs import resolve_payload
from .ledger import Ledger
from .router import route
from .savings import load_rates

TOOL_NAMES = ("route_subtask", "classify_subtask", "savings_report")

_shares: dict[str, str] = {}

mcp = MCPServer(
    "arbiter",
    instructions=(
        "Arbiter decides whether a subtask can be done by a free local model. Call "
        "classify_subtask to preview a decision, route_subtask to try it locally, and "
        "savings_report for totals. If route_subtask returns decision 'host', do the "
        "work yourself. Arbiter never calls a paid API."
    ),
)


def _executor() -> OllamaExecutor:
    return OllamaExecutor(
        model=os.environ.get("ARBITER_MODEL", DEFAULT_MODEL),
        host=os.environ.get("ARBITER_OLLAMA_HOST", DEFAULT_HOST),
    )


@mcp.tool(
    description=(
        "Try a routine subtask on a free local model. Returns decision 'local' with "
        "validated output, or decision 'host' with the reason the host agent should do "
        "it. Use for unit tests, docstrings, type hints, renames, formatting, commit "
        f"messages and similar. Optional kind: one of {', '.join(sorted(KINDS))}. "
        "Send payload inline OR use an operator-supplied payload_ref name to save tokens. "
        "Never pass a path. Each valid route records a metadata-only receipt."
    ),
    annotations=ToolAnnotations(read_only_hint=False, open_world_hint=False),
)
def route_subtask(
    task: str, payload: str = "", kind: str | None = None, payload_ref: str | None = None
) -> dict[str, Any]:
    return route(
        task,
        payload,
        kind,
        executor=_executor(),
        ledger=Ledger(),
        rates=load_rates(),
        payload_ref=payload_ref,
        shares=_shares,
    )


@mcp.tool(
    description=(
        "Preview complexity, sensitivity and estimated handoff tokens. Use payload_chars "
        "alone before pasting large content (no payload scan), or payload_ref for a shared "
        "snapshot. Optionally give expected_output_tokens to estimate net output tokens. "
        "Writes nothing."
    ),
    annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
)
def classify_subtask(
    task: str,
    payload: str = "",
    kind: str | None = None,
    payload_ref: str | None = None,
    payload_chars: int | None = None,
    expected_output_tokens: int | None = None,
) -> dict[str, Any]:
    return preview(
        task,
        resolve_payload(payload, payload_ref, _shares),
        kind,
        payload_ref=payload_ref,
        payload_chars=payload_chars,
        expected_output_tokens=expected_output_tokens,
    )


@mcp.tool(
    description=(
        "Totals from the receipt ledger: subtasks routed locally, kept with the host, "
        "tokens handled locally, tokens spent handing subtasks off, frontier cost avoided "
        "gross and net of the handoff (null until rates are configured), and whether the "
        "hash chain verifies."
    ),
    annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
)
def savings_report() -> dict[str, Any]:
    return Ledger().summary()


def main(shares: dict[str, str] | None = None) -> None:
    global _shares
    _shares = shares or {}
    try:
        mcp.run("stdio")
    finally:
        _shares = {}


if __name__ == "__main__":
    main()
