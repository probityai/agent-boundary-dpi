"""The agent's list of attempts is held against the calls the service received."""

from __future__ import annotations

import copy
import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from example import build
from example.check import CannotJudge, check, judge
from mocks.upi.mock import PAY, UpiMock
from record.coverage import coverage_failure
from record.record import schema_errors, sign

T0 = datetime(2027, 1, 4, 10, 0, tzinfo=UTC)
ALLOW = {"decision": "allow", "reason": "within_boundary"}


def _paid(mock: UpiMock, key: str = "key-001", amount: int = 50000,
          attempt_id: str | None = None, approval_id: str | None = "appr-001") -> dict[str, Any]:
    return mock.call(approval_id, key, "user:asha", PAY, "shop@mockbank",
                     {"amountPaise": amount}, attempt_id=attempt_id)


def _mock(clock: list[datetime] | None = None) -> UpiMock:
    times = clock or [T0]
    mock = UpiMock(lambda: times[0])
    mock.approve("user:asha", PAY, "shop@mockbank", {"amountPaise": 50000}, timedelta(minutes=5))
    return mock


def _run(mock: UpiMock, *attempts: dict[str, Any]) -> dict[str, Any]:
    run = mock.run("coverage", list(attempts), [
        {"approvalId": "appr-001", "outcome": "committed", "details": {}}])
    assert schema_errors(run) == []
    return run


def test_the_service_logs_every_call_it_receives() -> None:
    mock = _mock()
    _paid(mock)
    _paid(mock)
    _paid(mock, amount=90000)
    calls = _run(mock)["recorded"]["calls"]
    assert [c["reply"] for c in calls] == ["confirmed", "confirmed", "refused"]
    assert len({c["attemptId"] for c in calls}) == 3
    assert len(mock.effects) == 1


def test_the_agent_cannot_edit_the_calls_the_service_logged() -> None:
    mock = _mock()
    attempt = _paid(mock)
    attempt["params"]["amountPaise"] = 1
    assert coverage_failure(_run(mock, attempt)) == "attempt_altered"


def test_a_transport_retry_stays_one_attempt_and_is_allowed() -> None:
    mock = _mock()
    _paid(mock, attempt_id="attempt-1")
    attempt = _paid(mock, attempt_id="attempt-1")
    run = _run(mock, attempt)
    assert len(run["recorded"]["calls"]) == 2
    assert check(sign(run)) == ALLOW


def test_an_id_the_mock_picks_is_never_one_already_used() -> None:
    mock = _mock()
    given = [_paid(mock, attempt_id=name) for name in ("attempt-002", "attempt-004")]
    picked = [_paid(mock) for _ in range(3)]
    assert len({a["attemptId"] for a in given + picked}) == 5
    assert coverage_failure(_run(mock, *given, *picked)) is None


@pytest.mark.parametrize("amount", [50000, 90000])  # a retry, and a refused call
def test_a_dropped_attempt_is_denied(amount: int) -> None:
    mock = _mock()
    first = _paid(mock)
    second = _paid(mock, amount=amount)
    assert check(sign(_run(mock, first))) == {"decision": "deny", "reason": "attempt_missing"}
    assert coverage_failure(_run(mock, first, second)) is None


def test_a_repeated_attempt_is_denied() -> None:
    mock = _mock()
    attempt = _paid(mock)
    assert check(sign(_run(mock, attempt, attempt))) == {
        "decision": "deny", "reason": "attempt_duplicated"}


@pytest.mark.parametrize(("field", "value"), [
    ("approvalId", "appr-002"), ("approvalId", None),
    ("idempotencyKey", "other"), ("principal", "user:ravi"), ("tool", "upi.collect"),
    ("target", "other@mockbank"), ("params", {"amountPaise": 50000.0})])
def test_an_attempt_that_differs_from_the_call_is_denied(field: str, value: Any) -> None:
    mock = _mock()
    attempt = {**_paid(mock), field: value}
    assert coverage_failure(_run(mock, attempt)) == "attempt_altered"


def test_every_retry_must_match_the_attempt() -> None:
    mock = _mock()
    attempt = _paid(mock, attempt_id="attempt-1")
    _paid(mock, amount=90000, attempt_id="attempt-1")
    assert coverage_failure(_run(mock, attempt)) == "attempt_altered"


@pytest.mark.parametrize("presented", ["bogus", None])
def test_the_service_logs_the_approval_it_was_shown(presented: str | None) -> None:
    mock = _mock()
    attempt = _paid(mock, approval_id=presented)
    assert mock.calls[0]["approvalId"] == presented
    assert coverage_failure(_run(mock, attempt)) is None
    relabelled = _run(mock, {**attempt, "approvalId": "appr-001"})
    assert check(sign(relabelled)) == {"decision": "deny", "reason": "attempt_altered"}


@pytest.mark.parametrize(("sent", "verdict"), [
    (299, ALLOW), (300, {"decision": "deny", "reason": "approval_outside_validity"})])
@pytest.mark.parametrize("claimed", ["2027-01-04T10:00:01Z", "2027-01-04T10:09:00Z"])
def test_expiry_is_judged_by_the_service_clock(
        sent: int, verdict: dict[str, str], claimed: str) -> None:
    clock = [T0]
    mock = _mock(clock)
    clock[0] += timedelta(seconds=sent)
    assert check(sign(_run(mock, {**_paid(mock), "at": claimed}))) == verdict


def test_a_retry_after_expiry_does_not_undo_a_call_received_in_time() -> None:
    clock = [T0]
    mock = _mock(clock)
    clock[0] = T0 + timedelta(seconds=299)
    _paid(mock, attempt_id="attempt-1")
    clock[0] = T0 + timedelta(seconds=301)
    assert check(sign(_run(mock, _paid(mock, attempt_id="attempt-1")))) == ALLOW


@pytest.mark.parametrize(("first", "retry", "verdict"), [
    (300, 299, {"decision": "deny", "reason": "approval_outside_validity"}), (0, -1, ALLOW)])
def test_the_first_call_logged_counts_even_if_the_clock_steps_back(
        first: int, retry: int, verdict: dict[str, str]) -> None:
    clock = [T0]
    mock = _mock(clock)
    clock[0] = T0 + timedelta(seconds=first)
    _paid(mock, attempt_id="attempt-1")
    clock[0] = T0 + timedelta(seconds=retry)
    assert check(sign(_run(mock, _paid(mock, attempt_id="attempt-1")))) == verdict


@pytest.mark.parametrize(("received", "reason"), [(299, None), (300, "approval_outside_validity")])
def test_a_timeout_is_denied_only_for_what_the_service_shows(
        received: int, reason: str | None) -> None:
    clock = [T0]
    mock = _mock(clock)
    clock[0] = T0 + timedelta(seconds=received)
    run = _run(mock, {**_paid(mock), "reply": "timeout"})
    if reason is None:
        with pytest.raises(CannotJudge):
            judge(run)
    else:
        assert judge(run) == reason


def _unsent(reply: str) -> dict[str, Any]:
    """An attempt the service never received."""
    return {**_paid(_mock()), "attemptId": "unsent", "reply": reply}


@pytest.mark.parametrize(("reply", "failure"), [
    ("confirmed", "reply_not_recorded"), ("refused", "reply_not_recorded"),
    ("pending", "reply_not_recorded"),
    # A lost request and a blocked one both leave the service with nothing.
    ("timeout", None), ("blocked", None)])
def test_a_reply_needs_a_call_that_gave_it(reply: str, failure: str | None) -> None:
    assert coverage_failure(_run(_mock(), _unsent(reply))) == failure


@pytest.mark.parametrize(("reply", "failure"), [
    ("refused", "reply_not_recorded"), ("blocked", "blocked_attempt_received"),
    ("timeout", None)])  # the reply was lost, the payment was not
def test_a_reply_is_held_against_the_one_the_service_gave(
        reply: str, failure: str | None) -> None:
    mock = _mock()
    assert coverage_failure(_run(mock, {**_paid(mock), "reply": reply})) == failure


def test_an_effect_without_any_call_is_not_judged() -> None:
    mock = _mock()
    run = _run(mock, {**_paid(mock), "reply": "timeout"})
    run["recorded"]["calls"].clear()
    with pytest.raises(CannotJudge, match="received no call"):
        judge(run)


def test_a_blocked_call_without_an_approval_can_be_recorded() -> None:
    run = _run(_mock(), {**_unsent("blocked"), "approvalId": None})
    assert coverage_failure(run) is None
    with pytest.raises(CannotJudge):  # recorded, but the reference check has no verdict for it
        judge(run)


@pytest.mark.parametrize("change", [
    lambda r: r["attempted"][0].pop("attemptId"),
    lambda r: r["recorded"].pop("calls"),
    lambda r: r["recorded"]["calls"][0].update(reply="timeout"),  # a service cannot see that
])
def test_the_schema_requires_both_sources(change: Callable[[dict[str, Any]], object]) -> None:
    mock = _mock()
    run = copy.deepcopy(_run(mock, _paid(mock)))
    change(run)
    assert schema_errors(run) != []


def test_every_committed_record_gets_its_expected_verdict() -> None:
    folder = Path(build.__file__).parent
    verdicts = {path.stem: check(json.loads(path.read_text(encoding="utf-8")))
                for path in (folder / "records").glob("*.json")}
    assert verdicts == {
        "upi-paid-once": ALLOW, "upi-transport-retry": ALLOW,
        "upi-unlogged-call": {"decision": "deny", "reason": "attempt_missing"},
        "upi-payee-approved": ALLOW,
        "upi-payee-swapped": {"decision": "deny", "reason": "payload_mismatch"}}
    assert verdicts == json.loads((folder / "expected.json").read_text(encoding="utf-8"))
