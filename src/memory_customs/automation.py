"""Native-automation digest — a daily 'what does the agent remember' summary.

Run on a schedule via `sprite-env` automation or cron inside the sprite; it is
also exposed as POST /automation/digest for manual triggering. Writes a
digest event to the ledger and returns the text.
"""

from __future__ import annotations

from datetime import UTC, datetime

from .store import Store


def build_digest(store: Store, namespace: str | None = None) -> str:
    memories = store.active_memories(namespace=namespace)
    pending = store.pending_candidates(namespace)
    lines = [
        f"# Memory Customs digest — {datetime.now(UTC):%Y-%m-%d %H:%M} UTC",
        "",
    ]
    # Personal-brief framing (research: winners brief *you*, they don't dump
    # counts). Every line still traces to an approved memory or a pending
    # candidate with its evidence — derivation, not invention.
    if memories:
        lines.append(
            f"Good morning — I remember {len(memories)} thing"
            f"{'s' if len(memories) != 1 else ''} you've approved. "
            "Nothing here was remembered without your stamp."
        )
    else:
        lines.append(
            "Good morning — I don't know anything about you yet. "
            "Tell me one true thing and I'll draft it for your approval."
        )
    lines.append("")
    due = [m for m in memories if m["kind"] in {"commitment", "deadline"}]
    if due:
        lines.append("## On your plate")
        for m in due[:10]:
            lines.append(f"- {m['claim']} — you said: “{m['evidence_span'][:80]}”")
        lines.append("")
    if memories:
        lines.append("## Remembered (owner-approved only)")
        for m in memories[:20]:
            if m["kind"] not in {"commitment", "deadline"}:
                lines.append(f"- [{m['kind']}] {m['claim']}")
        lines.append("")
    if pending:
        lines.append(f"## Still waiting on you ({len(pending)})")
        lines.append("These crossed the border clean and are drafted — "
                     "approve or reject, your call:")
        for c in pending[:20]:
            lines.append(f"- {c['claim']} — evidence: “{c['evidence_span'][:80]}”")
        lines.append("")
    lines.append(
        "_Boundary: Elcaro decides what the agent may read; "
        "Memory Customs decides what it may remember._"
    )
    return "\n".join(lines)


def run_digest(store: Store, namespace: str | None = None) -> dict:
    text = build_digest(store, namespace)
    eid = store.event(
        "automation.digest",
        "digest",
        {"namespace": namespace, "chars": len(text)},
    )
    return {"event_id": eid, "digest": text}
