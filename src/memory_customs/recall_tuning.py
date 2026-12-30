"""Bounded, owner-tunable recall ranking.

Only ranking signals are tunable. Scan, policy, and the owner approval lock
are separate code paths and are never exposed here. Defaults reproduce the
existing recall behaviour.
"""

from __future__ import annotations

import json
from typing import Any

DEFAULTS: dict[str, float] = {
    "feedback_weight": 1.0,
    "recency_weight": 0.0,
    "expiry_penalty": 0.0,
    "semantic_weight": 0.4,
}

BOUNDS: dict[str, tuple[float, float]] = {
    "feedback_weight": (0.0, 1.5),
    "recency_weight": (0.0, 0.5),
    "expiry_penalty": (0.0, 0.3),
    "semantic_weight": (0.0, 0.6),
}

SETTING_KEY = "recall_tuning"
VERSION_KEY = "recall_tuning_version"
UPDATED_KEY = "recall_tuning_updated_at"
EVENT_TYPE = "memory.recall_tuning.updated"

NOTE = (
    "Ranking only: scan, policy, and the owner approval lock are not tunable. "
    "Saving writes a new version to the ledger; previewing writes nothing."
)


def bounds() -> dict[str, dict[str, float]]:
    return {
        key: {"min": low, "max": high}
        for key, (low, high) in BOUNDS.items()
    }


def clamp_value(key: str, value: Any) -> float:
    low, high = BOUNDS[key]
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = DEFAULTS[key]
    return round(max(low, min(number, high)), 3)


def normalize(raw: dict[str, Any] | None) -> dict[str, float]:
    source = raw or {}
    return {key: clamp_value(key, source.get(key, default)) for key, default in DEFAULTS.items()}


def load(store) -> dict[str, float]:
    """Read the saved tuning, falling back to defaults on missing/corrupt data."""
    try:
        stored = json.loads(store.get_setting(SETTING_KEY, "") or "{}")
    except (TypeError, ValueError):
        stored = {}
    return normalize(stored if isinstance(stored, dict) else {})


def version(store) -> int:
    try:
        return max(1, int(store.get_setting(VERSION_KEY, "1") or "1"))
    except (TypeError, ValueError):
        return 1


def updated_at(store) -> str | None:
    return store.get_setting(UPDATED_KEY) or None


def history(store, limit: int = 8) -> list[dict[str, Any]]:
    """Return recent tuning versions from the hash-chained ledger."""
    out: list[dict[str, Any]] = []
    for event in store.recent_events(200):
        if event.get("type") != EVENT_TYPE:
            continue
        payload = event.get("payload") or {}
        out.append(
            {
                "version": payload.get("version"),
                "at": event.get("ts"),
                "updated_by": payload.get("updated_by") or "owner",
                "tuning": payload.get("tuning") or {},
                "changed": payload.get("changed") or [],
            }
        )
        if len(out) >= limit:
            break
    return out


def changes(before: dict[str, float], after: dict[str, float]) -> list[dict[str, Any]]:
    return [
        {"field": key, "from": before.get(key), "to": after.get(key)}
        for key in DEFAULTS
        if round(float(before.get(key, 0.0)), 3)
        != round(float(after.get(key, 0.0)), 3)
    ]


def public(store) -> dict[str, Any]:
    tuning = load(store)
    return {
        "tuning": tuning,
        "defaults": dict(DEFAULTS),
        "bounds": bounds(),
        "version": version(store),
        "updated_at": updated_at(store),
        "history": history(store),
        "note": NOTE,
    }


def save(store, tuning: dict[str, Any], *, updated_by: str = "owner") -> dict[str, Any]:
    """Persist a complete tuning version and write one ledger event."""
    before = load(store)
    after = normalize(tuning)
    changed = changes(before, after)
    next_version = version(store) + (1 if changed else 0)
    now = store._now() if hasattr(store, "_now") else None
    store.set_setting(SETTING_KEY, json.dumps(after, sort_keys=True))
    store.set_setting(VERSION_KEY, str(next_version))
    if changed:
        if now is None:
            from datetime import UTC, datetime

            now = datetime.now(UTC).isoformat(timespec="seconds")
        store.set_setting(UPDATED_KEY, now)
        store.event(
            EVENT_TYPE,
            "recall_tuning",
            {
                "version": next_version,
                "tuning": after,
                "changed": changed,
                "updated_by": updated_by,
            },
        )
    return {
        "tuning": after,
        "previous": before,
        "changed": changed,
        "version": next_version,
        "saved": bool(changed),
        "approval_required": True,
    }
