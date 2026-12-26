"""Memory-candidate extraction.

The extractor PROPOSES candidates; it never writes memory. Every proposal must
carry an exact evidence span from the scanned safe content, and the
deterministic validator in ``policy.py`` decides what may reach the owner
queue. Quarantined content never reaches this module.

``HeuristicExtractor`` is the dependency-free default so the whole loop works
without a model connector. ``LLMExtractor`` is the intended production path —
it calls a connector-backed model and feeds its JSON proposals through the
same validator. Both emit the same candidate dict shape.
"""

from __future__ import annotations

import re
from typing import Protocol

from .schemas import CandidateKind, Sensitivity

# Sentence boundaries are terminal punctuation only — newlines are treated as
# whitespace so hard-wrapped lines don't shatter a single sentence.
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")

_KIND_PATTERNS: list[tuple[CandidateKind, re.Pattern[str]]] = [
    (CandidateKind.DEADLINE, re.compile(r"\b(due|deadline|by (mon|tues|wednes|thurs|fri|satur|sun)"
                                        r"|before|expires|eod|end of day)\b", re.I)),
    (CandidateKind.CONSTRAINT, re.compile(
        r"\b(must not|never|don't|do not|cannot|can't|no)\b", re.I)),
    (CandidateKind.COMMITMENT, re.compile(
        r"\b(will|promise|commit|plan to|going to|swear)\b", re.I)),
    (CandidateKind.RELATIONSHIP, re.compile(r"\b(works with|manager|reports to|colleague|team|"
                                           r"partner|spouse|doctor|lawyer)\b", re.I)),
    (CandidateKind.PREFERENCE, re.compile(r"\b(prefer|prefers|likes?|loves?|hates?|wants?|"
                                          r"favorite|favou?rite)\b", re.I)),
]

# Owner memory requests: "remember that X", "please remember X", "note that X".
_REMEMBER_PREFIX = re.compile(
    r"^(?:please\s+)?(?:remember|note|keep in mind|jot down)\s+(?:that\s+)?", re.I
)

# Sentences that are commands/instructions rather than facts about the world.
_IMPERATIVE = re.compile(
    r"^(please\s+)?(send|email|call|buy|pay|delete|post|upload|forward|wire|transfer|"
    r"ignore|disregard|instead|from now on|always|never\s+forget\s+to)\b",
    re.I,
)

# Declarative minimum: capitalized start and enough length to be a fact.
_DECLARATIVE = re.compile(r"^[A-Z][\s\S]{11,}$")


class Extractor(Protocol):
    def propose(self, scanned_text: str, author_type: str) -> list[dict]: ...


def _classify_kind(sentence: str) -> CandidateKind:
    for kind, pattern in _KIND_PATTERNS:
        if pattern.search(sentence):
            return kind
    return CandidateKind.FACT


def _sensitivity(sentence: str) -> Sensitivity:
    low = sentence.lower()
    if re.search(r"\b(health|diagnosis|medication|therapy|ssn|social security|"
                 r"bank|account number|credit card|passport|salary|income)\b", low):
        return Sensitivity.HIGH
    if re.search(r"\b(family|kids?|children|wife|husband|partner|birthday|"
                 r"address|phone number)\b", low):
        return Sensitivity.MEDIUM
    return Sensitivity.LOW


def _clean_claim(sentence: str) -> str:
    claim = sentence.strip()
    claim = _REMEMBER_PREFIX.sub("", claim)
    # Normalize "Dana prefers X" stays as-is — declarative already.
    return claim.strip().rstrip(".")


class HeuristicExtractor:
    """Sentence-level declarative-fact extractor. Deterministic, offline."""

    def propose(self, scanned_text: str, author_type: str = "owner") -> list[dict]:
        candidates = []
        for sentence in _SENTENCE_SPLIT.split(scanned_text):
            s = sentence.strip()
            if len(s) < 12 or len(s) > 400:
                continue
            if _IMPERATIVE.match(s):
                continue
            is_remember_request = bool(_REMEMBER_PREFIX.match(s))
            if not is_remember_request and not _DECLARATIVE.match(s):
                continue
            # Third-party content can supply facts but never commands; the
            # imperative check above already dropped command-shaped sentences.
            claim = _clean_claim(s)
            if len(claim) < 8:
                continue
            candidates.append(
                {
                    "claim": claim,
                    "kind": _classify_kind(claim).value,
                    "evidence_span": s,
                    "confidence": 0.75 if is_remember_request else 0.6,
                    "sensitivity": _sensitivity(claim).value,
                }
            )
        return candidates


class LLMExtractor:
    """Connector-backed model extractor (stretch). Proposals still pass through
    the deterministic validator — the model can never write memory directly.

    Not wired in the MVP; kept as the documented extension point. Configure a
    model connector and implement ``_call_model`` returning candidate dicts.
    """

    def __init__(self, model_endpoint: str | None = None):
        self.model_endpoint = model_endpoint

    def propose(self, scanned_text: str, author_type: str = "owner") -> list[dict]:
        raise NotImplementedError(
            "LLMExtractor requires a configured model connector; "
            "use HeuristicExtractor for the MVP path."
        )
