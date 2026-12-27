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


def classify(message: str) -> str:
    """'question' or 'note' — deterministic, auditable, costless."""
    text = message.strip()
    if text.rstrip().endswith("?"):
        return "question"
    if _QUESTION_STARTERS.match(text):
        return "question"
    return "note"
