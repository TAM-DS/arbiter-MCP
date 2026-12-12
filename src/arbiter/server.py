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

from . import gate
from .classify import KINDS, classify
from .executor import DEFAULT_HOST, DEFAULT_MODEL, OllamaExecutor
from .ledger import Ledger
from .router import route
from .savings import load_rates

TOOL_NAMES = ("route_subtask", "classify_subtask", "savings_report")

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
        "Every call writes a receipt with metadata only, never the payload."
    ),
    annotations=ToolAnnotations(read_only_hint=False, open_world_hint=False),
)
def route_subtask(task: str, payload: str = "", kind: str | None = None) -> dict[str, Any]:
    return route(task, payload, kind, executor=_executor(), ledger=Ledger(), rates=load_rates())


@mcp.tool(
    description=(
        "Preview a routing decision without running anything: complexity level with "
        "reasons, and whether the payload holds secrets or personal data. Writes nothing."
    ),
    annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
)
def classify_subtask(task: str, payload: str = "", kind: str | None = None) -> dict[str, Any]:
    findings = gate.scan(f"{task}\n{payload}")
    return {
        "complexity": classify(task, payload, kind).to_dict(),
        "sensitivity": gate.sensitivity(findings),
        "findings": [f.to_dict() for f in findings],
    }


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


def main() -> None:
    mcp.run("stdio")


if __name__ == "__main__":
    main()
