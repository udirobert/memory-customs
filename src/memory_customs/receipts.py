"""Ledger-backed customs receipt proofs.

A downloadable receipt is a human-readable copy; the ledger is the source of
truth. The receipt hash binds the visible fields to the memory.committed event
hash, so anyone holding a receipt can compare its fingerprint against the
public verification endpoint.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime


def receipt_hash(memory: dict, ledger_event_hash: str) -> str:
    payload = {
        "receipt_id": memory["memory_id"],
        "claim": memory["claim"],
        "evidence_span": memory["evidence_span"],
        "source_hash": memory["source_hash"],
        "approved_at": memory["approved_at"],
        "ledger_event": ledger_event_hash,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(canonical.encode()).hexdigest()


def proof_for_memory(store, memory: dict) -> dict:
    event = store.memory_committed_event(memory["memory_id"])
    event_hash = event["hash"] if event else ""
    return {
        "receipt_hash": receipt_hash(memory, event_hash),
        "ledger_event": event,
    }


def _status(memory: dict, now: str) -> str:
    if memory.get("superseded_by") == "forgotten":
        return "forgotten"
    if memory.get("superseded_by"):
        return "superseded"
    if memory.get("expires_at") and memory["expires_at"] <= now:
        return "expired"
    return "active"


def verify(store, memory_id: str, public_url: str) -> dict:
    now = datetime.now(UTC).isoformat(timespec="seconds")
    chain = store.verify_chain()
    chain_summary = {
        "verified": chain["verified"],
        "count": chain["count"],
        "head": chain["head"],
    }
    verify_url = f"{public_url}/receipt/{memory_id}"
    memory = store.get_memory(memory_id)
    if not memory:
        return {
            "receipt_id": memory_id,
            "verified": False,
            "active": False,
            "status": "not_found",
            "claim": None,
            "evidence_span": None,
            "kind": None,
            "approved_at": None,
            "source_hash": None,
            "receipt_hash": None,
            "ledger_event": None,
            "chain": chain_summary,
            "verify_url": verify_url,
            "hash_matches": None,
        }

    event = store.memory_committed_event(memory_id)
    status = _status(memory, now)
    active = status == "active"
    verified = bool(event and chain["verified"] and _matches_event(memory, event))
    ledger_event = (
        {
            "event_id": event["event_id"],
            "ts": event["ts"],
            "hash": event["hash"],
            "prev_hash": event["prev_hash"],
        }
        if event
        else None
    )
    return {
        "receipt_id": memory_id,
        "verified": verified,
        "active": active,
        "status": status,
        # Fail closed: if the ledger chain or committed event cannot be
        # verified, withhold the claim/evidence even if the row looks active.
        "claim": memory["claim"] if active and verified else None,
        "evidence_span": memory["evidence_span"] if active and verified else None,
        "kind": memory["kind"] if active and verified else None,
        "approved_at": memory["approved_at"],
        "source_hash": memory["source_hash"],
        "receipt_hash": receipt_hash(memory, event["hash"] if event else ""),
        "ledger_event": ledger_event,
        "chain": chain_summary,
        "verify_url": verify_url,
        "hash_matches": None,
    }


def _matches_event(memory: dict, event: dict) -> bool:
    """The row must still match the fields recorded in its committed event,
    so tampering with a claim/evidence/hash fails verification instead of only
    changing the recomputed receipt hash."""
    payload = event.get("payload") or {}
    for key in ("claim", "evidence_span", "source_hash", "approved_at"):
        if key in payload and payload[key] != memory.get(key):
            return False
    return True
