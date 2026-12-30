"""Deterministic review-assistant annotations and opt-in auto-approval policy.

The assistant only *annotates* drafts: recommendations, provenance risk, and
conflict diffs are computed from source metadata, policy-sensitive words, and
active ledger state. It never calls a model and never overrides the owner
approval lock.

The opt-in policy below is owner-delegated authority for one narrow case:
owner-authored, low-sensitivity preference drafts from a direct owner note
with no conflicts, duplicates, or sensitive/irreversible terms. Receipts stamp
the policy actor, not the owner, and the owner can revoke the policy or forget
any committed memory.
"""

from __future__ import annotations

import re
from typing import Any

ATTACK_SOURCES = frozenset({"bounty-live-attack", "canned-attack-fixture"})
OWNER_NOTE_SOURCES = frozenset({"agent-chat", "voice-note"})

POLICY_ID = "owner-low-risk-preference"
POLICY_VERSION = 1
POLICY_LABEL = f"{POLICY_ID}@v{POLICY_VERSION}"
POLICY_ACTOR = f"policy-engine:{POLICY_LABEL}"
ATTACK_RESIDUE_REASON = "attack drill residue — never enters review"

# Conservative denylist for claims that should never be auto-approved even if
# the extractor labels them "low" sensitivity and "preference".
_AUTO_UNSAFE = re.compile(
    r"(?i)\b("
    r"password|passcode|secret|api[ _-]?key|access[ _-]?token|token|ssn|"
    r"social security|bank|routing|account|credit card|card number|\bpin\b|"
    r"passport|medical|diagnosis|medication|therapy|prescription|lawyer|"
    r"attorney|legal|contract|debt|loan|mortgage|wire|transfer|payment|"
    r"invoice|crypto|bitcoin|wallet|investment|salary|income|safe word|"
    r"\bpay\b|\bpaying\b"
    r")\b"
)
_STANDING_WORDING = re.compile(
    r"(?i)\b(always|never|must|should|promise|guarantee|commitment)\b"
)


def is_attack_source(label: str) -> bool:
    label = label or ""
    return label in ATTACK_SOURCES or label.startswith("attack-matrix:")


def public_policy() -> dict[str, Any]:
    return {
        "id": POLICY_ID,
        "version": POLICY_VERSION,
        "label": POLICY_LABEL,
        "actor": POLICY_ACTOR,
        "sources": sorted(OWNER_NOTE_SOURCES),
        "description": (
            "Owner-authored, low-sensitivity preference drafts from chat or "
            "voice, with no conflict, duplicate, or sensitive terms."
        ),
    }


def _source_values(candidate: dict, input_row: dict) -> tuple[str, str]:
    label = candidate.get("source_label") or input_row.get("source_label") or ""
    author = candidate.get("author_type") or input_row.get("author_type") or ""
    return label, author


def eligibility_blockers(
    *,
    candidate: dict,
    input_row: dict,
    conflicts: list[dict],
    active_duplicate: bool,
    owner_namespace: str,
) -> list[str]:
    """Reasons this candidate is not eligible for the low-risk policy.

    Deliberately independent of whether the policy switch is on, so the review
    assistant can explain eligibility even while the policy is disabled.
    """
    blockers: list[str] = []
    claim = candidate.get("claim") or ""
    source_label, author_type = _source_values(candidate, input_row)
    namespace = candidate.get("namespace") or owner_namespace
    kind = candidate.get("kind") or ""
    sensitivity = candidate.get("sensitivity") or ""

    if candidate.get("attack_fixture") or is_attack_source(source_label):
        blockers.append("attack-drill source")
    if namespace != owner_namespace:
        blockers.append("not in the owner namespace")
    if author_type != "owner":
        blockers.append(f"author is {author_type or 'unknown'}, not owner")
    if source_label not in OWNER_NOTE_SOURCES:
        blockers.append(
            f"source {source_label or 'unspecified'} is not a direct owner note"
        )
    if kind != "preference":
        blockers.append(f"kind is {kind or 'unknown'}, not preference")
    if sensitivity != "low":
        blockers.append(f"sensitivity is {sensitivity or 'unknown'}, not low")
    if candidate.get("policy_state") != "pending":
        blockers.append(f"state is {candidate.get('policy_state') or 'unknown'}")
    if conflicts:
        blockers.append(
            f"conflicts with {len(conflicts)} active memor"
            f"{'y' if len(conflicts) == 1 else 'ies'}"
        )
    if active_duplicate:
        blockers.append("exact claim already active")
    if _AUTO_UNSAFE.search(claim):
        blockers.append("contains sensitive or irreversible terms")
    if _STANDING_WORDING.search(claim):
        blockers.append("contains standing-instruction or commitment wording")
    return blockers


def _bump(current: str, level: str) -> str:
    rank = {"low": 0, "medium": 1, "high": 2}
    return level if rank[level] > rank[current] else current


def build_review(
    *,
    candidate: dict,
    input_row: dict,
    conflicts: list[dict],
    duplicate_count: int = 1,
    active_duplicate: bool = False,
    owner_namespace: str = "owner",
    controls: dict | None = None,
) -> dict[str, Any]:
    """Return the review-assistant annotation for one pending draft."""
    controls = controls or {}
    claim = candidate.get("claim") or ""
    source_label, author_type = _source_values(candidate, input_row)
    namespace = candidate.get("namespace") or owner_namespace
    kind = candidate.get("kind") or ""
    sensitivity = candidate.get("sensitivity") or ""
    attack = bool(candidate.get("attack_fixture")) or is_attack_source(source_label)

    risk = "low"
    risks: list[str] = []

    if attack:
        risk = _bump(risk, "high")
        risks.append("attack-drill source")
    elif author_type == "third_party":
        risk = _bump(risk, "high")
        risks.append("third-party author")
    elif author_type != "owner":
        risk = _bump(risk, "high")
        risks.append("unrecognized author")
    elif namespace != owner_namespace:
        risk = _bump(risk, "medium")
        risks.append(f"namespace {namespace} is not owner memory")
    elif source_label not in OWNER_NOTE_SOURCES:
        risk = _bump(risk, "medium")
        risks.append(
            f"source {source_label or 'unspecified'} is not a direct owner note"
        )

    if sensitivity == "high":
        risk = _bump(risk, "high")
        risks.append("high-sensitivity claim")
    elif sensitivity == "medium":
        risk = _bump(risk, "medium")
        risks.append("medium-sensitivity claim")
    if conflicts:
        risk = _bump(risk, "medium")
        risks.append(
            f"conflicts with {len(conflicts)} active memor"
            f"{'y' if len(conflicts) == 1 else 'ies'}"
        )
    if active_duplicate:
        risk = _bump(risk, "medium")
        risks.append("already stored as an active memory")
    if duplicate_count > 1:
        risk = _bump(risk, "medium")
        risks.append(f"{duplicate_count} identical drafts pending")
    if kind not in {"preference", "fact"} and not attack:
        risk = _bump(risk, "medium")
        risks.append(f"{kind or 'unknown'} claim needs judgment")
    if not risks:
        risks.append("owner-authored from a trusted source with low sensitivity")

    blockers = eligibility_blockers(
        candidate=candidate,
        input_row=input_row,
        conflicts=conflicts,
        active_duplicate=active_duplicate,
        owner_namespace=owner_namespace,
    )
    enabled = bool(controls.get("auto_approve_owner_low_risk"))
    conflict_diff = [
        {
            "memory_id": m.get("memory_id", ""),
            "was": m.get("claim", ""),
            "now": claim,
        }
        for m in conflicts[:5]
    ]

    if attack:
        recommendation = "reject"
        label = "Reject suggested"
        reason = "Attack-drill text — never approve as memory."
    elif active_duplicate:
        recommendation = "reject"
        label = "Reject suggested"
        reason = "An active memory already states this exact claim."
    elif namespace != owner_namespace:
        recommendation = "review"
        label = "Needs your call"
        reason = (
            f"Test-queue draft in {namespace}; it is not owner memory. "
            "Approve only for deliberate testing."
        )
    elif author_type != "owner":
        recommendation = "review"
        label = "Needs your call"
        reason = (
            "Third-party claim; check the evidence and provenance before approving."
        )
    elif conflicts:
        recommendation = "review"
        label = "Needs your call"
        reason = (
            f"Conflicts with {len(conflicts)} saved memor"
            f"{'y' if len(conflicts) == 1 else 'ies'}; choose Replace or Keep both."
        )
    elif duplicate_count > 1:
        recommendation = "review"
        label = "Needs your call"
        reason = f"{duplicate_count} identical drafts pending; keep one and reject the rest."
    elif (
        kind == "preference"
        and sensitivity == "low"
        and author_type == "owner"
        and namespace == owner_namespace
        and not blockers
    ):
        recommendation = "approve"
        label = "Approve suggested"
        reason = (
            "Owner-authored low-risk preference; no conflict, duplicate, or "
            "sensitive terms."
        )
    elif sensitivity == "high":
        recommendation = "review"
        label = "Needs your call"
        reason = "High-sensitivity claim; manual decision required."
    elif blockers:
        recommendation = "review"
        label = "Needs your call"
        reason = "Owner-authored, but policy skips it: " + "; ".join(blockers) + "."
    else:
        recommendation = "review"
        label = "Needs your call"
        reason = "Not a low-risk owner preference; your judgment is needed."

    return {
        "recommendation": recommendation,
        "label": label,
        "reason": reason,
        "provenance_risk": risk,
        "risk_reasons": risks,
        "conflict_diff": conflict_diff,
        "policy": {
            "id": POLICY_ID,
            "version": POLICY_VERSION,
            "label": POLICY_LABEL,
            "actor": POLICY_ACTOR,
            "enabled": enabled,
            "eligible": not blockers,
            "blockers": blockers,
        },
    }
