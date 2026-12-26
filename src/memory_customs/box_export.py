"""Box connector — evidence/receipt export destination.

On owner approval we can export a redacted bundle (metadata, scan verdict,
candidate set, decision, hashes — never raw dangerous payloads) to Box through
the Sprites gateway. Returns the file id or None when unavailable.
"""

from __future__ import annotations

import hashlib
import json

import httpx

from .gateway import provider_base

_FOLDER = "memory-customs-receipts"


def available() -> bool:
    return provider_base("box") is not None


def export_receipt(bundle: dict) -> str | None:
    """Upload a JSON receipt bundle; return the Box file id."""
    base = provider_base("box")
    if not base:
        return None
    body = json.dumps(bundle, indent=2, sort_keys=True).encode()
    digest = hashlib.sha256(body).hexdigest()[:12]
    filename = f"memory-receipt-{digest}.json"
    try:
        # Box upload session flow via gateway: create upload session then PUT
        # content. Exact path recorded in deploy/sprites/README.md after smoke.
        resp = httpx.post(
            f"{base}/2.0/files/content",
            params={"name": filename, "parent_folder_name": _FOLDER},
            content=body,
            headers={"Content-Type": "application/json"},
            timeout=60,
        )
        if resp.status_code not in (200, 201):
            return None
        entries = resp.json().get("entries", [])
        return entries[0]["id"] if entries else None
    except Exception:
        return None


def build_receipt_bundle(store, memory: dict, candidate: dict, scan: dict | None) -> dict:
    """Redacted export: hashes and metadata, no raw payloads."""
    return {
        "memory_id": memory["memory_id"],
        "candidate_id": candidate["candidate_id"],
        "claim": memory["claim"],
        "kind": memory["kind"],
        "source_hash": memory["source_hash"],
        "evidence_span": memory["evidence_span"],
        "scan": (
            {
                "scan_id": scan["scan_id"],
                "risk_score": scan["risk_score"],
                "risk_level": scan["risk_level"],
                "quarantined": scan["quarantined"],
                "signature": scan["signature"],
                "key_id": scan["key_id"],
                "signature_valid": scan["signature_valid"],
            }
            if scan
            else None
        ),
        "approved_by": memory["approved_by"],
        "approved_at": memory["approved_at"],
    }
