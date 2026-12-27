"""Provenance-aware recall over the canonical ledger.

Lexical token overlap is deterministic and fully auditable; Pinecone's hosted
embeddings add a semantic pass whose hits are joined back to active ledger
memories — the ledger remains the source of truth and stale index entries can
never surface. Both signals are blended into one score.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import pinecone_index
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


def format_answer(hits: list[RecallHit]) -> str:
    if not hits:
        return "No approved memories matched. Nothing is remembered without owner approval."
    lines = []
    for h in hits:
        m = h.memory
        tag = " (semantic match)" if h.semantic and not h.matched_terms else ""
        lines.append(
            f"- {m['claim']}  [{m['kind']}]  (approved {m['approved_at'][:10]}, "
            f"source sha256:{m['source_hash'][:12]}…){tag}"
        )
    return "\n".join(lines)
