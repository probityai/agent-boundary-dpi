# Verifier

Owner: Poulav.

**The piece.** A Rust verifier that reads one signed record and gives the verdict with no model involved.

**First step.** A binary that answers the [example record](../example/records/upi-paid-once.json) the way [`example/check.py`](../example/check.py) does.

**Issue.** [#5](https://github.com/probityai/agent-boundary-dpi/issues/5)

## The contract

`your-verifier <record.json>` prints one line, `{"decision": ..., "reason": ...}`, and exits 0 for allow, 1 for deny, and any other status when it cannot judge. It never allows a run it does not understand.

It checks the signature against [`record/trust.json`](../record/trust.json), never against a key the record brings. A bad signature is `signature_invalid`. The payload has the shape in [`record/schema.json`](../record/schema.json). Approval binding is defined by the [approval-binding](https://github.com/probityai/agent-evidence-vectors/tree/main/corpora/vectors-approval-binding) corpus, and runs whose outcome is uncertain by the [uncertain-effect](https://github.com/probityai/agent-evidence-vectors/tree/main/corpora/vectors-uncertain-effect) corpus.

The reference check covers one shape of run and refuses the rest. As cases land, the order of checks and the reason names are agreed in the open, case by case.
