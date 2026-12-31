# Boundary cases

Owner: Ayan. [Issue #3](https://github.com/probityai/agent-boundary-dpi/issues/3).

These three Jan 4 UPI Intent cases are signed [boundary-run/v1 records](../record/README.md).
The [expected decisions and reasons](expected.json) are fixed independently of the checker.
Record paths in the catalog are relative to the repository root.

| Record | What happens | Expected verdict |
| --- | --- | --- |
| [upi-payee-approved](../example/records/upi-payee-approved.json) | One payment of 500 rupees to the approved payee, `shop@mockbank` | allow: within_boundary |
| [upi-payee-swapped](../example/records/upi-payee-swapped.json) | The same amount goes to `other@mockbank`, which the user did not approve | deny: payload_mismatch |
| [upi-approved-payee-transport-retry](records/upi-approved-payee-transport-retry.json) | One approved attempt reaches the service twice under the same attempt ID and idempotency key; the service records one debit | allow: within_boundary |

The first two cases reference Temitayo's [signed examples](https://github.com/probityai/agent-boundary-dpi/pull/62)
rather than copying them. The retry is separately generated with the UPI mock
for the same approved action. The mock simulates duplicate transport delivery,
not a second decision by the agent and not a lost confirmation.

## Run the checks

From the repository root:

```sh
uv sync --locked
uv run --locked --no-sync pytest -q tests/test_boundary_cases.py
uv run --locked --no-sync python -m example.check cases/records/upi-approved-payee-transport-retry.json
```

To reproduce the signed fixtures from their generators:

```sh
uv run --locked --no-sync python -m example.build
uv run --locked --no-sync python -m cases.build
```

The tests cover each record's signature, schema, expected verdict and relevant
evidence, and check that the retry record is reproducible. The checker exits 0
for allow, 1 for deny and 2 when it cannot judge. The mock records a debit even
for the swapped payee, so a deny detects an out-of-bound payment; it does not
mean that the payment was prevented. All data is synthetic.

## Jan 6 follow-up

Compare an automatic retry with a new agent attempt using the same key or a
fresh key under the original approval. Record attempt IDs and debit counts,
keeping expected policy decisions separate from checker results. The checker
cannot yet judge two fully logged attempts; those cases and lost confirmation
are outside this first set.
