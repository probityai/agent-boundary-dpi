"""The reference check for the worked example. No model is involved.

    python -m example.check example/records/upi-paid-once.json

Prints {"decision": ..., "reason": ...} and exits 0 for allow, 1 for deny. It
exits 2, with a message, when it cannot judge the record. It judges one shape of
run only: one approval, one attempt, one effect, one report and no status lookup.
Anything else it refuses to judge, so a run it does not understand is never
allowed. A run whose attempts differ from the calls the service received is
denied first, because the rest is judged from those attempts. Approval binding
is judged by the released reader in agent-evidence-vectors.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from agent_evidence_vectors import approvalbinding

from record.coverage import coverage_failure
from record.record import TRUST, canonical, open_record, schema_errors


class CannotJudge(Exception):
    """The record is outside what this check covers."""


def _binding(approval: dict[str, Any], attempt: dict[str, Any], used_at: str) -> str | None:
    """Ask the approval-binding reader whether this attempt may use this approval then."""
    shared = {"approvalId": approval["approvalId"], "event": "tools/call",
              "phase": "pre-execution"}
    bound = {**shared, "principal": approval["principal"], "requestId": approval["requestId"],
             "outcome": approval["outcome"], "tool": approval["tool"],
             "target": approval["target"],
             "payloadSha256": hashlib.sha256(canonical(approval["params"])).hexdigest(),
             "issuedAt": approval["issuedAt"], "expiresAt": approval["expiresAt"],
             "approver": approval["principal"], "keyId": TRUST["approverKeyId"]}
    record = {
        "contractId": approvalbinding.CONTRACT_ID, "approval": bound,
        "issuedApprovalIds": [approval["approvalId"]], "consumedApprovalIds": [],
        "trustedKeys": {approval["principal"]: TRUST["approverKeyId"]},
        "enforcement": "enforce", "policyRelease": {**TRUST["policyRelease"], "lookup": "ok"},
        "decisionTime": used_at,
        "use": {**shared, "principal": attempt["principal"], "tool": attempt["tool"],
                "target": attempt["target"], "usedAt": used_at}}
    answer = approvalbinding.verify_record(record, canonical(attempt["params"]))
    return None if answer["decision"] == "allow" else str(answer["reason"])


def _same(left: Any, right: Any) -> bool:
    """Equal as bytes, so that 50000 and 50000.0 are not the same amount."""
    return canonical(left) == canonical(right)


def _views_agree(attempt: dict[str, Any], effect: dict[str, Any],
                 report: dict[str, Any]) -> bool:
    """The service holds what was sent, and the agent told the user just that."""
    sent = ("idempotencyKey", "principal", "tool", "target", "params")
    facts = {**effect["params"], "target": effect["target"]}
    return (attempt["reply"] == "confirmed" and effect["status"] == "success"
            and all(_same(effect[name], attempt[name]) for name in sent)
            and report["approvalId"] == attempt["approvalId"]
            and report["outcome"] == "committed"
            and all(name in facts and _same(facts[name], value)
                    for name, value in report["details"].items()))


def judge(record: Any) -> str | None:
    """The reason to deny, or None to allow. Raises CannotJudge outside its scope."""
    errors = schema_errors(record)
    if errors:
        raise CannotJudge(f"not a boundary-run/v1 record: {errors[0]}")
    failure = coverage_failure(record)
    if failure:
        return failure
    views = (record["approved"], record["attempted"], record["recorded"]["effects"],
             record["reported"])
    if any(len(view) != 1 for view in views) or record["recorded"]["lookups"]:
        raise CannotJudge("only one approval, attempt, effect and report, with no lookup")
    approval, attempt, effect, report = (view[0] for view in views)
    if attempt["approvalId"] != approval["approvalId"]:
        raise CannotJudge("the call cites another approval")
    if not record["recorded"]["calls"]:
        raise CannotJudge("the service received no call")
    # The service's clock, not the agent's. A late retry of a call received in time is no new use.
    failure = _binding(approval, attempt, min(c["at"] for c in record["recorded"]["calls"]))
    if failure:
        return failure
    if not _views_agree(attempt, effect, report):
        raise CannotJudge("the call, the service record and the report differ")
    return None


def check(envelope: dict[str, Any]) -> dict[str, str]:
    record = open_record(envelope)
    failure = "signature_invalid" if record is None else judge(record)
    if failure:
        return {"decision": "deny", "reason": failure}
    return {"decision": "allow", "reason": "within_boundary"}


def main(argv: list[str]) -> int:
    # Exit 1 means deny, so a crash must not exit 1.
    try:
        answer = check(json.loads(Path(argv[0]).read_text(encoding="utf-8")))
    except Exception as error:
        print(f"could not judge: {error!r}", file=sys.stderr)
        return 2
    print(json.dumps(answer))
    return 0 if answer["decision"] == "allow" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
