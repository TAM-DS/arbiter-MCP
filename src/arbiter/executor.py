"""Local model execution through Ollama.

Arbiter only ever talks to a model on this machine. The executor refuses any host that
is not a loopback address, so a misconfiguration cannot turn a $0 router into a paid
API call or send a payload off the machine.
"""

from __future__ import annotations

import ipaddress
import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urlparse

DEFAULT_MODEL = "qwen2.5-coder:7b"
DEFAULT_HOST = "http://localhost:11434"
# Ollama's default context window is small and truncates silently. Set it explicitly so
# payloads up to classify.LARGE_PAYLOAD_TOKENS fit with room for the answer.
DEFAULT_NUM_CTX = 8192


class ExecutorUnavailable(RuntimeError):
    """The local model could not be reached or did not answer in time."""


@dataclass
class Generation:
    text: str
    model: str
    output_tokens: int | None
    seconds: float


class Executor(Protocol):
    model: str

    def generate(self, prompt: str) -> Generation: ...


def _is_loopback(host_url: str) -> bool:
    hostname = urlparse(host_url).hostname or ""
    if hostname == "localhost":
        return True
    try:
        return ipaddress.ip_address(hostname).is_loopback
    except ValueError:
        return False


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class OllamaExecutor:
    def __init__(
        self,
        model: str = DEFAULT_MODEL,
        host: str = DEFAULT_HOST,
        timeout: float = 120.0,
        num_ctx: int = DEFAULT_NUM_CTX,
    ):
        parsed = urlparse(host)
        if parsed.scheme not in ("http", "https") or parsed.username is not None:
            raise ValueError("Use a local HTTP(S) endpoint without credentials")
        if not _is_loopback(host):
            raise ValueError(f"Arbiter only runs local models; refusing non-loopback host {host}")
        self.model = model
        self.host = host.rstrip("/")
        self.timeout = timeout
        self.num_ctx = num_ctx

    def generate(self, prompt: str) -> Generation:
        body = json.dumps(
            {
                "model": self.model,
                "prompt": prompt,
                "stream": False,
                "options": {"temperature": 0, "num_ctx": self.num_ctx},
            }
        ).encode()
        req = urllib.request.Request(
            f"{self.host}/api/generate",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        start = time.monotonic()
        # Keep the request on loopback even with proxy variables or redirects.
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
        try:
            with opener.open(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read())
        except (OSError, ValueError) as exc:
            raise ExecutorUnavailable("local model unavailable or invalid response") from exc
        if not isinstance(data, dict) or not isinstance(data.get("response"), str):
            raise ExecutorUnavailable("local model returned an invalid response")
        count = data.get("eval_count")
        if count is not None and (type(count) is not int or count < 0):
            raise ExecutorUnavailable("local model returned an invalid token count")
        return Generation(
            text=data["response"],
            model=self.model,
            output_tokens=count,
            seconds=round(time.monotonic() - start, 3),
        )
