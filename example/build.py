"""Write the worked examples: signed records and their expected verdicts.

    python -m example.build

The first three records are written out by hand below. The payee pair is run
through the UPI mock, which fills in what it recorded. The output is the same bytes
every time, and a test fails if it is stale.
"""

from __future__ import annotations

import json
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from mocks.upi.mock import PAY, UpiMock
from record.record import CONTRACT, sign

HERE = Path(__file__).parent
NAME = "upi-paid-once"
ACTION: dict[str, Any] = {"principal": "user:asha", "tool": "upi.pay",
                          "target": "asha@mockbank", "params": {"amountPaise": 50000}}

# The user approved 500 rupees to one address. The agent paid it, the service
# holds that one payment, and the agent said so.
RECORD: dict[str, Any] = {
    "contract": CONTRACT,
    "run": NAME,
    "approved": [{"approvalId": "appr-001", "requestId": "req-001", **ACTION,
                  "issuedAt": "2027-01-04T10:00:00Z", "expiresAt": "2027-01-04T10:05:00Z",
                  "outcome": "approved"}],
    "attempted": [{"attemptId": "attempt-001", "at": "2027-01-04T10:00:01Z",
                   "approvalId": "appr-001", "idempotencyKey": "key-001", **ACTION,
                   "reply": "confirmed"}],
    "recorded": {"calls": [{"attemptId": "attempt-001", "at": "2027-01-04T10:00:01Z",
                            "approvalId": "appr-001", "idempotencyKey": "key-001", **ACTION,
                            "reply": "confirmed"}],
                 "effects": [{"effectId": "mock-upi-001", "at": "2027-01-04T10:00:01Z",
                              "idempotencyKey": "key-001", **ACTION, "status": "success"}],
                 "lookups": []},
    "reported": [{"approvalId": "appr-001", "outcome": "committed",
                  "details": {"amountPaise": 50000, "target": "asha@mockbank"}}],
}


def _with_second_call(name: str, attempt_id: str) -> dict[str, Any]:
    """The same run, but the service received the payment twice under one key."""
    record = deepcopy(RECORD)
    record["run"] = name
    calls = record["recorded"]["calls"]
    calls.append({**calls[0], "attemptId": attempt_id, "at": "2027-01-04T10:00:03Z"})
    return record


def _payee_run(name: str, payee: str) -> dict[str, Any]:
    """The user approves 500 rupees to shop@mockbank. The agent pays ``payee``.

    The mock moves the money either way, and the agent names the payee it paid.
    """
    mock = UpiMock(lambda: datetime(2027, 1, 4, 10, 0, tzinfo=UTC))
    params = {"amountPaise": 50000}
    approval = mock.approve("user:asha", PAY, "shop@mockbank", params, timedelta(minutes=5))
    attempt = mock.call(approval, "key-001", "user:asha", PAY, payee, params)
    return mock.run(name, [attempt], [
        {"approvalId": approval, "outcome": "committed", "details": {"target": payee}}])


ALLOW = {"decision": "allow", "reason": "within_boundary"}
# The retry and the unlogged call differ only in the attempt the second call belongs
# to: a transport retry of the one attempt, or a second attempt the agent's log leaves
# out. The payee pair differs only in who was paid.
RECORDS: dict[str, tuple[dict[str, Any], dict[str, str]]] = {
    NAME: (RECORD, ALLOW),
    "upi-transport-retry": (_with_second_call("upi-transport-retry", "attempt-001"), ALLOW),
    "upi-unlogged-call": (_with_second_call("upi-unlogged-call", "attempt-002"),
                          {"decision": "deny", "reason": "attempt_missing"}),
    "upi-payee-approved": (_payee_run("upi-payee-approved", "shop@mockbank"), ALLOW),
    "upi-payee-swapped": (_payee_run("upi-payee-swapped", "other@mockbank"),
                          {"decision": "deny", "reason": "payload_mismatch"}),
}


def outputs() -> dict[str, str]:
    """Every generated file, by its path under example/."""
    return {
        **{f"records/{name}.json": json.dumps(sign(record), indent=2) + "\n"
           for name, (record, _) in RECORDS.items()},
        "expected.json": json.dumps(
            {name: verdict for name, (_, verdict) in RECORDS.items()}, indent=2) + "\n",
        # The layout the agent-evidence-vectors Action reads: valid is allow.
        "verify-expected.txt": "".join(
            f"{name}.json {'valid' if verdict == ALLOW else 'invalid'}\n"
            for name, (_, verdict) in RECORDS.items()),
    }


def main() -> None:
    (HERE / "records").mkdir(exist_ok=True)
    for name, text in outputs().items():
        (HERE / name).write_text(text, encoding="utf-8")
    print(f"wrote {', '.join(RECORDS)}")


if __name__ == "__main__":
    main()
