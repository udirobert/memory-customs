"""Provenance-aware recall over the canonical ledger.

MVP recall is deterministic token overlap — good enough for the demo and, more
importantly, fully auditable. Pinecone serves as the derived semantic index;
the ledger stays the source of truth.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .store import Store

_WORD_RE = re.compile(r"[a-z0-9]+")
_STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "what", "which", "who",
    "when", "where", "how", "do", "does", "did", "i", "me", "my", "we", "our",
    "you", "your", "it", "its", "to", "of", "in", "on", "for", "and", "or",
    "before", "talking", "talk", "about", "with", "should", "would", "could",
}


@dataclass
class RecallHit:
    memory: dict
    score: float
    matched_terms: list[str]


def _terms(text: str) -> set[str]:
    return {w for w in _WORD_RE.findall(text.lower()) if w not in _STOPWORDS and len(w) > 2}


def recall(
    store: Store, question: str, namespace: str | None = None, limit: int = 5
) -> list[RecallHit]:
    q_terms = _terms(question)
    hits: list[RecallHit] = []
    for mem in store.active_memories(namespace=namespace):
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
            hits.append(RecallHit(memory=mem, score=score, matched_terms=sorted(overlap)))
    hits.sort(key=lambda h: (-h.score, h.memory["approved_at"]))
    return hits[:limit]


def format_answer(hits: list[RecallHit]) -> str:
    if not hits:
        return "No approved memories matched. Nothing is remembered without owner approval."
    lines = []
    for h in hits:
        m = h.memory
        lines.append(
            f"- {m['claim']}  [{m['kind']}]  (approved {m['approved_at'][:10]}, "
            f"source sha256:{m['source_hash'][:12]}…)"
        )
    return "\n".join(lines)
