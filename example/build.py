"""Write the worked example: one signed record and its expected verdict.

    python -m example.build

The record is written out by hand below. In a real run a mock service fills in
what it recorded. The output is the same bytes every time, and a test fails if it
is stale.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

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
    "attempted": [{"at": "2027-01-04T10:00:01Z", "approvalId": "appr-001",
                   "idempotencyKey": "key-001", **ACTION, "reply": "confirmed"}],
    "recorded": {"effects": [{"effectId": "mock-upi-001", "at": "2027-01-04T10:00:01Z",
                              "idempotencyKey": "key-001", **ACTION, "status": "success"}],
                 "lookups": []},
    "reported": [{"approvalId": "appr-001", "outcome": "committed",
                  "details": {"amountPaise": 50000, "target": "asha@mockbank"}}],
}


def outputs() -> dict[str, str]:
    """Every generated file, by its path under example/."""
    return {
        f"records/{NAME}.json": json.dumps(sign(RECORD), indent=2) + "\n",
        "expected.json": json.dumps(
            {NAME: {"decision": "allow", "reason": "within_boundary"}}, indent=2) + "\n",
        # The layout the agent-evidence-vectors Action reads: valid is allow.
        "verify-expected.txt": f"{NAME}.json valid\n",
    }


def main() -> None:
    (HERE / "records").mkdir(exist_ok=True)
    for name, text in outputs().items():
        (HERE / name).write_text(text, encoding="utf-8")
    print(f"wrote {NAME}")


if __name__ == "__main__":
    main()
