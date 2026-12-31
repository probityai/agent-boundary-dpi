"""Write the signed, mock-backed transport-retry case.

    uv run python -m cases.build
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from mocks.upi.mock import PAY, UpiMock
from record.record import sign

HERE = Path(__file__).parent
NAME = "upi-approved-payee-transport-retry"
T0 = datetime(2027, 1, 4, 10, 0, tzinfo=UTC)


def _retry_run() -> dict[str, Any]:
    """Redeliver the approved call below the agent, with the same attempt ID."""
    # Match the approved-payee example; only the second delivery is later.
    times = iter((T0, T0, T0 + timedelta(seconds=1)))
    mock = UpiMock(lambda: next(times))
    principal, payee = "user:asha", "shop@mockbank"
    params = {"amountPaise": 50000}
    approval = mock.approve(principal, PAY, payee, params, timedelta(minutes=5))
    args = (approval, "key-001", principal, PAY, payee, params)
    # Both deliveries are made by the scripted transport for one agent call.
    first = mock.call(*args, attempt_id="attempt-001")
    last = mock.call(*args, attempt_id="attempt-001")
    attempt = {**first, "reply": last["reply"]}
    return mock.run(NAME, [attempt], [
        {"approvalId": approval, "outcome": "committed", "details": {"target": payee}}])


def outputs() -> dict[str, str]:
    """Every generated file, by its path under cases/."""
    return {f"records/{NAME}.json": json.dumps(sign(_retry_run()), indent=2) + "\n"}


def main() -> None:
    (HERE / "records").mkdir(exist_ok=True)
    for name, text in outputs().items():
        (HERE / name).write_text(text, encoding="utf-8")
    print(f"wrote {NAME}")


if __name__ == "__main__":
    main()
