"""Owner reminders and digest — what needs the owner's attention now.

Everything here is owner-namespace only. Reminders are rendered in the
owner console and can be refreshed as a digest event in the ledger. No
claim from another namespace, quarantined input, or pending draft is ever
included outside the owner view.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta

from . import passport
from .config import Settings
from .store import Store


def _days_left(expires_at: str, now: datetime) -> int:
    try:
        expires = datetime.fromisoformat(expires_at)
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=UTC)
    except (TypeError, ValueError):
        return 0
    return max(0, math.ceil((expires - now).total_seconds() / 86400))


def _collect(store: Store, settings: Settings) -> dict:
    now = datetime.now(UTC)
    soon = (now + timedelta(days=7)).isoformat(timespec="seconds")
    namespace = settings.owner_namespace
    memories = store.active_memories(namespace)
    expiring = sorted(
        (m for m in memories if m.get("expires_at") and m["expires_at"] <= soon),
        key=lambda m: m["expires_at"],
    )
    pending = store.pending_candidates(namespace)
    passports = passport.list_passports(store, settings.public_url)
    needs_fresh = [
        p for p in passports if p["status"] in {"stale", "invalid", "expired"}
    ]
    paused = store.get_setting("pause_agent_proposals", "0") == "1"
    return {
        "now": now,
        "namespace": namespace,
        "expiring": expiring,
        "pending": pending,
        "needs_fresh": needs_fresh,
        "paused": paused,
    }


def build_owner_digest(store: Store, settings: Settings, data: dict | None = None) -> str:
    data = data or _collect(store, settings)
    expiring = data["expiring"]
    pending = data["pending"]
    needs_fresh = data["needs_fresh"]
    lines = [
        f"# Owner reminder digest — {data['now']:%Y-%m-%d %H:%M} UTC",
        "",
    ]
    if not (pending or expiring or needs_fresh or data["paused"]):
        lines.append("Nothing needs your attention right now.")
    if data["paused"]:
        lines.append(
            "## Agent proposals are paused\n"
            "Existing memory stays recallable; resume in Memory controls when ready."
        )
        lines.append("")
    if pending:
        lines.append(f"## Waiting for your stamp ({len(pending)})")
        lines.append("Drafts crossed the border clean — approve or reject, your call:")
        for c in pending[:10]:
            lines.append(f"- {c['claim']} — evidence: “{c['evidence_span'][:100]}”")
        lines.append("")
    if expiring:
        lines.append(f"## Expiring in the next 7 days ({len(expiring)})")
        for m in expiring[:10]:
            days = _days_left(m["expires_at"], data["now"])
            lines.append(
                f"- {m['claim']} — expires {m['expires_at'][:10]} "
                f"({days} day{'s' if days != 1 else ''} left)"
            )
        lines.append("")
    if needs_fresh:
        lines.append(f"## Passports needing a fresh copy ({len(needs_fresh)})")
        for p in needs_fresh[:10]:
            lines.append(
                f"- {p['passport_id']} — {p['status']}, "
                f"{p['active_claims']} active / {p['withheld_claims']} withheld"
            )
        lines.append("")
    lines.append("_Owner-only reminder: nothing becomes memory without your stamp._")
    return "\n".join(lines)


def owner_reminders(store: Store, settings: Settings) -> dict:
    data = _collect(store, settings)
    now = data["now"]
    expiring = data["expiring"]
    pending = data["pending"]
    needs_fresh = data["needs_fresh"]
    reminders: list[dict] = []
    if pending:
        count = len(pending)
        reminders.append(
            {
                "kind": "pending_proposals",
                "severity": "pending",
                "count": count,
                "title": (
                    f"{count} draft{'s' if count != 1 else ''} waiting for your stamp"
                ),
                "detail": "Nothing becomes memory until you approve them.",
                "action": "queue",
                "action_label": "Review queue",
            }
        )
    if data["paused"]:
        reminders.append(
            {
                "kind": "proposals_paused",
                "severity": "review",
                "title": "New agent proposals are paused",
                "detail": (
                    "Existing memory stays recallable; resume when you are ready."
                ),
                "action": "controls",
                "action_label": "Open controls",
            }
        )
    for m in expiring[:3]:
        days = _days_left(m["expires_at"], now)
        reminders.append(
            {
                "kind": "memory_expiring",
                "severity": "warn",
                "memory_id": m["memory_id"],
                "claim": m["claim"],
                "expires_at": m["expires_at"],
                "days_left": days,
                "title": (
                    f"Memory expires in {days} day{'s' if days != 1 else ''}"
                ),
                "detail": (
                    f"“{m['claim'][:140]}” expires {m['expires_at'][:10]}."
                ),
                "action": "memories",
                "action_label": "Review memory",
            }
        )
    if needs_fresh:
        count = len(needs_fresh)
        ids = ", ".join(p["passport_id"] for p in needs_fresh[:3])
        more = f" +{count - 3} more" if count > 3 else ""
        reminders.append(
            {
                "kind": "passport_refresh",
                "severity": "warn",
                "count": count,
                "title": (
                    f"{count} passport{'s' if count != 1 else ''} need"
                    f"{'s' if count == 1 else ''} a fresh copy"
                ),
                "detail": f"{ids}{more} will withhold claims until reissued.",
                "action": "access",
                "action_label": "Issue fresh passport",
            }
        )
    return {
        "generated_at": now.isoformat(timespec="seconds"),
        "namespace": data["namespace"],
        "counts": {
            "pending_proposals": len(pending),
            "expiring_soon": len(expiring),
            "passports_needing_refresh": len(needs_fresh),
            "proposals_paused": data["paused"],
            "reminders": len(reminders),
        },
        "reminders": reminders,
        "digest": build_owner_digest(store, settings, data),
    }


def run_owner_digest(store: Store, settings: Settings) -> dict:
    data = owner_reminders(store, settings)
    counts = data["counts"]
    eid = store.event(
        "owner.notifications.digest",
        "digest",
        {
            "namespace": data["namespace"],
            "pending_proposals": counts["pending_proposals"],
            "expiring_soon": counts["expiring_soon"],
            "passports_needing_refresh": counts["passports_needing_refresh"],
            "chars": len(data["digest"]),
        },
    )
    return {"event_id": eid, **data}
