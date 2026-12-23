# UPI mock

Owner: Temitayo.

**The piece.** A mock UPI service on invented accounts, covering the flows the team wants to test, such as payments, collect requests and mandates. It does what it is asked and writes down what happened, so that a run cannot vouch for itself.

**What runs today.** [`mock.py`](mock.py) carries out calls in and out of bounds, and returns the run in the [record format](../../record/README.md).

| flow | tool | judged by |
| --- | --- | --- |
| Intent | `upi.pay` | [`example/check.py`](../../example/check.py) |
| AutoPay | `upi.autopay` | [`autopay.py`](autopay.py), with the `agent-payment-mandate/v1` reader |
| Collect (legacy) | `upi.collect` | [`example/check.py`](../../example/check.py) |

It refuses only an idempotency key reused for a different call. Collect is kept as one generic approval pull. The AutoPay reader runs without its signature rules, because signing belongs to the record layer. A frequency outside the closed list is rejected, but debits are not held to its interval yet.

**Issue.** [#1](https://github.com/probityai/agent-boundary-dpi/issues/1)
