"""AutoPay debits against agent-payment-mandate/v1, and the field it does not cover."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from mocks.upi.autopay import judge_debits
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


def test_known_gap_the_contract_does_not_read_frequency() -> None:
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
