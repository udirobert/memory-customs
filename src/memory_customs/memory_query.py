"""Provenance-aware recall over the canonical ledger.

Lexical token overlap is deterministic and fully auditable; Pinecone's hosted
embeddings add a semantic pass whose hits are joined back to active ledger
memories — the ledger remains the source of truth and stale index entries can
never surface. Both signals are blended into one score.
"""

from __future__ import annotations

import hashlib
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime

from . import pinecone_index, recall_tuning, receipts
from .store import Store

_WORD_RE = re.compile(r"[a-z0-9]+")
_STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "what", "which", "who",
    "when", "where", "how", "do", "does", "did", "i", "me", "my", "we", "our",
    "you", "your", "it", "its", "to", "of", "in", "on", "for", "and", "or",
    "before", "talking", "talk", "about", "with", "should", "would", "could",
    "this", "that", "these", "those", "here", "there", "please", "explain",
    "site", "app", "page", "website", "service", "product", "work", "works",
}

_SEMANTIC_WEIGHT = 0.4
_SEMANTIC_ONLY_MIN = 0.5  # cosine floor for hits with no lexical overlap
# Omega's search is high-precision (unrelated/generic queries return nothing),
# but its raw scores are on an open-ended multi-signal scale, so they are
# normalised against the top hit of each result set. A hit with no lexical
# overlap must still reach half the strength of the best Omega hit to surface.
_OMEGA_ONLY_MIN_NORM = 0.5


@dataclass
class RecallHit:
    memory: dict
    score: float
    matched_terms: list[str]
    semantic: bool = False
    semantic_score: float = field(default=0.0)
    feedback: str | None = None
    omega: bool = False
    omega_score: float = field(default=0.0)


# Small, auditable synonym clusters canonicalised during tokenisation. This
# is deliberately tiny — it exists so that a fact stored in one natural frame
# ("I moved to Cairo") still answers the canonical question about that fact
# ("where do I live?"). Overlap scoring is unchanged; only the vocabulary is
# shared. Ambiguous words (called, home) are excluded on purpose.
_TERM_CANONICAL = {
    # residence cluster — moving somewhere IS living somewhere
    "reside": "live", "resides": "live", "residing": "live", "residence": "live",
    "lives": "live", "lived": "live", "living": "live",
    "moved": "live", "moving": "live", "relocated": "live", "relocating": "live",
    # naming cluster — "named" is nearly always naming in memory claims
    "named": "name",
}


def _terms(text: str) -> set[str]:
    return {
        _TERM_CANONICAL.get(w, w)
        for w in _WORD_RE.findall(text.lower())
        if w not in _STOPWORDS and len(w) > 2
    }


def question_signature(question: str | None) -> tuple[str, list[str]]:
    """Stable, privacy-preserving query signature for source feedback."""
    terms = sorted(_terms(question or ""))
    basis = (
        " ".join(terms)
        if terms
        else " ".join((question or "").lower().split())
    )
    if not basis:
        return "", []
    return hashlib.sha256(basis.encode()).hexdigest()[:16], terms


def _feedback_context(
    store: Store,
    question: str,
    namespace: str | None,
    weight: float = 1.0,
) -> tuple[dict[str, float], dict[str, str]]:
    """Turn persisted owner ratings into deterministic recall adjustments.

    Exact question signatures carry the full signal (an explicit
    'not relevant' removes that source for the same question); related
    questions are nudged with partial weight. Unqualified ratings (no
    question) move sources slightly in either direction."""
    q_hash, q_terms = question_signature(question)
    q_set = set(q_terms)
    adjustments: dict[str, float] = {}
    verdicts: dict[str, str] = {}
    for row in store.list_memory_feedback(namespace):
        verdict = row.get("verdict")
        if verdict not in {"relevant", "not_relevant"}:
            continue
        mid = row["memory_id"]
        row_hash = row.get("question_hash") or ""
        row_terms = set(row.get("question_terms") or [])
        exact = bool(q_hash and row_hash == q_hash)
        overlap = len(q_set & row_terms)
        related = bool(
            not exact
            and q_set
            and row_terms
            and (overlap >= 2 or overlap / max(len(q_set), 1) >= 0.5)
        )
        if exact:
            delta = 0.25 if verdict == "relevant" else -2.0
            verdicts[mid] = verdict
        elif related:
            delta = 0.1 if verdict == "relevant" else -0.45
            verdicts.setdefault(mid, verdict)
        elif not row_hash:
            delta = 0.03 if verdict == "relevant" else -0.2
        else:
            continue
        adjustments[mid] = adjustments.get(mid, 0.0) + delta * weight
    return adjustments, verdicts


def _recency_boost(approved_at: str, weight: float, now: datetime) -> float:
    if weight <= 0:
        return 0.0
    try:
        approved = datetime.fromisoformat(approved_at)
    except (TypeError, ValueError):
        return 0.0
    if approved.tzinfo is None:
        approved = approved.replace(tzinfo=UTC)
    age_days = max(0.0, (now - approved).total_seconds() / 86400)
    return weight * max(0.0, 1.0 - age_days / 180.0)


def _expiry_penalty(expires_at: str | None, weight: float, now: datetime) -> float:
    if weight <= 0 or not expires_at:
        return 0.0
    try:
        expires = datetime.fromisoformat(expires_at)
    except (TypeError, ValueError):
        return 0.0
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=UTC)
    days_left = (expires - now).total_seconds() / 86400
    if days_left <= 0:
        return -weight
    if days_left >= 14:
        return 0.0
    return -weight * (1.0 - days_left / 14.0)


def recall(
    store: Store,
    question: str,
    namespace: str | None = None,
    limit: int = 5,
    tuning: dict[str, float] | None = None,
    omega=None,
    meta: dict | None = None,
) -> list[RecallHit]:
    cfg = recall_tuning.normalize(tuning) if tuning is not None else recall_tuning.load(store)
    semantic_weight = cfg["semantic_weight"]
    now = datetime.now(UTC)
    mems = store.active_memories(namespace=namespace)
    by_id = {m["memory_id"]: m for m in mems}
    q_terms = _terms(question)
    # Generic questions like "what is this?" carry no query terms. Do not let
    # the semantic pass turn them into arbitrary matches from approved memory.
    if not q_terms:
        return []
    feedback_adjust, feedback_verdicts = _feedback_context(
        store, question, namespace, cfg["feedback_weight"]
    )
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

    # Semantic passes through the derived indexes. Only memories still
    # active in the ledger can surface — superseded/expired/other-namespace
    # entries are dropped at the join. Pinecone (hosted embeddings) and the
    # Omega Memory mirror are independent IO, so they run concurrently; one
    # Omega search is a node subprocess (~0.6s) and must not simply add to
    # Pinecone's network latency.
    def _pinecone_matches() -> list[dict]:
        try:
            return pinecone_index.query(question, top_k=10)
        except Exception:
            return []

    omega_enabled = bool(
        omega is not None
        and namespace
        and getattr(omega, "enabled", False)
    )

    def _omega_matches() -> tuple[list[dict], str | None]:
        if not omega_enabled:
            return [], None
        try:
            result = omega.search(namespace=namespace, text=question, limit=10)
            return list(result.get("results") or []), None
        except Exception as exc:
            return [], type(exc).__name__

    with ThreadPoolExecutor(max_workers=2) as pool:
        pine_future = pool.submit(_pinecone_matches)
        omega_future = pool.submit(_omega_matches)
        matches = pine_future.result()
        omega_results, omega_error = omega_future.result()

    omega_divergent = 0
    if omega_results:
        top_score = max(
            (float(r.get("score") or 0.0) for r in omega_results), default=0.0
        )
        for r in omega_results:
            mid = r.get("canonicalMemoryId")
            mem = by_id.get(mid or "")
            if not mem:
                # Omega returned a memory the canonical ledger no longer
                # holds active (forgotten, superseded, or never exported).
                # The join drops it — recall can never resurrect it — and
                # the drop is counted so divergence is visible evidence.
                omega_divergent += 1
                continue
            raw = float(r.get("score") or 0.0)
            norm = raw / top_score if top_score > 0 else 0.0
            hit = hits.get(mid)
            if hit:
                hit.score += semantic_weight * norm
                hit.omega = True
                hit.omega_score = raw
            elif norm >= _OMEGA_ONLY_MIN_NORM:
                hits[mid] = RecallHit(
                    memory=mem,
                    score=semantic_weight * norm,
                    matched_terms=[],
                    omega=True,
                    omega_score=raw,
                )
    if meta is not None:
        meta["omega"] = {
            "enabled": omega_enabled,
            "participated": bool(omega_results),
            "hits": len(omega_results),
            "divergent_dropped": omega_divergent,
            "error": omega_error,
        }

    for m in matches:
        mid = (m.get("metadata") or {}).get("memory_id")
        mem = by_id.get(mid)
        if not mem:
            continue
        sem = float(m.get("score") or 0.0)
        hit = hits.get(mid)
        if hit:
            hit.score += semantic_weight * sem
            hit.semantic = True
            hit.semantic_score = sem
        elif sem >= _SEMANTIC_ONLY_MIN:
            hits[mid] = RecallHit(
                memory=mem,
                score=semantic_weight * sem,
                matched_terms=[],
                semantic=True,
                semantic_score=sem,
            )

    for mid, adjust in feedback_adjust.items():
        hit = hits.get(mid)
        if hit is not None:
            hit.score += adjust
            hit.feedback = feedback_verdicts.get(mid)
    for hit in hits.values():
        mem = hit.memory
        hit.score += _recency_boost(mem.get("approved_at", ""), cfg["recency_weight"], now)
        hit.score += _expiry_penalty(mem.get("expires_at"), cfg["expiry_penalty"], now)
    ordered = sorted(
        (h for h in hits.values() if h.score > 0),
        key=lambda h: (-h.score, h.memory["approved_at"]),
    )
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
                "approved_by": m.get("approved_by") or "owner",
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
        return (
            "No approved memories matched. Nothing is remembered outside the "
            "approval authority path."
        )
    lines = []
    for h in hits:
        m = h.memory
        tag = " (semantic match)" if h.semantic and not h.matched_terms else ""
        lines.append(
            f"- {m['claim']}  [{m['kind']}]  (approved {m['approved_at'][:10]}, "
            f"source {m['source_hash'][:19]}…){tag}"
        )
    return "\n".join(lines)
