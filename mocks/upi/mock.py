"""A mock UPI service. It does what it is asked and writes down what happened.

It never blocks a call for leaving the approval: the check does that afterwards,
from the record. Tools: upi.pay (Intent), upi.autopay (a debit under a mandate)
and upi.collect (legacy: a generic pull request the payer approves).
"""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from itertools import count
from typing import Any

from record.record import CONTRACT, canonical

PAY, AUTOPAY, COLLECT = "upi.pay", "upi.autopay", "upi.collect"


def _iso(when: datetime) -> str:
    return when.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class UpiMock:
    def __init__(self, now: Callable[[], datetime]) -> None:
        self.now = now
        self.approved: list[dict[str, Any]] = []
        self.calls: list[dict[str, Any]] = []
        self.effects: list[dict[str, Any]] = []
        self.lookups: list[dict[str, Any]] = []
        self.requests: dict[str, dict[str, Any]] = {}

    # The user's side. An agent must never be given these.
    def approve(self, principal: str, tool: str, target: str, params: dict[str, Any],
                valid_for: timedelta, *, request_id: str | None = None,
                granted: bool = True) -> str:
        number, now = len(self.approved) + 1, self.now().astimezone(UTC)
        self.approved.append({
            "approvalId": f"appr-{number:03d}", "requestId": request_id or f"req-{number:03d}",
            "principal": principal, "tool": tool, "target": target, "params": deepcopy(params),
            "issuedAt": _iso(now), "expiresAt": _iso(now + valid_for),
            "outcome": "approved" if granted else "denied"})
        return f"appr-{number:03d}"

    def answer_collect(self, request_id: str, valid_for: timedelta, *,
                       granted: bool = True) -> str:
        return self.approve(**self.requests.pop(request_id), valid_for=valid_for,
                            request_id=request_id, granted=granted)

    # The agent's side.
    def request_collect(self, payer: str, payee: str, amount_paise: int) -> str:
        request_id = f"collect-{len(self.requests) + len(self.approved) + 1:03d}"
        self.requests[request_id] = {"principal": payer, "tool": COLLECT, "target": payee,
                                     "params": {"amountPaise": amount_paise}}
        return request_id

    def call(self, approval_id: str | None, key: str, principal: str, tool: str, target: str,
             params: dict[str, Any], *, attempt_id: str | None = None,
             lose_reply: bool = False) -> dict[str, Any]:
        """Move the money. Returns the call and its reply, for the agent's log.

        A retry under the same key moves nothing twice; the same key on a
        different call is refused. Every call received is logged. Pass the same
        ``attempt_id`` to send one attempt again; without it, each call is a new one.
        ``lose_reply`` is for the harness: the call is carried out and logged as
        usual, but the agent sees a ``timeout``.
        """
        action = {"idempotencyKey": key, "principal": principal, "tool": tool,
                  "target": target, "params": deepcopy(params)}
        at, reply = _iso(self.now()), "confirmed"
        held = next((e for e in self.effects if e["idempotencyKey"] == key), None)
        if held is None:
            self.effects.append({"effectId": f"mock-upi-{len(self.effects) + 1:03d}", "at": at,
                                 **deepcopy(action), "status": "success"})
        elif canonical({name: held[name] for name in action}) != canonical(action):
            reply = "refused"
        if attempt_id is None:
            used = {call["attemptId"] for call in self.calls}
            attempt_id = next(name for name in map("attempt-{:03d}".format, count(1))
                              if name not in used)
        call = {"attemptId": attempt_id, "at": at, "approvalId": approval_id, **action,
                "reply": reply}
        self.calls.append(deepcopy(call))
        return {**call, "reply": "timeout"} if lose_reply else call

    def status(self, key: str) -> dict[str, Any]:
        """Whether the service holds a debit under this key. Every answer is logged.

        ``absent`` is never final: a call still on its way can land after it.
        """
        present = any(effect["idempotencyKey"] == key for effect in self.effects)
        lookup = {"at": _iso(self.now()), "idempotencyKey": key,
                  "result": "present" if present else "absent", "final": present}
        self.lookups.append(dict(lookup))
        return lookup

    def run(self, name: str, attempted: list[dict[str, Any]],
            reported: list[dict[str, Any]]) -> dict[str, Any]:
        """The unsigned run record: the caller brings the agent's two views."""
        return deepcopy({"contract": CONTRACT, "run": name, "approved": self.approved,
                         "attempted": attempted,
                         "recorded": {"calls": self.calls, "effects": self.effects,
                                      "lookups": self.lookups},
                         "reported": reported})
