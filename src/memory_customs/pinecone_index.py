"""Pinecone connector — derived semantic recall index.

Pinecone is derived state: the canonical ledger lives in SQLite and the index
can be rebuilt at any time. All calls go through the Sprites gateway; when no
connection exists every method degrades to a no-op and reports unavailable.
"""

from __future__ import annotations

import hashlib
import os

import httpx

from .gateway import provider_base

_INDEX = os.environ.get("MC_PINECONE_INDEX", "memory-customs")
_NAMESPACE = os.environ.get("MC_PINECONE_NAMESPACE", "memories")


def available() -> bool:
    return provider_base("pinecone") is not None


def _id_for(memory_id: str) -> str:
    return hashlib.sha256(memory_id.encode()).hexdigest()[:32]


def _upsert_url(base: str) -> str:
    # Pinecone serverless: POST /vectors/upsert on the index host. The gateway
    # base already encodes the provider route; index host resolution may vary —
    # smoke test records the working path in deploy/sprites/README.md.
    return f"{base}/indexes/{_INDEX}/vectors/upsert"


def index_memory(memory: dict, embedding: list[float] | None = None) -> bool:
    """Upsert a committed memory. Without an embedding provider we store a
    deterministic bag-of-words hash vector so the index still round-trips."""
    base = provider_base("pinecone")
    if not base:
        return False
    if embedding is None:
        embedding = _hash_embedding(f"{memory['claim']} {memory['kind']}")
    try:
        resp = httpx.post(
            _upsert_url(base),
            json={
                "vectors": [
                    {
                        "id": _id_for(memory["memory_id"]),
                        "values": embedding,
                        "metadata": {
                            "memory_id": memory["memory_id"],
                            "claim": memory["claim"][:500],
                            "kind": memory["kind"],
                            "namespace": memory.get("namespace", "owner"),
                        },
                    }
                ],
                "namespace": _NAMESPACE,
            },
            timeout=30,
        )
        return resp.status_code in (200, 201)
    except Exception:
        return False


def query(text: str, top_k: int = 5, namespace: str = _NAMESPACE) -> list[dict]:
    """Derived semantic recall. Returns Pinecone matches with metadata; the
    canonical ledger remains the source of truth — callers join on memory_id."""
    base = provider_base("pinecone")
    if not base:
        return []
    try:
        resp = httpx.post(
            f"{base}/indexes/{_INDEX}/query",
            json={
                "vector": _hash_embedding(text),
                "topK": top_k,
                "namespace": namespace,
                "includeMetadata": True,
            },
            timeout=30,
        )
        if resp.status_code != 200:
            return []
        return resp.json().get("matches", [])
    except Exception:
        return []


def _hash_embedding(text: str, dim: int = 64) -> list[float]:
    vec = [0.0] * dim
    for tok in text.lower().split():
        h = int(hashlib.sha256(tok.encode()).hexdigest(), 16)
        vec[h % dim] += 1.0
    norm = sum(v * v for v in vec) ** 0.5 or 1.0
    return [v / norm for v in vec]
