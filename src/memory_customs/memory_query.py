"""Provenance-aware recall over the canonical ledger.

Lexical token overlap is deterministic and fully auditable; Pinecone's hosted
embeddings add a semantic pass whose hits are joined back to active ledger
memories — the ledger remains the source of truth and stale index entries can
never surface. Both signals are blended into one score.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import pinecone_index, receipts
from .store import Store

_WORD_RE = re.compile(r"[a-z0-9]+")
_STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "what", "which", "who",
    "when", "where", "how", "do", "does", "did", "i", "me", "my", "we", "our",
    "you", "your", "it", "its", "to", "of", "in", "on", "for", "and", "or",
    "before", "talking", "talk", "about", "with", "should", "would", "could",
}

_SEMANTIC_WEIGHT = 0.4
_SEMANTIC_ONLY_MIN = 0.5  # cosine floor for hits with no lexical overlap


@dataclass
class RecallHit:
    memory: dict
    score: float
    matched_terms: list[str]
    semantic: bool = False
    semantic_score: float = field(default=0.0)


def _terms(text: str) -> set[str]:
    return {w for w in _WORD_RE.findall(text.lower()) if w not in _STOPWORDS and len(w) > 2}


def recall(
    store: Store, question: str, namespace: str | None = None, limit: int = 5
) -> list[RecallHit]:
    mems = store.active_memories(namespace=namespace)
    by_id = {m["memory_id"]: m for m in mems}
    q_terms = _terms(question)
    hits: dict[str, RecallHit] = {}

    for mem in mems:
        m_terms = _terms(f"{mem['claim']} {mem['kind']}")
        # Prefix-tolerant overlap: "prefer" matches "prefers".
        overlap = {
            t
            for t in q_terms
            if any(t == m or (len(t) >= 4 and m.startswith(t)) or (len(m) >= 4 and t.startswith(m))
                   for m in m_terms)
        }
        # Kind-aware boost: deadline questions prefer deadline memories, etc.
        score = len(overlap) / max(len(q_terms), 1)
        if overlap:
            hits[mem["memory_id"]] = RecallHit(
                memory=mem, score=score, matched_terms=sorted(overlap)
            )

    # Semantic pass through the derived index. Only memories still active in
    # the ledger can surface — superseded/expired/other-namespace entries are
    # dropped at the join.
    try:
        matches = pinecone_index.query(question, top_k=10)
    except Exception:
        matches = []
    for m in matches:
        mid = (m.get("metadata") or {}).get("memory_id")
        mem = by_id.get(mid)
        if not mem:
            continue
        sem = float(m.get("score") or 0.0)
        hit = hits.get(mid)
        if hit:
            hit.score += _SEMANTIC_WEIGHT * sem
            hit.semantic = True
            hit.semantic_score = sem
        elif sem >= _SEMANTIC_ONLY_MIN:
            hits[mid] = RecallHit(
                memory=mem,
                score=_SEMANTIC_WEIGHT * sem,
                matched_terms=[],
                semantic=True,
                semantic_score=sem,
            )

    ordered = sorted(hits.values(), key=lambda h: (-h.score, h.memory["approved_at"]))
    return ordered[:limit]


PROFILE_GROUPS = [
    ("commitment", "Things you've committed to"),
    ("deadline", "Deadlines on your mind"),
    ("preference", "How you like things"),
    ("relationship", "People who matter"),
    ("constraint", "Rules you've set"),
    ("fact", "Facts you've approved"),
]


def profile_groups(store: Store, namespace: str | None = None) -> list[dict]:
    """'What I know about you' — approved memory grouped in second person,
    every entry carrying its evidence + approval date so the profile is
    inspectable and correctable (reject/supersede), never a hidden dossier."""
    mems = store.active_memories(namespace=namespace)
    groups = []
    for kind, title in PROFILE_GROUPS:
        items = [
            {
                "claim": m["claim"],
                "kind": m["kind"],
                "evidence_span": m["evidence_span"],
                "approved_at": m["approved_at"],
                "memory_id": m["memory_id"],
                "source_hash": m["source_hash"],
                "receipt_hash": receipts.proof_for_memory(store, m)["receipt_hash"],
                "verify_path": f"/receipt/{m['memory_id']}",
            }
            for m in mems
            if m["kind"] == kind
        ]
        if items:
            groups.append({"kind": kind, "title": title, "items": items})
    return groups


def format_chat_answer(hits: list[RecallHit]) -> str:
    """Agent-voice recall for chat: first person, claims verbatim, provenance
    as small print. (`/memory/query` keeps the exhaustive ledger format —
    the chat surface is where the agent *talks*.)"""
    if not hits:
        return (
            "I don't have an approved memory for that yet. Tell me once and "
            "I'll draft it for your approval — nothing sticks without your stamp."
        )
    lines = ["Here's what I remember — you approved each of these:"]
    for h in hits:
        m = h.memory
        lines.append(f"• {m['claim']}")
    prov = "; ".join(
        f"“{h.memory['evidence_span'][:60]}” (approved {h.memory['approved_at'][:10]}, "
        f"{h.memory['source_hash'][:12]}…)"
        for h in hits
    )
    lines.append(f"\nReceipts, if you want them: {prov}")
    return "\n".join(lines)


def format_answer(hits: list[RecallHit]) -> str:
    if not hits:
        return "No approved memories matched. Nothing is remembered without owner approval."
    lines = []
    for h in hits:
        m = h.memory
        tag = " (semantic match)" if h.semantic and not h.matched_terms else ""
        lines.append(
            f"- {m['claim']}  [{m['kind']}]  (approved {m['approved_at'][:10]}, "
            f"source {m['source_hash'][:19]}…){tag}"
        )
    return "\n".join(lines)
