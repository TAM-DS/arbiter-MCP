from __future__ import annotations

from dataclasses import dataclass

import pytest

from arbiter.executor import ExecutorUnavailable, Generation
from arbiter.ledger import Ledger


@dataclass
class FakeExecutor:
    """Stands in for Ollama. Tests never touch the network."""

    text: str = "```python\ndef test_add():\n    assert 1 + 1 == 2\n```"
    fail: bool = False
    model: str = "fake-local:7b"
    calls: int = 0

    def generate(self, prompt: str) -> Generation:
        self.calls += 1
        if self.fail:
            raise ExecutorUnavailable("local model unavailable: connection refused")
        return Generation(text=self.text, model=self.model, output_tokens=20, seconds=0.01)


@pytest.fixture
def ledger(tmp_path):
    return Ledger(tmp_path / "ledger.jsonl")


@pytest.fixture(autouse=True)
def _isolate(tmp_path, monkeypatch):
    monkeypatch.setenv("ARBITER_LEDGER", str(tmp_path / "default-ledger.jsonl"))
    monkeypatch.setenv("ARBITER_CONFIG", str(tmp_path / "missing.toml"))
