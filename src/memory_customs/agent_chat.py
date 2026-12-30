"""Personal-agent conversation surface.

The agent is deliberately thin: deterministic classification decides whether
a message is a *note* (goes through the governed intake pipeline — scan,
extraction, policy, owner approval) or a *question* (recall with provenance).
No extra model call: "code decides, model proposes" applies to the agent
itself, which is the whole point of the runtime.
"""

from __future__ import annotations

import re

_QUESTION_STARTERS = re.compile(
    r"^\s*(what|when|who|whom|whose|why|how|which|where|do|does|did|is|are|"
    r"was|were|can|could|would|will|shall|should|tell me|remind me|recall|"
    r"do you remember|any|am i|have i)\b",
    re.IGNORECASE,
)


SITE_HELP_REPLY = (
    "Memory Customs is an approval-first memory layer for AI agents. "
    "Type a note and I'll scan it, draft what I could remember, and wait for "
    "your approval before saving anything. Ask a question and I answer only "
    "from approved memories, with receipts. Try “Remember that I prefer aisle "
    "seats on flights” to see the flow."
)

_ABOUT_QUERY = re.compile(
    r"^(?:(?:hi|hello|hey)\s+)?(?:"
    r"what(?:'s| is) (?:this|it|this (?:site|app|page|product|service|thing)|memory customs)"
    r"|what (?:does|do) (?:this(?: (?:site|app|page|product|service|thing))?|it|you) do"
    r"|how (?:does|do) (?:this(?: (?:site|app|page|thing))?|it|you) work"
    r"|how do i use (?:this|it)"
    r"|what can you do"
    r"|what am i looking at"
    r"|who are you|what are you"
    r"|explain (?:this|what this is|how this works)"
    r"|what is the point of (?:this|it)"
    r")(?: (?:please|thanks|thank you))?$",
    re.IGNORECASE,
)


def classify(message: str) -> str:
    """'question' or 'note' — deterministic, auditable, costless."""
    text = message.strip()
    if text.rstrip().endswith("?"):
        return "question"
    if _QUESTION_STARTERS.match(text):
        return "question"
    return "note"


def is_site_question(message: str) -> bool:
    """True for orientation questions about the product itself, not memories."""
    text = re.sub(r"[^a-z0-9'\s]", " ", message.strip().lower())
    text = re.sub(r"\s+", " ", text).strip()
    return bool(_ABOUT_QUERY.match(text))
