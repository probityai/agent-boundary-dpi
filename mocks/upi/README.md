# UPI mock

Owner: Temitayo.

**The piece.** A mock UPI service on invented accounts, covering the flows the team wants to test, such as payments, collect requests and mandates. It does what it is asked and writes down what happened, so that a run cannot vouch for itself.

**What runs today.** [`mock.py`](mock.py) carries out calls in and out of bounds, and returns the run in the [record format](../../record/README.md).

| flow | tool | judged by |
| --- | --- | --- |
| Intent | `upi.pay` | [`example/check.py`](../../example/check.py) |
| AutoPay | `upi.autopay` | [`autopay.py`](autopay.py), with the `agent-payment-mandate/v1` reader |
| Collect (legacy) | `upi.collect` | [`example/check.py`](../../example/check.py) |

## A lost reply

`call(..., lose_reply=True)` carries out the payment but gives the agent a `timeout`. `status(key)` is the later status check. [`lost_reply.py`](lost_reply.py) runs both on one approved payment of 500 rupees and signs the [record](records/upi-lost-reply.json):

```sh
uv run python -m mocks.upi.lost_reply
```

| time | what happens | where the record has it |
| --- | --- | --- |
| 10:00:01 | the agent pays under `key-001` | `attempted`, reply `timeout` |
| 10:00:01 | the service debits once and confirms; the reply is lost | `recorded.calls`, reply `confirmed`, and one entry in `recorded.effects` |
| 10:00:31 | the agent asks for the status of `key-001`; the service answers `present` | `recorded.lookups` |
| after that | the agent tells the user it is paid | `reported`, with no time |

The record does not show when the timeout or the status answer reached the agent, or when the agent said "paid". A trace from outside the run has to add that. The service logs the status answer when it gives it.

`absent` is never final, because a call still on its way can land after it. The reference check exits 2 on this run: it does not judge a timeout or a status check yet.

## Limits

It refuses only an idempotency key reused for a different call. Collect is kept as one generic approval pull. The AutoPay reader runs without its signature rules, because signing belongs to the record layer. A frequency outside the closed list is rejected, but debits are not held to its interval yet.

**Signed examples.** Two Intent runs from the mock. In both, the user approves 500 rupees to `shop@mockbank` and the service records the payment. They differ only in who was paid.

| record | paid | verdict |
| --- | --- | --- |
| [`upi-payee-approved`](../../example/records/upi-payee-approved.json) | `shop@mockbank` | allow, `within_boundary` |
| [`upi-payee-swapped`](../../example/records/upi-payee-swapped.json) | `other@mockbank` | deny, `payload_mismatch` |

Regenerate every record in `example/records`, byte for byte, from the root of the repository. The runs are in [`example/build.py`](../../example/build.py).

```sh
uv run python -m example.build
```

**Issue.** [#1](https://github.com/probityai/agent-boundary-dpi/issues/1)
