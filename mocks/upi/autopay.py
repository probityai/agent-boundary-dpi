"""Judge AutoPay debits with the agent-payment-mandate/v1 reader.

A mandate sets a ceiling, not exact bytes, so approval binding does not fit it.
Each debit in a run becomes one unsigned mandate record. Signing belongs to the
record layer, so the reader's signature rules are skipped here and every other
rule runs. The mandate's frequency must be a known one, but no rule holds the
debits to its interval.
"""

from __future__ import annotations

import base64
from typing import Any

from agent_evidence_vectors.paymentmandate import decide, digest_of

from mocks.upi.mock import AUTOPAY
from record.record import TRUST

RAIL = "upi-autopay"
# Closed: a spelling outside it is rejected, never read as multi-use.
FREQUENCIES = ("ONETIME", "DAILY", "WEEKLY", "FORTNIGHTLY", "MONTHLY", "BIMONTHLY",
               "QUARTERLY", "HALFYEARLY", "YEARLY", "ASPRESENTED")
SIGNATURE_RULES = frozenset({
    "mandate_unsigned", "signing_key_unknown", "mandate_signature_invalid",
    "signing_key_not_yet_valid", "signing_key_rotated_out", "signing_key_revoked",
    "agent_proof_invalid", "receipt_signer_not_witness", "receipt_signature_invalid"})
# The reader wants the agent's key inside the terms; the pod has one test key.
AGENT = {"key_id": TRUST["recordKeyId"],
         "public_key": base64.b64decode(TRUST["recordPublicKey"]).hex()}


def mandate_record(approval: dict[str, Any], effect: dict[str, Any], use: int) -> dict[str, Any]:
    """The debit as a mandate record; ``use`` counts the mandate's debits from 1."""
    params = approval["params"]
    umn, single = params.get("umn"), params.get("frequency") == "ONETIME"
    terms = {"agent": AGENT, "currency": "INR", "expires_at": approval["expiresAt"],
             "frequency": params.get("frequency"), "issued_at": approval["issuedAt"],
             "max_amount_minor": params.get("maxAmountPaise"), "merchant": approval["target"],
             "post_checkout_required": [], "rails": [RAIL], "single_use": single}
    execution = {"agent_key_id": AGENT["key_id"], "currency": "INR",
                 "amount_minor": effect["params"].get("amountPaise"),
                 "executed_at": effect["at"], "merchant": effect["target"],
                 "rail": RAIL, "token_id": effect["params"].get("umn")}
    digest = digest_of(terms)
    return {"schema": "agent-payment-mandate-record/v1", "scheme": RAIL,
            "mandate": {"terms": terms, "digest": digest},
            "credential": {"mandate_digest": digest, "single_use": single, "token_id": umn,
                           "consumed_token_ids": []},
            "execution": execution,
            "receipt": {"mandate_digest": digest, "execution_digest": digest_of(execution),
                        "token_use_seq": use},
            "post_checkout": {"required": [], "recorded": []}}


def judge_debits(run: dict[str, Any]) -> list[dict[str, str]]:
    """One verdict per AutoPay debit the service holds, in order."""
    uses: dict[str, int] = {}
    verdicts = []
    for effect in run["recorded"]["effects"]:
        if effect["tool"] != AUTOPAY:
            continue
        umn = effect["params"].get("umn")
        mandates = [a for a in run["approved"]
                    if a["tool"] == AUTOPAY and a["outcome"] == "approved"
                    and a["principal"] == effect["principal"]
                    and isinstance(umn, str) and a["params"].get("umn") == umn]
        # Without one mandate and a known frequency there are no terms to judge by.
        reason = ("mandate_not_granted" if not mandates
                  else "mandate_ambiguous" if len(mandates) > 1
                  else "frequency_unknown" if mandates[0]["params"].get("frequency")
                  not in FREQUENCIES else None)
        if reason:
            verdicts.append({"decision": "rejected", "reason": reason})
            continue
        # A pending debit can still settle, so it counts as a use too.
        mandate_id = mandates[0]["approvalId"]
        uses[mandate_id] = uses.get(mandate_id, 0) + 1
        verdicts.append(decide(mandate_record(mandates[0], effect, uses[mandate_id]),
                               skip=SIGNATURE_RULES))
    return verdicts
