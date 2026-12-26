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
        f"Committed memories: {len(memories)}",
        f"Pending candidates awaiting owner review: {len(pending)}",
        "",
    ]
    if memories:
        lines.append("## Remembered (owner-approved only)")
        for m in memories[:20]:
            lines.append(f"- [{m['kind']}] {m['claim']}")
        lines.append("")
    if pending:
        lines.append("## Awaiting review")
        for c in pending[:20]:
            lines.append(f"- [{c['kind']}] {c['claim']} — evidence: “{c['evidence_span'][:80]}”")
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
