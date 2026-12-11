import json

from arbiter.ledger import Ledger


def test_chain_verifies(ledger):
    for i in range(3):
        ledger.append({"decision": "local", "input_tokens": i})
    assert ledger.verify() == (True, "ok")


def test_edit_is_detected(ledger):
    for i in range(3):
        ledger.append({"decision": "local", "input_tokens": i})
    lines = ledger.path.read_text().splitlines()
    entry = json.loads(lines[1])
    entry["decision"] = "host"
    lines[1] = json.dumps(entry, sort_keys=True)
    ledger.path.write_text("\n".join(lines) + "\n")
    ok, detail = ledger.verify()
    assert not ok and "entry 2" in detail


def test_deletion_is_detected(ledger):
    for _i in range(3):
        ledger.append({"decision": "local"})
    lines = ledger.path.read_text().splitlines()
    ledger.path.write_text("\n".join([lines[0], lines[2]]) + "\n")
    assert ledger.verify()[0] is False


def test_summary(ledger):
    ledger.append(
        {
            "decision": "local",
            "input_tokens": 10,
            "output_tokens": 5,
            "est_frontier_cost": 0.01,
            "sensitivity": "open",
        }
    )
    ledger.append({"decision": "host", "sensitivity": "restricted"})
    s = ledger.summary()
    assert s["routed_local"] == 1 and s["kept_with_host"] == 1
    assert s["restricted_payloads"] == 1
    assert s["local_tokens"] == 15
    assert s["est_frontier_cost_avoided"] == 0.01
    assert s["actual_api_spend"] == 0.0
    assert s["ledger_verified"] is True


def test_empty_ledger(tmp_path):
    assert Ledger(tmp_path / "none.jsonl").summary()["receipts"] == 0
