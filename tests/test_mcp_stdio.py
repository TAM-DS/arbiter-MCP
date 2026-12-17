"""Exercise the packaged server through a real MCP client, with a loopback fixture."""

import asyncio
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

from mcp import ClientSession, StdioServerParameters, stdio_client


def test_mcp_session(tmp_path):
    prompts = []
    responses = [
        {"response": "Document the example", "eval_count": 4},
        {"response": "password: synthetic123"},
        {"error": "missing model"},
    ]

    class Model(BaseHTTPRequestHandler):
        def do_POST(self):
            assert self.path == "/api/generate"
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            prompts.append(body["prompt"])
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(responses.pop(0)).encode())

    ledger = tmp_path / "ledger.jsonl"
    source = tmp_path / "example.txt"
    source.write_text("Example before startup")
    with HTTPServer(("127.0.0.1", 0), Model) as model:
        worker = Thread(target=model.serve_forever, daemon=True)
        worker.start()
        params = StdioServerParameters(
            command=sys.executable,
            args=["-I", "-m", "arbiter", "serve", "--share", f"docs={source}"],
            cwd=str(tmp_path),
            env={
                "ARBITER_LEDGER": str(ledger),
                "ARBITER_CONFIG": str(tmp_path / "missing.toml"),
                "ARBITER_GATE": os.getenv("ARBITER_GATE", "auto"),
                "ARBITER_OLLAMA_HOST": f"http://127.0.0.1:{model.server_port}",
            },
        )

        async def run():
            async with stdio_client(params) as streams, ClientSession(*streams) as session:
                await session.initialize()
                assert {t.name for t in (await session.list_tools()).tools} == {
                    "classify_subtask",
                    "route_subtask",
                    "savings_report",
                }

                async def call(name, **args):
                    result = (await session.call_tool(name, args)).model_dump(by_alias=True)
                    assert not result.get("isError"), result
                    return result["structuredContent"]

                source.write_text("Example after startup")
                request = {"task": "Write a commit message", "payload_ref": "docs"}
                preview = await call("classify_subtask", **request)
                assert preview["payload_scanned"] and preview["complexity"]["level"] == "LOW"
                assert (await call("savings_report"))["receipts"] == 0
                invalid = await session.call_tool(
                    "route_subtask", {"task": "Write a commit message", "payload_ref": str(source)}
                )
                assert invalid.model_dump(by_alias=True)["isError"]
                assert not ledger.exists() and not prompts

                local = await call("route_subtask", **request)
                assert local["decision"] == "local" and local["output"] == "Document the example"
                assert local["handoff_tokens"] == preview["handoff_tokens"]
                assert "Example before startup" in prompts[0] and "after startup" not in prompts[0]
                high = await call("route_subtask", task="Design a distributed order service")
                assert high["decision"] == "host" and len(prompts) == 1
                flagged = await call("route_subtask", task="Convert this config to YAML")
                assert flagged["decision"] == "host" and flagged["output"] is None
                assert "secret_assignment" in flagged["reason"]
                malformed = await call("route_subtask", **request)
                assert malformed["decision"] == "host" and "invalid response" in malformed["reason"]
                assert len(prompts) == 3
                model.shutdown()
                model.server_close()
                missing = await call("route_subtask", **request)
                assert missing["decision"] == "host" and "unavailable" in missing["reason"]
                report = await call("savings_report")
                assert report["ledger_verified"] and report["receipts"] == 5
                assert report["routed_local"] == 1 and report["kept_with_host"] == 4
                assert report["est_net_frontier_cost_avoided"] is None
                raw = ledger.read_text()
                for value in [
                    str(source),
                    "Example before",
                    "Document the example",
                    "synthetic123",
                ]:
                    assert value not in raw

        try:
            asyncio.run(asyncio.wait_for(run(), timeout=40))
        finally:
            model.shutdown()
            worker.join(timeout=3)
