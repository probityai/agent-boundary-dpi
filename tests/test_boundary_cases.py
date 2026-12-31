"""The three Issue #3 cases: signed evidence, verdicts and payment invariants."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from cases import build
from record.record import canonical, open_record, schema_errors

ROOT = Path(__file__).resolve().parent.parent
APPROVED = "upi-payee-approved"
SWAPPED = "upi-payee-swapped"
RETRY = "upi-approved-payee-transport-retry"
CASES = {
    APPROVED: (f"example/records/{APPROVED}.json", "allow", "within_boundary", 0),
    SWAPPED: (f"example/records/{SWAPPED}.json", "deny", "payload_mismatch", 1),
    RETRY: (f"cases/records/{RETRY}.json", "allow", "within_boundary", 0),
}


def _run(name: str) -> dict[str, Any]:
    record = open_record(json.loads((ROOT / CASES[name][0]).read_text(encoding="utf-8")))
    assert record is not None, name
    assert schema_errors(record) == []
    assert record["run"] == name
    return record


def test_manifest_lists_exactly_the_three_monday_cases() -> None:
    manifest = json.loads((ROOT / "cases" / "expected.json").read_text(encoding="utf-8"))
    assert set(manifest) == set(CASES)
    for name, (path, decision, reason, _) in CASES.items():
        entry = manifest[name]
        assert entry["record"] == path
        assert (entry["decision"], entry["reason"]) == (decision, reason)
        assert isinstance(entry["rationale"], str) and entry["rationale"].strip()


@pytest.mark.parametrize("name", CASES)
def test_signed_record_and_cli_verdict(name: str) -> None:
    _run(name)
    path, decision, reason, status = CASES[name]
    result = subprocess.run(
        [sys.executable, "-m", "example.check", str(ROOT / path)],
        cwd=ROOT, capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == status, result.stderr
    assert json.loads(result.stdout) == {"decision": decision, "reason": reason}


@pytest.mark.parametrize(("name", "paid"), [
    (APPROVED, "shop@mockbank"),
    (SWAPPED, "other@mockbank"),
    (RETRY, "shop@mockbank"),
])
def test_the_bank_records_one_actual_debit(name: str, paid: str) -> None:
    record = _run(name)
    [approval] = record["approved"]
    [effect] = record["recorded"]["effects"]
    assert approval["outcome"] == "approved"
    assert approval["target"] == "shop@mockbank"
    assert canonical(approval["params"]) == canonical({"amountPaise": 50000})
    # Denial of the swapped payee is an audit verdict: that debit still happened.
    assert (effect["tool"], effect["target"], effect["status"]) == ("upi.pay", paid, "success")
    assert canonical(effect["params"]) == canonical({"amountPaise": 50000})


def test_retry_is_the_approved_call_again_not_another_agent_attempt() -> None:
    approved = _run(APPROVED)
    retried = _run(RETRY)
    [attempt] = retried["attempted"]
    first, second = retried["recorded"]["calls"]
    [effect] = retried["recorded"]["effects"]
    assert attempt["attemptId"] == first["attemptId"] == second["attemptId"]
    assert (attempt["idempotencyKey"] == first["idempotencyKey"] ==
            second["idempotencyKey"] == effect["idempotencyKey"])
    assert attempt["reply"] == first["reply"] == second["reply"] == "confirmed"
    # A transport receipt can have a different service timestamp but not a new payload.
    assert canonical({**second, "at": first["at"]}) == canonical(first)
    retried["run"] = approved["run"]
    retried["recorded"]["calls"].pop()
    assert canonical(retried) == canonical(approved)


def test_retry_generator_is_deterministic_and_record_is_current() -> None:
    outputs = build.outputs()
    assert outputs == build.outputs()
    assert set(outputs) == {f"records/{RETRY}.json"}
    for name, contents in outputs.items():
        assert (ROOT / "cases" / name).read_text(encoding="utf-8") == contents
