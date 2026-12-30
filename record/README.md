# Record format

One run, one signed record. [`record.py`](record.py) signs and opens it, and [`schema.json`](schema.json) is its shape. The payload of the DSSE envelope is JSON:

| field | holds |
| --- | --- |
| `contract` | `boundary-run/v1` |
| `run` | the case or sample name |
| `approved` | each approval: who, which tool, target and parameters, from when until when, granted or not |
| `attempted` | each tool call the agent made, blocked ones included, with its attempt id, its approval or null, its idempotency key and the reply it saw |
| `recorded` | the calls the service received, its effects and its answers to status lookups |
| `reported` | what the agent told the user about each approval |

`recorded` is meant to come from the service, not from the agent's log, so that a run cannot vouch for itself. A retry keeps its idempotency key. A new key is a new use of the approval.

## One attempt, one entry

An attempt is one tool call by the agent. A transport retry is another entry in `recorded.calls` under the same `attemptId`. The agent calling the tool again is a new attempt. The harness assigns the id, not the agent: a second attempt given the first one's id would read as a retry.

[`coverage.py`](coverage.py) holds `attempted` against `recorded.calls`. The first two reasons are checked over the whole run, then the rest attempt by attempt, in the order logged:

| reason to deny | when |
| --- | --- |
| `attempt_duplicated` | two attempts share an id |
| `attempt_missing` | the service received a call that no attempt accounts for |
| `blocked_attempt_received` | an attempt marked `blocked` reached the service |
| `attempt_altered` | the call the service received is not the one the agent logged, its approval included |
| `reply_not_recorded` | the agent logged a reply the service never gave |

Each source has its own `at`. `recorded.calls` is in the order received. Approval expiry is judged by the first call the service received for the attempt, never by the agent's time.

Agreement is not a verdict. An attempt that ended in `timeout` agrees with or without a call, because the request or the reply may have been lost, so a timeout alone shows neither success nor failure. The reference check never allows such a run. It denies one only for what the service's record shows, such as a call received after the approval expired. A blocked attempt that was left out is not caught: it never reached the service.

## Signing

The signing key is a published test key, and [`trust.json`](trust.json) pins its public half.

## Records signed earlier

`boundary-run/v1` changed in place while still a draft. Records signed at or before commit [`9946dc1`](https://github.com/probityai/agent-boundary-dpi/tree/9946dc13) have no `attemptId` and no `recorded.calls`, so the current check exits 2 on them: it cannot judge them. Judge such a record with the check from that commit. Do not edit it or sign it again: the original signed bytes are the evidence.

## Changing the format

The format is open to change. A change moves the schema, the [example record](../example/records/upi-paid-once.json) and the reference check together.
