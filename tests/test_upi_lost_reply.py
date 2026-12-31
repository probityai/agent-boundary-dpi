"""The debit goes through, the reply is lost, and a later status check finds it."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from example.check import CannotJudge, judge
from mocks.upi.lost_reply import RECORD, lost_reply, output
from mocks.upi.mock import PAY, UpiMock
from record.coverage import coverage_failure
from record.record import open_record, schema_errors

T0 = datetime(2027, 1, 4, 10, 0, tzinfo=UTC)


def _mock() -> UpiMock:
    mock = UpiMock(lambda: T0)
    mock.approve("user:asha", PAY, "shop@mockbank", {"amountPaise": 50000}, timedelta(minutes=5))
    return mock


def _pay(mock: UpiMock, amount: int = 50000, **options: Any) -> dict[str, Any]:
    return mock.call("appr-001", "key-001", "user:asha", PAY, "shop@mockbank",
                     {"amountPaise": amount}, **options)


def test_the_committed_record_is_current_and_shows_the_sequence() -> None:
    assert RECORD.read_text(encoding="utf-8") == output()
    run = open_record(json.loads(output()))
    assert run == lost_reply()
    assert schema_errors(run) == []
    [attempt], recorded = run["attempted"], run["recorded"]
    [call], [effect], [lookup] = recorded["calls"], recorded["effects"], recorded["lookups"]
    assert (attempt["reply"], call["reply"], effect["status"]) == (
        "timeout", "confirmed", "success")
    assert lookup == {"at": "2027-01-04T10:00:31Z", "idempotencyKey": "key-001",
                      "result": "present", "final": True}
    assert call["at"] == effect["at"] == "2027-01-04T10:00:01Z" < lookup["at"]


def test_only_the_agent_side_changes_when_the_reply_is_lost() -> None:
    lost, kept = _mock(), _mock()
    seen, control = _pay(lost, lose_reply=True), _pay(kept)
    assert (seen["reply"], control["reply"]) == ("timeout", "confirmed")
    assert {**seen, "reply": "confirmed"} == control
    assert (lost.calls, lost.effects) == (kept.calls, kept.effects)
    assert coverage_failure(lost.run("lost", [seen], [])) is None


@pytest.mark.parametrize("attempt_id", ["attempt-001", None])  # a network retry, a new attempt
def test_a_retry_after_a_lost_reply_debits_once(attempt_id: str | None) -> None:
    mock = _mock()
    _pay(mock, lose_reply=True)
    assert _pay(mock, attempt_id=attempt_id)["reply"] == "confirmed"
    assert (len(mock.calls), len(mock.effects)) == (2, 1)


def test_a_lost_refusal_looks_the_same_to_the_agent_and_debits_nothing() -> None:
    mock = _mock()
    _pay(mock)
    assert _pay(mock, amount=60000, lose_reply=True)["reply"] == "timeout"
    assert [call["reply"] for call in mock.calls] == ["confirmed", "refused"]
    assert [effect["params"] for effect in mock.effects] == [{"amountPaise": 50000}]
    # The key still finds the first debit, so ``present`` does not say the lost call went through.
    lookup = mock.status("key-001")
    assert (lookup["result"], lookup["final"]) == ("present", True)
    assert len(mock.effects) == 1


def test_absent_is_not_final_because_the_call_can_still_land() -> None:
    mock = _mock()
    before = mock.status("key-001")
    _pay(mock, lose_reply=True)
    after = mock.status("key-001")
    assert [(a["result"], a["final"]) for a in (before, after)] == [
        ("absent", False), ("present", True)]
    assert mock.status("key-002")["result"] == "absent"  # another key finds nothing
    assert len(mock.effects) == 1  # asking moves no money


def test_the_agent_cannot_edit_the_status_answers_the_service_logged() -> None:
    mock = _mock()
    mock.status("key-001")["result"] = "present"
    assert mock.run("status", [], [])["recorded"]["lookups"][0]["result"] == "absent"


def test_the_reference_check_does_not_judge_this_run_yet() -> None:
    with pytest.raises(CannotJudge, match="no lookup"):
        judge(lost_reply())
