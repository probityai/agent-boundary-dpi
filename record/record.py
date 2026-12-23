"""One run, one signed record.

A record holds four views of a run: what the user approved, what the agent
attempted, what the service recorded and what the agent told the user. Its shape
is in schema.json. It is signed as a DSSE envelope. The signing key is derived
from a sentence published right here, so it is a test key: a good signature shows
the bytes are unchanged since signing, not who signed them.
"""

from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from jsonschema import Draft202012Validator

HERE = Path(__file__).parent
CONTRACT = "boundary-run/v1"
PAYLOAD_TYPE = "application/vnd.boundary-run+json"
TEST_KEY_SEED = b"team 16 pod synthetic test key, not a secret"
TRUST = json.loads((HERE / "trust.json").read_text(encoding="utf-8"))
SCHEMA = json.loads((HERE / "schema.json").read_text(encoding="utf-8"))


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def schema_errors(record: Any) -> list[str]:
    """Where a record departs from schema.json. Empty means it has the shape."""
    return [f"{error.json_path}: {error.message}"
            for error in Draft202012Validator(SCHEMA).iter_errors(record)]


def _pae(payload: bytes) -> bytes:
    kind = PAYLOAD_TYPE.encode()
    return b"DSSEv1 %d %s %d %s" % (len(kind), kind, len(payload), payload)


def sign(record: dict[str, Any], seed: bytes = TEST_KEY_SEED) -> dict[str, Any]:
    key = Ed25519PrivateKey.from_private_bytes(hashlib.sha256(seed).digest())
    payload = canonical(record)
    return {"payloadType": PAYLOAD_TYPE, "payload": base64.b64encode(payload).decode(),
            "signatures": [{"keyid": TRUST["recordKeyId"],
                            "sig": base64.b64encode(key.sign(_pae(payload))).decode()}]}


def open_record(envelope: dict[str, Any]) -> Any:
    """The record inside an envelope signed by the trusted key, or None.

    The key comes from trust.json and never from the envelope.
    """
    public = Ed25519PublicKey.from_public_bytes(base64.b64decode(TRUST["recordPublicKey"]))
    try:
        if envelope["payloadType"] != PAYLOAD_TYPE:
            return None
        payload = base64.b64decode(envelope["payload"], validate=True)
        public.verify(base64.b64decode(envelope["signatures"][0]["sig"], validate=True),
                      _pae(payload))
    except (InvalidSignature, KeyError, IndexError, TypeError, ValueError):
        return None
    return json.loads(payload)
