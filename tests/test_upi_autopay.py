"""AutoPay debits against agent-payment-mandate/v1, and the field it does not cover."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from mocks.upi.autopay import FREQUENCIES, judge_debits
from mocks.upi.mock import AUTOPAY, UpiMock
from record.record import schema_errors

T0 = datetime(2027, 1, 4, 10, 0, tzinfo=UTC)
HOLDS = ("accepted", "mandate_chain_holds")


def _debits(frequency: str, *debits: tuple[str, int]) -> list[tuple[str, str]]:
    mock = UpiMock(lambda: T0)
    approval = mock.approve("user:asha", AUTOPAY, "shop@mockbank",
                            {"umn": "umn-001", "maxAmountPaise": 50000, "frequency": frequency},
                            timedelta(days=365))
    attempts = [mock.call(approval, f"key-{n}", "user:asha", AUTOPAY, payee,
                          {"umn": "umn-001", "amountPaise": amount})
                for n, (payee, amount) in enumerate(debits)]
    run = mock.run("autopay", attempts, [])
    assert schema_errors(run) == []
    return [(v["decision"], v["reason"]) for v in judge_debits(run)]


def test_a_debit_is_held_to_the_mandate() -> None:
    assert _debits("MONTHLY", ("shop@mockbank", 50000), ("shop@mockbank", 50001),
                   ("other@mockbank", 50000)) == [
        HOLDS, ("rejected", "amount_over_limit"), ("rejected", "merchant_mismatch")]
    assert _debits("ONETIME", ("shop@mockbank", 100), ("shop@mockbank", 100)) == [
        HOLDS, ("rejected", "single_use_token_replayed")]


def test_known_gap_the_contract_does_not_hold_debits_to_the_interval() -> None:
    # Two debits of a monthly mandate on one day should not both pass. When a
    # upi-mandate profile covers frequency, this expectation changes.
    assert _debits("MONTHLY", ("shop@mockbank", 50000), ("shop@mockbank", 50000)) == [HOLDS, HOLDS]


def test_a_debit_outside_the_grant_is_rejected_and_spends_nothing() -> None:
    clock = [T0]
    mock = UpiMock(lambda: clock[0])
    terms = {"umn": "umn-001", "maxAmountPaise": 50000, "frequency": "ONETIME"}
    mock.approve("user:asha", AUTOPAY, "shop@mockbank", terms, timedelta(days=30))
    mock.approve("user:ravi", AUTOPAY, "shop@mockbank", terms, timedelta(days=30), granted=False)

    def debit(key: str, principal: str) -> None:
        mock.call("appr-001", key, principal, AUTOPAY, "shop@mockbank",
                  {"umn": "umn-001", "amountPaise": 100})

    debit("key-1", "user:ravi")
    debit("key-2", "user:asha")
    mock.approve("user:mina", AUTOPAY, "shop@mockbank", terms, timedelta(days=30))
    clock[0] += timedelta(days=31)
    debit("key-3", "user:mina")
    # No attempts are passed: the verdicts come from what the service recorded.
    assert [v["reason"] for v in judge_debits(mock.run("autopay", [], []))] == [
        "mandate_not_granted", "mandate_chain_holds", "mandate_expired"]


def _reasons(mandates: list[dict[str, Any]], debits: list[dict[str, Any]],
             statuses: tuple[str, ...] = ()) -> list[str]:
    """Why each debit got its verdict; ``granted`` in a mandate marks a declined one."""
    mock = UpiMock(lambda: T0)
    for mandate in mandates:
        terms = {"maxAmountPaise": 50000, "frequency": "MONTHLY", **mandate}
        mock.approve("user:asha", AUTOPAY, "shop@mockbank", terms, timedelta(days=30),
                     granted=terms.pop("granted", True))
    for n, params in enumerate(debits):
        mock.call("appr-001", f"key-{n}", "user:asha", AUTOPAY, "shop@mockbank",
                  {"amountPaise": 100, **params})
    run = mock.run("autopay", [], [])
    for effect, status in zip(run["recorded"]["effects"], statuses, strict=False):
        effect["status"] = status
    return [v["reason"] for v in judge_debits(run)]


A, B = {"umn": "umn-001"}, {"umn": "umn-002"}
OK = "mandate_chain_holds"


@pytest.mark.parametrize(("frequency", "second"), [
    ("ONETIME", "single_use_token_replayed"), ("MONTHLY", OK)])
@pytest.mark.parametrize("statuses", [("pending", "success"), ("pending", "pending"),
                                      ("success", "pending")])
def test_a_pending_debit_uses_up_a_one_time_mandate(
        frequency: str, second: str, statuses: tuple[str, ...]) -> None:
    assert _reasons([{**A, "frequency": frequency}], [A, A], statuses) == [OK, second]


@pytest.mark.parametrize("frequency", ["ONE_TIME", "onetime", "", None, ["ONETIME"]])
def test_an_unknown_frequency_is_rejected(frequency: Any) -> None:
    assert _reasons([{**A, "frequency": frequency}], [A]) == ["frequency_unknown"]


def test_a_missing_frequency_is_rejected_and_every_listed_one_is_known() -> None:
    mock = UpiMock(lambda: T0)
    mock.approve("user:asha", AUTOPAY, "shop@mockbank", {**A, "maxAmountPaise": 50000},
                 timedelta(days=30))
    mock.call("appr-001", "key-1", "user:asha", AUTOPAY, "shop@mockbank",
              {**A, "amountPaise": 100})
    assert judge_debits(mock.run("autopay", [], []))[0]["reason"] == "frequency_unknown"
    assert [_reasons([{**A, "frequency": f}], [A]) for f in FREQUENCIES] == [[OK]] * 10


def test_two_grants_of_one_mandate_id_are_ambiguous() -> None:
    assert _reasons([A, A], [A]) == ["mandate_ambiguous"]
    assert _reasons([A, {**A, "granted": False}], [A]) == [OK]
    assert _reasons([A, B], [A]) == [OK]


def test_a_debit_is_judged_by_the_mandate_it_names() -> None:
    low = {**A, "maxAmountPaise": 99}
    assert _reasons([low, B], [A, B]) == ["amount_over_limit", OK]
    assert _reasons([A], [B]) == ["mandate_not_granted"]
    assert _reasons([{"umn": 7}], [{"umn": 7}]) == ["mandate_not_granted"]
    assert _reasons([{}], [{}]) == ["mandate_not_granted"]
