"""Signed, revocable Memory Passports.

A passport is a point-in-time snapshot of owner-approved memories in one
namespace, signed with this deployment's Ed25519 issuer key. The bundle is
portable (claims + evidence + receipt hashes + signature + public key) and
the public /passport/{id} endpoint is authoritative for revocation/expiry
and for whether each claim is still active in the ledger.
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import json
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from . import receipts

PASSPORT_VERSION = "mc-passport/1"
KEY_FILENAME = "passport_ed25519.pem"


def _key_path(store) -> Path:
    return Path(store.path).resolve().parent / KEY_FILENAME


def load_or_create_key(store) -> tuple[Ed25519PrivateKey, str, str]:
    """Return (private_key, public_key_hex, key_id), creating the key once."""
    path = _key_path(store)
    if path.exists():
        private = serialization.load_pem_private_key(path.read_bytes(), password=None)
    else:
        private = Ed25519PrivateKey.generate()
        pem = private.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(pem)
        with contextlib.suppress(OSError):
            path.chmod(0o600)
    public = private.public_key()
    public_hex = public.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    ).hex()
    key_id = "mc-issuer-" + hashlib.sha256(public_hex.encode()).hexdigest()[:12]
    return private, public_hex, key_id


def public_key_info(store) -> dict:
    _, public_hex, key_id = load_or_create_key(store)
    return {"algorithm": "Ed25519", "key_id": key_id, "public_key": public_hex}


def _canonical(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def _signing_payload(bundle: dict) -> dict:
    return {k: v for k, v in bundle.items() if k not in {"signature", "payload_hash"}}


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def verify_bundle_signature(bundle: dict, trusted_public_hex: str | None = None) -> bool:
    """Verify the Ed25519 signature + payload hash of a passport bundle.

    Offline verification should always pass the issuer public key pinned from
    `/passport/pubkey` as `trusted_public_hex`; omitting it checks only that
    the bundle is self-consistent with its embedded key.
    """
    try:
        signature = base64.b64decode(bundle["signature"], validate=True)
        payload = _signing_payload(bundle)
        canonical = _canonical(payload)
        if bundle.get("payload_hash") != hashlib.sha256(canonical.encode()).hexdigest():
            return False
        raw = trusted_public_hex or bundle["issuer"]["public_key"]
        key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(raw))
        key.verify(signature, canonical.encode())
        return True
    except Exception:
        return False


def _passport_status(record: dict, now: str) -> str:
    if record.get("revoked_at"):
        return "revoked"
    if record.get("expires_at") and record["expires_at"] <= now:
        return "expired"
    return "active"


def issue_passport(
    store,
    *,
    namespace: str,
    purpose: str,
    expires_in_days: int,
    public_url: str,
    created_by: str | None = None,
) -> dict:
    now = datetime.now(UTC)
    expires_at = (now + timedelta(days=expires_in_days)).isoformat(timespec="seconds")
    private, public_hex, key_id = load_or_create_key(store)
    passport_id = "pass_" + uuid.uuid4().hex[:16]
    claims = []
    for memory in store.active_memories(namespace):
        proof = receipts.proof_for_memory(store, memory)
        event = proof["ledger_event"] or {}
        claims.append(
            {
                "memory_id": memory["memory_id"],
                "claim": memory["claim"],
                "kind": memory["kind"],
                "evidence_span": memory["evidence_span"],
                "approved_at": memory["approved_at"],
                "source_hash": memory["source_hash"],
                "receipt_id": memory["memory_id"],
                "receipt_hash": proof["receipt_hash"],
                "ledger_event_hash": event.get("hash", ""),
                "verify_url": f"{public_url}/receipt/{memory['memory_id']}",
            }
        )
    bundle = {
        "version": PASSPORT_VERSION,
        "passport_id": passport_id,
        "issued_at": now.isoformat(timespec="seconds"),
        "expires_at": expires_at,
        "namespace": namespace,
        "purpose": purpose,
        "claims": claims,
        "issuer": {
            "algorithm": "Ed25519",
            "key_id": key_id,
            "public_key": public_hex,
        },
        "revocation_url": f"{public_url}/passport/{passport_id}",
    }
    canonical = _canonical(bundle)
    bundle["payload_hash"] = hashlib.sha256(canonical.encode()).hexdigest()
    signature = private.sign(canonical.encode())
    bundle["signature"] = base64.b64encode(signature).decode()
    bundle_hash = hashlib.sha256(_canonical(bundle).encode()).hexdigest()
    store.create_passport(
        passport_id=passport_id,
        namespace=namespace,
        purpose=purpose,
        created_by=created_by,
        created_at=now.isoformat(timespec="seconds"),
        expires_at=expires_at,
        bundle=bundle,
        bundle_hash=bundle_hash,
        key_id=key_id,
        claims_count=len(claims),
    )
    store.event(
        "passport.issued",
        passport_id,
        {
            "passport_id": passport_id,
            "namespace": namespace,
            "purpose": purpose,
            "expires_at": expires_at,
            "claims_count": len(claims),
            "bundle_hash": bundle_hash,
            "key_id": key_id,
        },
    )
    return bundle


def list_passports(store) -> list[dict]:
    now = _now()
    out = []
    for record in store.list_passports():
        out.append(
            {
                "passport_id": record["passport_id"],
                "namespace": record["namespace"],
                "purpose": record["purpose"],
                "created_at": record["created_at"],
                "expires_at": record["expires_at"],
                "revoked_at": record["revoked_at"],
                "claims_count": record["claims_count"],
                "status": _passport_status(record, now),
                "verify_path": f"/passport/{record['passport_id']}",
            }
        )
    return out


def verify_passport(store, passport_id: str, public_url: str) -> dict:
    now = _now()
    chain = store.verify_chain()
    chain_summary = {
        "verified": chain["verified"],
        "count": chain["count"],
        "head": chain["head"],
    }
    record = store.get_passport(passport_id)
    if not record:
        return {
            "passport_id": passport_id,
            "found": False,
            "verified": False,
            "signature_valid": False,
            "status": "not_found",
            "issued_at": None,
            "expires_at": None,
            "purpose": None,
            "namespace": None,
            "claims": [],
            "claims_count": 0,
            "issuer": public_key_info(store),
            "chain": chain_summary,
            "verify_url": f"{public_url}/passport/{passport_id}",
        }

    try:
        bundle = json.loads(record["bundle"])
    except Exception:
        bundle = {}
    current_public = public_key_info(store)
    issuer = bundle.get("issuer") or {}
    signature_valid = (
        verify_bundle_signature(bundle, current_public["public_key"])
        and bundle.get("passport_id") == passport_id
        and issuer.get("key_id") == current_public["key_id"]
        and issuer.get("public_key") == current_public["public_key"]
        and hashlib.sha256(_canonical(bundle).encode()).hexdigest()
        == record["bundle_hash"]
    )
    status = _passport_status(record, now)
    claims_valid = False
    claims = bundle.get("claims") if isinstance(bundle.get("claims"), list) else []
    if status == "active" and signature_valid and chain["verified"]:
        claims_valid = True
        for claim in claims:
            check = receipts.verify(store, claim.get("memory_id", ""), public_url)
            if not (
                check["verified"]
                and check["active"]
                and check["status"] == "active"
                and check["receipt_hash"] == claim.get("receipt_hash")
                and check["claim"] == claim.get("claim")
            ):
                claims_valid = False
                break
    if status == "active" and not signature_valid:
        status = "invalid"
    elif status == "active" and not claims_valid:
        status = "stale"
    verified = bool(
        signature_valid and status == "active" and claims_valid and chain["verified"]
    )
    return {
        "passport_id": passport_id,
        "found": True,
        "verified": verified,
        "signature_valid": bool(signature_valid),
        "status": status,
        "issued_at": bundle.get("issued_at") or record["created_at"],
        "expires_at": bundle.get("expires_at") or record["expires_at"],
        "purpose": bundle.get("purpose") or record["purpose"],
        "namespace": bundle.get("namespace") or record["namespace"],
        "claims": claims if verified else [],
        "claims_count": len(claims),
        "issuer": bundle.get("issuer") or public_key_info(store),
        "chain": chain_summary,
        "verify_url": f"{public_url}/passport/{passport_id}",
    }
