"""Scoped, revocable agent access grants.

A grant is created by the owner in the control room and handed to one agent
as a bearer token. Only the token hash lives in the ledger; the raw token is
shown once. Every agent action records a hash-chained read receipt.
"""

from __future__ import annotations

import hashlib
import secrets

SCOPES = ("recall", "propose", "verify", "forget")

SCOPE_NOTES = {
    "recall": "read approved memories (with receipts)",
    "propose": "send notes to the owner's approval queue",
    "verify": "check a receipt against the ledger",
    "forget": "request that the owner forget a memory",
}

MCP_TOOLS = [
    {
        "name": "recall_memory",
        "description": (
            "Recall owner-approved memories for the grant namespace. Every call "
            "returns provenance and a ledger-backed read receipt."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "question": {"type": "string", "description": "What to recall."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 10, "default": 5},
            },
            "required": ["question"],
        },
    },
    {
        "name": "propose_memory",
        "description": (
            "Send a note through the scanned intake pipeline into the owner's "
            "approval queue. Never writes memory directly."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "The note to propose."},
            },
            "required": ["content"],
        },
    },
    {
        "name": "verify_receipt",
        "description": "Verify a memory receipt against the ledger and hash chain.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "memory_id": {"type": "string", "description": "Receipt / memory id."},
            },
            "required": ["memory_id"],
        },
    },
    {
        "name": "request_forget",
        "description": (
            "Ask the owner to forget one memory. This only queues the request; "
            "the owner must confirm in the control room."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "memory_id": {"type": "string", "description": "Memory id to forget."},
            },
            "required": ["memory_id"],
        },
    },
]

TOOL_SCOPES = {
    "recall_memory": "recall",
    "propose_memory": "propose",
    "verify_receipt": "verify",
    "request_forget": "forget",
}


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_token() -> tuple[str, str, str]:
    """Return (raw_token, token_hash, display_prefix)."""
    raw = f"mc_agent_{secrets.token_urlsafe(24)}"
    return raw, hash_token(raw), raw[:16] + "…"


def normalize_scopes(scopes: list[str]) -> list[str]:
    cleaned = sorted({s.strip().lower() for s in scopes if s and s.strip()})
    if not cleaned:
        raise ValueError("at least one scope is required")
    unknown = [s for s in cleaned if s not in SCOPES]
    if unknown:
        raise ValueError(f"unknown scope(s): {', '.join(unknown)}")
    return cleaned
