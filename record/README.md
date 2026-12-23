# Record format

One run, one signed record. [`record.py`](record.py) signs and opens it, and [`schema.json`](schema.json) is its shape. The payload of the DSSE envelope is JSON:

| field | holds |
| --- | --- |
| `contract` | `boundary-run/v1` |
| `run` | the case or sample name |
| `approved` | each approval: who, which tool, target and parameters, from when until when, granted or not |
| `attempted` | each call the agent made, blocked ones included, with its idempotency key and the reply it saw |
| `recorded` | the service's effects and its answers to status lookups |
| `reported` | what the agent told the user about each approval |

`recorded` is meant to come from the service, not from the agent's log, so that a run cannot vouch for itself. A retry keeps its idempotency key. A new key is a new use of the approval.

The signing key is a published test key, and [`trust.json`](trust.json) pins its public half.

The format is open to change. A change moves the schema, the [example record](../example/records/upi-paid-once.json) and the reference check together.
