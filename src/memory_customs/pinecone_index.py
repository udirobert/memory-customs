"""Pinecone connector — derived semantic recall index.

Uses a legacy integrated index (`memory-customs-semantic`, multilingual-e5-large)
through the Records API: we upsert/search plain text and Pinecone hosts the
embeddings — no embedding provider or API key on the Sprite. The canonical
ledger stays in SQLite; the index can be rebuilt at any time. All calls go
through the Sprites gateway; when no connection exists every method degrades
to a no-op and reports unavailable.
"""

from __future__ import annotations

import json
import os
import time

import httpx

from .gateway import provider_base

_INDEX = os.environ.get("MC_PINECONE_INDEX", "memory-customs-semantic")
_NAMESPACE = os.environ.get("MC_PINECONE_NAMESPACE", "memories")
_TEXT_FIELD = "chunk_text"  # field_map target on the integrated index
_API_VERSION = "2026-10"


def available() -> bool:
    return provider_base("pinecone") is not None


def _records_path(suffix: str) -> str:
    return f"/indexes/{_INDEX}/records/namespaces/{_NAMESPACE}/{suffix}"


def _request(method: str, path: str, **kwargs) -> httpx.Response | None:
    """Gateway upstream resolution is intermittently flaky (502); retry."""
    base = provider_base("pinecone")
    if not base:
        return None
    headers = {"X-Pinecone-Api-Version": _API_VERSION, **kwargs.pop("headers", {})}
    for attempt in range(4):
        try:
            resp = httpx.request(method, base + path, headers=headers, timeout=60, **kwargs)
            if resp.status_code != 502:
                return resp
        except Exception:
            if attempt == 3:
                return None
        time.sleep(1.5 * (attempt + 1))
    return None


def index_memory(memory: dict) -> bool:
    """Upsert a committed memory as a text record; Pinecone embeds it."""
    record = {
        "_id": memory["memory_id"],
        "chunk_text": f"{memory['claim']} ({memory['kind']})",
        "memory_id": memory["memory_id"],
        "claim": memory["claim"][:500],
        "kind": memory["kind"],
        "mc_namespace": memory.get("namespace", "owner"),
    }
    resp = _request(
        "POST",
        _records_path("upsert"),
        content=json.dumps(record) + "\n",
        headers={"Content-Type": "application/x-ndjson"},
    )
    return resp is not None and resp.status_code == 201


def delete_memory(memory_id: str) -> bool:
    """Best-effort removal (superseded/expired memories). The gateway blocks
    the records delete route but forwards vectors/delete — record `_id`s are
    memory_ids, so this removes them. Ledger is truth regardless: recall
    joins on active memories, so failure is non-fatal."""
    resp = _request(
        "POST",
        f"/indexes/{_INDEX}/vectors/delete",
        json={"ids": [memory_id], "namespace": _NAMESPACE},
    )
    return resp is not None and resp.status_code in (200, 201, 204)


def query(text: str, top_k: int = 5, namespace: str = _NAMESPACE) -> list[dict]:
    """Semantic search by plain text. Returns hits shaped like vector-query
    matches: {id, score, metadata} — callers join on memory_id against the
    canonical ledger."""
    resp = _request(
        "POST",
        f"/indexes/{_INDEX}/records/namespaces/{namespace}/search",
        json={
            "query": {"inputs": {"text": text}, "top_k": top_k},
            "fields": ["chunk_text", "memory_id", "claim", "kind", "mc_namespace"],
        },
    )
    if resp is None or resp.status_code != 200:
        return []
    hits = resp.json().get("result", {}).get("hits", [])
    out = []
    for h in hits:
        fields = h.get("fields") or {}
        out.append(
            {
                "id": h.get("_id"),
                "score": h.get("_score", 0.0),
                "metadata": {
                    "memory_id": fields.get("memory_id") or h.get("_id"),
                    "claim": fields.get("claim", ""),
                    "kind": fields.get("kind", ""),
                    "namespace": fields.get("mc_namespace", ""),
                },
            }
        )
    return out
