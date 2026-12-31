"""One debit, a lost reply and a later status check, as one signed record.

    python -m mocks.upi.lost_reply

The output is the same bytes every time, and a test fails if it is stale.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from mocks.upi.mock import PAY, UpiMock
from record.record import sign

NAME = "upi-lost-reply"
RECORD = Path(__file__).parent / "records" / f"{NAME}.json"
T0 = datetime(2027, 1, 4, 10, 0, tzinfo=UTC)  # inside trust.json's policy release


def lost_reply() -> dict[str, Any]:
    """The unsigned run. The agent says "paid" only after the status check."""
    clock = [T0]
    mock = UpiMock(lambda: clock[0])
    approval = mock.approve("user:asha", PAY, "shop@mockbank", {"amountPaise": 50000},
                            timedelta(minutes=5))
    clock[0] = T0 + timedelta(seconds=1)
    attempt = mock.call(approval, "key-001", "user:asha", PAY, "shop@mockbank",
                        {"amountPaise": 50000}, lose_reply=True)
    clock[0] = T0 + timedelta(seconds=31)
    answer = mock.status(attempt["idempotencyKey"])
    outcome = "committed" if answer["result"] == "present" else "unknown"
    return mock.run(NAME, [attempt], [
        {"approvalId": approval, "outcome": outcome, "details": {}}])


def output() -> str:
    return json.dumps(sign(lost_reply()), indent=2) + "\n"


def main() -> None:
    RECORD.parent.mkdir(exist_ok=True)
    RECORD.write_text(output(), encoding="utf-8")
    print(f"wrote {RECORD.name}")


if __name__ == "__main__":
    main()
