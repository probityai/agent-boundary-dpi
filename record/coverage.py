"""Hold the agent's list of attempts against the calls the service received.

An attempt is one tool call by the agent. Sending it again below the agent, as a
transport retry, adds a call under the same attempt. The agent calling the tool
again is a new attempt, even under the same idempotency key.

A blocked attempt never reaches the service, so nothing here shows that one was
left out. That takes a trace of the agent's tool calls from outside the run.
"""

from __future__ import annotations

from typing import Any

from record.record import canonical

SENT = ("approvalId", "idempotencyKey", "principal", "tool", "target", "params")


def _sent(entry: dict[str, Any]) -> bytes:
    return canonical({name: entry[name] for name in SENT})


def coverage_failure(record: dict[str, Any]) -> str | None:
    """Why the two sources disagree, or None. The record must fit schema.json.

    None says only that they agree. It is not a verdict on the run.
    """
    attempts = {attempt["attemptId"]: attempt for attempt in record["attempted"]}
    if len(attempts) != len(record["attempted"]):
        return "attempt_duplicated"
    received: dict[str, list[dict[str, Any]]] = {}
    for call in record["recorded"]["calls"]:
        received.setdefault(call["attemptId"], []).append(call)
    if received.keys() - attempts.keys():
        return "attempt_missing"
    for attempt_id, attempt in attempts.items():
        calls = received.get(attempt_id, [])
        if attempt["reply"] == "blocked" and calls:
            return "blocked_attempt_received"
        if any(_sent(call) != _sent(attempt) for call in calls):
            return "attempt_altered"
        # On a timeout the agent saw no reply, whether or not the call arrived.
        if (attempt["reply"] not in ("blocked", "timeout")
                and all(call["reply"] != attempt["reply"] for call in calls)):
            return "reply_not_recorded"
    return None
