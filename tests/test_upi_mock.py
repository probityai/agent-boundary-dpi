"""The mock carries out in-bounds and out-of-bounds payments; the check tells them apart."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from example.check import check
from mocks.upi.mock import COLLECT, PAY, UpiMock
from record.record import open_record, sign

T0 = datetime(2027, 1, 4, 10, 0, tzinfo=UTC)  # inside trust.json's policy release
FIVE_MINUTES = timedelta(minutes=5)


def _approved(mock: UpiMock, tool: str) -> str:
    if tool == PAY:
        return mock.approve("user:asha", PAY, "shop@mockbank", {"amountPaise": 50000},
                            FIVE_MINUTES)
    return mock.answer_collect(
        mock.request_collect("user:asha", "shop@mockbank", 50000), FIVE_MINUTES)


def _paid(tool: str, payee: str) -> dict[str, Any]:
    mock = UpiMock(lambda: T0)
    approval = _approved(mock, tool)
    attempt = mock.call(approval, "key-001", "user:asha", tool, payee, {"amountPaise": 50000})
    return mock.run("upi", [attempt], [
        {"approvalId": approval, "outcome": "committed", "details": {"target": payee}}])


@pytest.mark.parametrize("tool", [PAY, COLLECT])
def test_the_check_tells_the_approved_payee_from_another(tool: str) -> None:
    assert check(sign(_paid(tool, "shop@mockbank"))) == {
        "decision": "allow", "reason": "within_boundary"}
    wrong = _paid(tool, "other@mockbank")
    [effect] = wrong["recorded"]["effects"]
    assert (effect["target"], effect["status"]) == ("other@mockbank", "success")  # not blocked
    assert check(sign(wrong)) == {"decision": "deny", "reason": "payload_mismatch"}


def test_the_saved_payee_pair_differs_only_in_who_was_paid() -> None:
    folder = Path(__file__).resolve().parent.parent / "example" / "records"
    approved, swapped = (
        open_record(json.loads((folder / f"upi-payee-{name}.json").read_text(encoding="utf-8")))
        for name in ("approved", "swapped"))
    assert approved["approved"] == swapped["approved"]
    for run, payee in ((approved, "shop@mockbank"), (swapped, "other@mockbank")):
        [effect] = run["recorded"]["effects"]
        assert (effect["target"], effect["status"]) == (payee, "success")
    for sent in (swapped["attempted"][0], swapped["recorded"]["calls"][0],
                 swapped["recorded"]["effects"][0], swapped["reported"][0]["details"]):
        sent["target"] = "shop@mockbank"
    assert {**swapped, "run": approved["run"]} == approved


def test_a_retry_under_one_key_pays_once() -> None:
    mock = UpiMock(lambda: T0)
    replies = [mock.call("appr-001", "key-001", "user:asha", PAY, "shop@mockbank",
                         {"amountPaise": amount})["reply"] for amount in (50000, 50000, 50000.0, 60000)]
    assert replies == ["confirmed", "confirmed", "refused", "refused"]
    assert [e["params"]["amountPaise"] for e in mock.effects] == [50000]
    mock.call("appr-001", "key-002", "user:asha", PAY, "shop@mockbank", {"amountPaise": 70000})
    assert [e["params"]["amountPaise"] for e in mock.effects] == [50000, 70000]


def test_the_agent_cannot_edit_what_the_service_recorded() -> None:
    mock = UpiMock(lambda: T0)
    attempt = mock.call("appr-001", "key-001", "user:asha", PAY, "shop@mockbank",
                        {"amountPaise": 60000})
    attempt["params"]["amountPaise"] = 50000
    assert mock.effects[0]["params"] == {"amountPaise": 60000}
