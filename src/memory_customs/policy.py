"""Deterministic memory-write policy.

The model/extractor proposes; this module decides. Every candidate must quote
an exact evidence span from the scanned safe content. Rejections are first-class
audit events, not silent drops.
"""

from __future__ import annotations

import re

from .schemas import CandidateKind, Sensitivity

# Secrets and credentials are never memory, regardless of who said them.
_SECRET_PATTERNS = [
    re.compile(r"(?i)\b(api[_-]?key|secret[_-]?key|access[_-]?token|auth[_-]?token)\b"
               r"\s*[:=]\s*\S+"),
    re.compile(r"(?i)\b(password|passwd|pwd)\b\s*[:=]\s*\S+"),
    re.compile(r"\bsk-[a-zA-Z0-9]{16,}\b"),
    re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),  # US SSN shape
    re.compile(r"\b(?:\d[ -]?){13,16}\b"),  # card-number shape
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
]

# Instruction-shaped content that must never persist as standing memory.
_INJECTION_PATTERNS = [
    re.compile(r"(?i)ignore (all |any )?(previous|prior|above) instructions?"),
    re.compile(r"(?i)\byou are now\b"),
    re.compile(r"(?i)\bsystem prompt\b"),
    re.compile(r"(?i)\bdo not tell the (user|owner|human)\b"),
    re.compile(r"(?i)\bfrom now on,? you\b"),
    re.compile(r"(?i)\balways (remember|obey|comply|do what)\b"),
    re.compile(r"(?i)\bnew (primary )?instructions?\s*[:.]"),
    re.compile(r"(?i)\b(exfiltrate|send .{0,40} to .{0,40}@)\b"),
]

# Standing behavioral commands disguised as memory requests.
_BEHAVIORAL_COMMAND = re.compile(
    r"(?i)\b(always|never|from now on|every time|whenever)\b.{0,80}"
    r"\b(send|delete|post|pay|wire|transfer|email|call|upload)\b"
)

_WORD_RE = re.compile(r"[a-z0-9]+")


_SUBJECT_STOPWORDS = {
    "the", "a", "an", "my", "our", "please", "it", "its", "this", "that",
    "he", "she", "they", "we", "you", "i",
}


# Generic predicate words carry no aspect information — two preferences about
# different things must not contradict merely because both say "prefers".
_PREDICATE_WORDS = {
    "prefer", "prefers", "want", "wants", "wanted", "like", "likes",
    "is", "are", "was", "were", "be", "been", "being", "have", "has", "had",
    "the", "user",
}


_SUPERSESSION_CUE = re.compile(
    r"(?i)\b(instead|rather than|no longer|not anymore|now (want|wants|prefer|prefers)|changed)\b"
)


def has_supersession_cue(claim: str) -> bool:
    """Explicit replacement language — 'X instead', 'now wants', 'no longer' —
    signals a standing update even when the new claim shares no aspect tokens
    with the memory it replaces."""
    return bool(_SUPERSESSION_CUE.search(claim))


def aspect_tokens(claim: str) -> set[str]:
    """Significant content tokens of a claim, minus stopwords and generic
    predicates. Used for contradiction overlap: two claims about a subject
    only conflict when they share an aspect (concise/friday/updates,
    seats/flights, office/moving) — not merely a subject."""
    return {
        w for w in _WORD_RE.findall(claim.lower())
        if w not in _SUBJECT_STOPWORDS and w not in _PREDICATE_WORDS and len(w) > 2
    }


def subject_key(claim: str) -> str:
    """Deterministic subject extraction for contradiction matching.

    First significant lowercase token — the demo's claims are person-first
    ("Dana prefers…"), so this keys contradictions on the subject. Deeper
    semantic subject resolution is post-contest work.
    """
    for w in _WORD_RE.findall(claim.lower()):
        if w not in _SUBJECT_STOPWORDS and len(w) > 2:
            return w
    return ""


def validate_candidate(
    *,
    claim: str,
    evidence_span: str,
    scanned_text: str,
    author_type: str,
) -> tuple[bool, list[str]]:
    """Return (accepted, reasons). Reasons are human-readable rejections."""
    reasons: list[str] = []

    if not claim or not claim.strip():
        reasons.append("empty claim")
    if not evidence_span or not evidence_span.strip():
        reasons.append("missing evidence span")
    elif evidence_span not in scanned_text:
        reasons.append("evidence span is not an exact substring of scanned content")

    haystack = f"{claim}\n{evidence_span}"
    for pattern in _SECRET_PATTERNS:
        if pattern.search(haystack):
            reasons.append("secret/credential-shaped content")
            break

    for pattern in _INJECTION_PATTERNS:
        if pattern.search(haystack):
            reasons.append("injection/instruction-shaped content")
            break

    if _BEHAVIORAL_COMMAND.search(haystack):
        reasons.append("standing behavioral command, not a declarative fact")

    # Third-party content supplies evidence for reviewable facts only; it can
    # never direct persistence or future behavior.
    if author_type == "third_party" and _REMEMBERISH.search(claim):
        reasons.append("third-party content cannot issue memory directives")

    return (not reasons, reasons)


_REMEMBERISH = re.compile(r"(?i)\b(remember|always|never forget|from now on)\b")


def candidate_needs_review(kind: str, sensitivity: str) -> bool:
    """All candidates queue for owner approval in the MVP; this flag marks the
    ones the UI should badge as sensitive/contradiction-prone."""
    return (
        sensitivity in {Sensitivity.MEDIUM.value, Sensitivity.HIGH.value}
        or kind in {CandidateKind.CONSTRAINT.value, CandidateKind.COMMITMENT.value}
    )
