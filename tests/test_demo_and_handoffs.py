import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import FakeExecutor

from arbiter import gate
from arbiter.classify import HIGH, classify, preview
from arbiter.inputs import MAX_BYTES, load_shares
from arbiter.router import route
from arbiter.savings import Rates, net_frontier_cost

ROOT = Path(__file__).resolve().parents[1]


def test_offline_demo_without_site_packages(tmp_path):
    path = tmp_path / "existing.jsonl"
    path.write_text("keep")
    result = subprocess.run(
        [sys.executable, "-I", "-S", str(ROOT / "demo.py"), "--json"],
        env={**os.environ, "ARBITER_LEDGER": str(path), "ARBITER_GATE": "python"},
        capture_output=True,
        check=True,
        text=True,
        cwd=tmp_path,
        timeout=15,
    )
    report = json.loads(result.stdout)
    assert report["simulated"] and report["passed"]
    assert report["ledger"]["receipts"] == 5 and report["ledger"]["ledger_verified"]
    assert report["comparison"]["net_inline"] < 0 < report["comparison"]["net_reference"]
    assert path.read_text() == "keep"


def test_ref_transmits_the_name_and_preserves_full_input(ledger):
    text = "def add(a,b):\n    return a+b\n" + "# code\n" * 200
    task = "Write unit tests for add"
    rates = Rates("test", 2, 10)
    ex = FakeExecutor()
    inline = route(task, text, executor=ex, ledger=ledger, rates=rates)
    ref = route(
        task, payload_ref="bill", shares={"bill": text}, executor=ex, ledger=ledger, rates=rates
    )
    assert inline["output"] == ref["output"] and ref["decision"] == "local"
    assert inline["complexity"] == ref["complexity"]
    assert inline["input_tokens"] == ref["input_tokens"]
    assert ledger.entries()[0]["payload_sha256"] == ledger.entries()[1]["payload_sha256"]
    assert ref["handoff_tokens"] == 7 < inline["handoff_tokens"]
    assert ref["est_net_frontier_cost"] == net_frontier_cost(20, 7, rates)
    assert "bill" not in ledger.path.read_text()


def test_rejection_still_costs_handoff(ledger):
    ex = FakeExecutor(text="def private_calc(): pass\ndef test_it(): pass")
    result = route(
        "Write tests",
        kind="unit_tests",
        payload_ref="mod",
        shares={"mod": "def private_calc(): pass"},
        executor=ex,
        ledger=ledger,
    )
    assert result["decision"] == "host"
    assert ledger.summary()["net_output_tokens_avoided"] == -result["handoff_tokens"]
    assert "private_calc" not in ledger.path.read_text()


def test_size_preview_matches_inline_without_claiming_scan():
    size = preview("Write unit tests", payload_chars=20300, expected_output_tokens=160)
    real = preview("Write unit tests", "x" * 20300, expected_output_tokens=160)
    assert size["complexity"] == real["complexity"]
    assert size["handoff_tokens"] == real["handoff_tokens"] == 5079
    assert size["net_output_tokens_if_accepted"] == -4919
    assert size["advice"] == "shorten_handoff_or_keep_with_host"
    assert size["sensitivity"] == "unknown" and not size["payload_scanned"]
    assert real["payload_scanned"] and real["sensitivity"] == "open"
    assert preview("Design storage", expected_output_tokens=300)["advice"] == "keep_with_host"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"payload_chars": -1},
        {"expected_output_tokens": -1},
        {"payload_chars": 12, "payload": "too"},
        {"payload_chars": 12, "payload_ref": "name"},
    ],
)
def test_invalid_previews_fail(kwargs):
    with pytest.raises(ValueError):
        preview("Write tests", **kwargs)


def test_no_file_access_from_unregistered_references(tmp_path, ledger):
    source = tmp_path / "notes.txt"
    source.write_text("example")
    ex = FakeExecutor()
    for ref, payload in [(str(source), ""), ("../notes.txt", ""), ("ok", "inline too")]:
        with pytest.raises(ValueError):
            route(
                "Summarize",
                payload,
                payload_ref=ref,
                shares={"ok": "hi"},
                executor=ex,
                ledger=ledger,
            )
    assert not ex.calls and not ledger.path.exists()


def test_explicit_snapshot_check(tmp_path):
    source = tmp_path / "notes.txt"
    spec = f"ok={source}"
    source.write_text("example")
    assert load_shares([spec]) == {"ok": "example"}
    for specs in [[f"../bad={source}"], [spec, spec], [f"folder={tmp_path}"]]:
        with pytest.raises(ValueError):
            load_shares(specs)
    for data in [b"secret: samplevalue", b"\x00", b"\xff", b"x" * (MAX_BYTES + 1)]:
        source.write_bytes(data)
        with pytest.raises(ValueError):
            load_shares([spec])


def test_no_symlink_shares(tmp_path):
    source = tmp_path / "notes.txt"
    source.write_text("example")
    link = tmp_path / "link"
    try:
        link.symlink_to(source)
    except OSError:
        pytest.skip("symlinks unavailable")
    with pytest.raises(ValueError):
        load_shares([f"alias={link}"])


def test_hard_decision_overrides_routine_kind():
    assert classify("Recommend a sharding strategy", kind="comments").level == HIGH
    assert classify("Choose a partitioning strategy").level == HIGH


@pytest.mark.parametrize("key", ["password", "api_key", "ACCESS-TOKEN", "secret"])
def test_unquoted_yaml_secret_blocked(key):
    findings = gate.scan(f"  {key}: samplevalue # demo")
    assert [f.rule for f in findings] == ["secret_assignment"]
    assert "samplevalue" not in str(findings)
    assert not gate.scan(f"{key}: # no value")
