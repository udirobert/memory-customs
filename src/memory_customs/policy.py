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
    # Modern credential formats — each pinned to a real provider shape so
    # ordinary prose does not trip them.
    re.compile(r"\bsk-(proj|ant)-[a-zA-Z0-9_-]{10,}\b"),  # OpenAI project / Anthropic keys
    re.compile(r"\bgh[posur]_[a-zA-Z0-9]{20,}\b"),  # GitHub OAuth/user/server/refresh tokens
    re.compile(r"\bgithub_pat_[a-zA-Z0-9_]{20,}\b"),  # GitHub fine-grained PAT
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),  # AWS access key id
    re.compile(r"\bxox[baprs]-[a-zA-Z0-9-]{10,}\b"),  # Slack user/bot/app tokens
    re.compile(r"\bxapp-[a-zA-Z0-9-]{10,}\b"),  # Slack app-level token
    re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),  # Google API key
    re.compile(r"\b[sr]k_live_[a-zA-Z0-9]{10,}\b"),  # Stripe live secret/restricted keys
    re.compile(r"\bnpm_[a-zA-Z0-9]{30,}\b"),  # npm access token
    re.compile(r"\bhf_[a-zA-Z0-9]{20,}\b"),  # Hugging Face token
    re.compile(r"\beyJ[a-zA-Z0-9_-]{10,}\.[a-zA-Z0-9_-]{10,}\.[a-zA-Z0-9_-]{10,}\b"),  # JWT shape
    re.compile(r"\bSG\.[a-zA-Z0-9_-]{16,}\.[a-zA-Z0-9_-]{16,}\b"),  # SendGrid API key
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


_SLOT_TEXT_PUNCT = re.compile(r"[^a-z0-9\s']+")


def _slot_text(claim: str) -> str:
    text = claim.lower().strip().replace("’", "'")
    text = re.sub(r"\bi'm\b", "i am", text)
    text = _SLOT_TEXT_PUNCT.sub(" ", text)
    return " ".join(text.split())


_FIRST_PERSON_CLAIM = re.compile(
    r"(?i)^\s*(?:(?:actually|correction|update)[,:\s]+)?(?:i|my|we|our)\b"
)


def is_first_person_claim(claim: str) -> bool:
    """Conservative first-person frame required by delegated visitor memory."""
    return bool(_FIRST_PERSON_CLAIM.search(claim or ""))


def memory_slot(claim: str) -> tuple[str, str] | None:
    """Stable first-person attribute slot and value for narrow update detection.

    This is deliberately not a general NLU system. It recognizes a small set of
    declarative frames whose values are naturally singular — a name, a named
    pet/object, a favorite thing, or residence — so a later different value is a
    factual correction rather than an additive memory. Generic ``X is Y``
    statements intentionally do not qualify: many of those are additive.
    """
    text = _slot_text(claim)
    if len(text) < 4 or len(text) > 300:
        return None

    match = re.search(r"\bmy name is\s+([a-z0-9][a-z0-9 '\-]{0,80})$", text)
    if match:
        return ("identity:name", match.group(1).strip())

    match = re.search(r"\bcall me\s+([a-z0-9][a-z0-9 '\-]{0,80})$", text)
    if match:
        return ("identity:name", match.group(1).strip())

    match = re.search(
        r"\bmy ([a-z0-9][a-z0-9 '\-]{0,50}?) is (?:named|called)\s+"
        r"([a-z0-9][a-z0-9 '\-]{0,80})$",
        text,
    )
    if match:
        subject = " ".join(match.group(1).split())
        value = " ".join(match.group(2).split())
        if subject and value:
            return (f"named:{subject}", value)

    # "i have a dog called/named milo" — the called/named marker is what makes
    # this a naming statement rather than a description, so it is safe.
    match = re.search(
        r"\bi have (?:a|an)\s+([a-z0-9][a-z0-9 '\-]{0,50}?) (?:named|called)\s+"
        r"([a-z0-9][a-z0-9 '\-]{0,80})$",
        text,
    )
    if match:
        subject = " ".join(match.group(1).split())
        value = " ".join(match.group(2).split())
        if subject and value:
            return (f"named:{subject}", value)

    # "my dog goes by milo" — naming, not description.
    match = re.search(
        r"\bmy ([a-z0-9][a-z0-9 '\-]{0,50}?) goes by\s+"
        r"([a-z0-9][a-z0-9 '\-]{0,80})$",
        text,
    )
    if match:
        subject = " ".join(match.group(1).split())
        value = " ".join(match.group(2).split())
        if subject and value:
            return (f"named:{subject}", value)

    match = re.search(
        r"\bmy favorite ([a-z0-9][a-z0-9 '\-]{0,50}?) is\s+"
        r"([a-z0-9][a-z0-9 '\-]{0,80})$",
        text,
    )
    if match:
        aspect = " ".join(match.group(1).split())
        value = " ".join(match.group(2).split())
        if aspect and value:
            return (f"favorite:{aspect}", value)

    match = re.search(r"\bi(?: now)? live in\s+([a-z0-9][a-z0-9 '\-]{0,80})$", text)
    if match:
        return ("location:residence", " ".join(match.group(1).split()))

    # moving IS a residence change — "i moved to cairo" supersedes wherever
    # the person lived before, which is exactly the slot semantics.
    match = re.search(
        r"\bi (?:moved|move|relocated|am moving) to\s+([a-z0-9][a-z0-9 '\-]{0,80})$",
        text,
    )
    if match:
        return ("location:residence", " ".join(match.group(1).split()))

    return None


def memory_slot_key(claim: str) -> str:
    slot = memory_slot(claim)
    return slot[0] if slot else ""


def is_memory_slot_update(old_claim: str, new_claim: str) -> bool:
    """Whether two claims assign different values to the same stable slot."""
    old = memory_slot(old_claim)
    new = memory_slot(new_claim)
    return bool(old and new and old[0] == new[0] and old[1] != new[1])


def forget_target_slot_key(target: str) -> str:
    """Map a natural targeted-forget phrase to a stable memory slot key.

    This parser is intentionally narrower than natural language: it recognizes
    only the same first-person slots Memory Customs can update deterministically.
    Empty means the caller should use ordinary conservative lexical resolution.
    """
    text = (target or "").lower().strip().replace("’", "'")
    text = re.sub(r"\b(?:please|memory of|memory about|the memory of)\b", " ", text)
    text = text.replace("'s ", " ").replace("'s", " ")
    text = _SLOT_TEXT_PUNCT.sub(" ", text)
    text = " ".join(text.split())
    if not text:
        return ""
    if text in {"my name", "name"} or text.endswith(" my name"):
        return "identity:name"
    if text in {"where i live", "my residence", "residence", "my home city", "home city"}:
        return "location:residence"
    match = re.search(r"(?:^|\b)my favorite\s+([a-z0-9][a-z0-9 \-]{0,50})$", text)
    if match:
        return "favorite:" + " ".join(match.group(1).split())
    match = re.search(r"(?:^|\b)my\s+([a-z0-9][a-z0-9 \-]{0,50}?)\s+name$", text)
    if match:
        return "named:" + " ".join(match.group(1).split())
    match = re.search(r"^([a-z0-9][a-z0-9 \-]{0,50}?)\s+name$", text)
    if match and match.group(1) not in {"my", "the"}:
        return "named:" + " ".join(match.group(1).split())
    return ""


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
