"""The worked example gets its verdict, the signature holds, and the pins agree."""

from __future__ import annotations

import copy
import json
import re
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from example import build
from example.check import CannotJudge, check, judge, main
from record.record import SCHEMA, open_record, schema_errors, sign

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "example"
RECORD_PATH = EXAMPLE / "records" / "upi-paid-once.json"


def envelope() -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(RECORD_PATH.read_text(encoding="utf-8"))
    return loaded


def record() -> dict[str, Any]:
    opened = open_record(envelope())
    assert opened is not None
    return copy.deepcopy(opened)


def test_the_example_gets_its_expected_verdict() -> None:
    expected = json.loads((EXAMPLE / "expected.json").read_text(encoding="utf-8"))
    assert check(envelope()) == expected["upi-paid-once"]


def test_committed_outputs_are_current() -> None:
    for name, text in build.outputs().items():
        assert (EXAMPLE / name).read_text(encoding="utf-8") == text, name


def test_build_writes_every_output(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(build, "HERE", tmp_path)
    build.main()
    written = {p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file()}
    assert written == set(build.outputs())


def test_the_schema_is_valid_and_the_example_fits_it() -> None:
    Draft202012Validator.check_schema(SCHEMA)
    assert schema_errors(record()) == []


def test_a_swapped_payload_is_refused() -> None:
    changed = record()
    changed["run"] = "another"
    swapped = {**envelope(), "payload": sign(changed)["payload"]}
    assert check(swapped) == {"decision": "deny", "reason": "signature_invalid"}


def test_another_key_is_refused() -> None:
    assert check(sign(record(), seed=b"some other key"))["reason"] == "signature_invalid"


@pytest.mark.parametrize("broken", [{}, {"payloadType": "text/plain"}])
def test_an_envelope_without_a_usable_signature_is_refused(broken: dict[str, Any]) -> None:
    assert check(broken)["reason"] == "signature_invalid"


def _another_payee(r: dict[str, Any]) -> None:
    for sent in (r["attempted"][0], r["recorded"]["calls"][0]):
        sent["target"] = "asha.k@mockbank"


def _not_granted(r: dict[str, Any]) -> None:
    r["approved"][0]["outcome"] = "denied"


def _too_late(r: dict[str, Any]) -> None:
    r["recorded"]["calls"][0]["at"] = "2027-01-04T10:05:00Z"


def _another_user(r: dict[str, Any]) -> None:
    for sent in (r["attempted"][0], r["recorded"]["calls"][0]):
        sent["principal"] = "user:ravi"


@pytest.mark.parametrize(("change", "reason"), [
    (_another_payee, "payload_mismatch"),
    (_not_granted, "approval_not_granted"),
    (_too_late, "approval_outside_validity"),
    (_another_user, "principal_mismatch"),
])
def test_a_call_outside_the_approval_is_denied(change: Callable[[dict[str, Any]], None],
                                               reason: str) -> None:
    changed = record()
    change(changed)
    assert check(sign(changed)) == {"decision": "deny", "reason": reason}


@pytest.mark.parametrize("change", [
    lambda r: r.update(extra=1),
    lambda r: r.pop("reported"),
    lambda r: r["attempted"].append(
        {**r["attempted"][0], "attemptId": "attempt-002", "reply": "blocked"}),
    lambda r: r["recorded"]["effects"].clear(),
    lambda r: r["recorded"]["lookups"].append(
        {"at": "2027-01-04T10:00:02Z", "idempotencyKey": "key-001",
         "result": "present", "final": True}),
    lambda r: [sent.update(approvalId="appr-999")
               for sent in (r["attempted"][0], r["recorded"]["calls"][0])],
    lambda r: r["attempted"][0].update(reply="timeout"),
    lambda r: r["recorded"]["effects"][0].update(status="pending"),
    lambda r: r["recorded"]["effects"][0].update(params={"amountPaise": 500000}),
    lambda r: r["recorded"]["effects"][0].update(params={"amountPaise": 50000.0}),
    lambda r: r["recorded"]["effects"][0].update(idempotencyKey="other"),
    lambda r: r["reported"][0].update(approvalId="appr-999"),
    lambda r: r["reported"][0].update(outcome="not_run"),
    lambda r: r["reported"][0].update(details={"amountPaise": 5000}),
    lambda r: r["reported"][0].update(details={"reference": "x"}),
])
def test_a_run_outside_the_example_is_never_allowed(
        change: Callable[[dict[str, Any]], object]) -> None:
    changed = record()
    change(changed)
    with pytest.raises(CannotJudge):
        judge(changed)


def test_exit_status(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    denied = record()
    _another_payee(denied)
    unjudged = record()
    unjudged["reported"] = []
    for name, content in (("denied", denied), ("unjudged", unjudged)):
        (tmp_path / name).write_text(json.dumps(sign(content)), encoding="utf-8")
    assert main([str(RECORD_PATH)]) == 0
    assert main([str(tmp_path / "denied")]) == 1
    assert main([str(tmp_path / "unjudged")]) == 2
    assert main([str(tmp_path / "missing")]) == 2
    assert main([]) == 2
    assert '"reason": "payload_mismatch"' in capsys.readouterr().out


def test_the_action_and_the_package_name_one_release() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    [pin] = [d.split("==")[1] for d in project["dependencies"]
             if d.startswith("agent-evidence-vectors==")]
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert re.findall(r"probityai/agent-evidence-vectors@(\S+)", workflow) == [f"v{pin}"]
