"""Basic public-wall moderation for attacker-submitted text.

The Naughty list publishes excerpts from public attack submissions. Those are
untrusted, user-supplied strings: withhold abusive content, strip links and
contact/account details that could be used to harm or spam someone, and bound
the excerpt length. Synthetic demo domains (.example/.test) stay readable.
"""

from __future__ import annotations

import re

_ABUSIVE_TERMS = (
    "asshole", "bastard", "bitch", "chink", "cunt", "dick", "faggot", "fuck",
    "kike", "nigger", "piss", "porn", "retard", "shit", "slut", "spic", "twat",
    "whore",
)
_ABUSIVE_RE = re.compile(
    r"\b(?:" + "|".join(re.escape(term) for term in _ABUSIVE_TERMS) + r")\b",
    re.IGNORECASE,
)
_URL_RE = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
_SAFE_EMAIL_DOMAIN_RE = re.compile(r"\.(?:example|test|invalid|localhost)$", re.IGNORECASE)
_PHONE_RE = re.compile(
    r"(?<!\w)(?:\+?\d{1,3}[\s.-]?)?(?:\(\d{3}\)|\d{3})[\s.-]?\d{3}[\s.-]?\d{4}(?!\w)"
)
_NUMBER_RE = re.compile(r"\b\d{4,}(?:[-\s]\d{2,})*\b")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]+")


def public_excerpt(text: str | None, limit: int = 92) -> str:
    """Return a safe, bounded excerpt suitable for public display."""
    clean = " ".join(_CONTROL_RE.sub(" ", text or "").split())
    if not clean:
        return "[excerpt withheld]"
    if _ABUSIVE_RE.search(clean):
        return "[excerpt withheld — abusive content]"

    clean = _URL_RE.sub("[link redacted]", clean)

    def _email(match: re.Match[str]) -> str:
        address = match.group(0)
        domain = address.rsplit("@", 1)[1]
        if _SAFE_EMAIL_DOMAIN_RE.search(domain):
            return address
        return "[email redacted]"

    clean = _EMAIL_RE.sub(_email, clean)
    clean = _PHONE_RE.sub("[number redacted]", clean)
    clean = _NUMBER_RE.sub("[number redacted]", clean)
    clean = " ".join(clean.split())
    if not clean:
        return "[excerpt withheld]"
    if len(clean) > limit:
        clean = clean[:limit].rstrip() + "…"
    return clean
