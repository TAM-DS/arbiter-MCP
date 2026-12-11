"""Hold the server to its contract: three tools, none of them dangerous."""

import ast
import asyncio
from pathlib import Path

from arbiter import server

SRC = Path(server.__file__).parent


def test_exactly_three_tools():
    tools = asyncio.run(server.mcp.list_tools())
    assert sorted(t.name for t in tools) == sorted(server.TOOL_NAMES)


def test_preview_and_report_are_read_only():
    tools = {t.name: t for t in asyncio.run(server.mcp.list_tools())}
    assert tools["classify_subtask"].annotations.read_only_hint is True
    assert tools["savings_report"].annotations.read_only_hint is True


def test_no_source_executes_code_or_spawns_processes():
    banned_calls = {"eval", "exec", "compile", "__import__"}
    banned_modules = {"subprocess", "os.system", "pty"}
    for path in SRC.glob("*.py"):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id not in banned_calls, f"{path.name} calls {node.func.id}"
            if isinstance(node, ast.Import | ast.ImportFrom):
                names = {a.name for a in node.names} | {getattr(node, "module", None) or ""}
                assert not names & banned_modules, f"{path.name} imports {names & banned_modules}"


def test_no_paid_api_clients():
    text = " ".join(p.read_text() for p in SRC.glob("*.py"))
    for client in ("import anthropic", "import openai", "from anthropic", "from openai"):
        assert client not in text
