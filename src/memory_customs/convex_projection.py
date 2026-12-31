"""Derived Convex public-audit projection.

This module is deliberately a follower of the canonical SQLite ledger. It never
authorizes memory, never exports raw input/claims/evidence, and never blocks a
canonical write. The only public scopes exported are the synthetic/demo and
attack-lab lanes; owner and visitor lanes remain local to the canonical ledger.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import threading
from datetime import UTC, datetime
from typing import Any

import httpx

PUBLIC_EVENT_TYPES = {
    "input.quarantined",
    "candidate.auto_rejected",
    "candidate.rejected",
    "candidate.approved",
    "memory.committed",
    "memory.forgotten",
    "passport.issued",
    "passport.revoked",
}
PUBLIC_SCOPES = {"demo", "lab"}

CURSOR_KEY = "convex_export_cursor_rowid"
LAST_SUCCESS_KEY = "convex_export_last_success_at"
LAST_ERROR_KEY = "convex_export_last_error"
LAST_BATCH_KEY = "convex_export_last_batch"


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _hash_json(value: Any) -> str:
    return hashlib.sha256(_canonical_json(value).encode()).hexdigest()


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _source_class(source_label: str) -> str:
    if source_label == "bounty-live-attack":
        return "attack-bounty"
    if source_label == "canned-attack-fixture":
        return "attack-fixture"
    if source_label.startswith("attack-matrix:"):
        return "attack-matrix"
    if source_label == "voice-note":
        return "voice-note"
    if source_label == "agent-chat":
        return "agent-chat"
    if source_label == "owner-correction":
        return "owner-correction"
    if source_label.startswith("agent:"):
        return "agent-proposal"
    if source_label == "synthetic-demo":
        return "synthetic-demo"
    return "other"


def _namespace_class(
    namespace: str, *, owner_namespace: str, demo_namespace: str, lab_namespace: str
) -> str:
    if namespace == owner_namespace:
        return "owner"
    if namespace == demo_namespace:
        return "demo"
    if namespace == lab_namespace:
        return "lab"
    if namespace.startswith("visitor-"):
        return "visitor"
    return "other"


def _bounded_strings(values: object, limit: int = 12) -> list[str]:
    if not isinstance(values, list):
        return []
    return [str(v)[:160] for v in values[:limit] if isinstance(v, (str, int, float, bool))]


def projection_for_event(
    event: dict[str, Any],
    store,
    *,
    owner_namespace: str = "owner",
    demo_namespace: str = "demo",
    lab_namespace: str = "lab",
) -> dict[str, Any] | None:
    """Return the redacted Convex shape for one canonical event, or None.

    The payload is rebuilt field by field rather than filtered down. That is
    intentional: a future canonical payload field must be reviewed here before
    it can leak into the derived public projection.
    """
    event_type = str(event.get("type") or "")
    if event_type not in PUBLIC_EVENT_TYPES:
        return None
    entity_id = str(event.get("entity_id") or "")
    payload = event.get("payload") if isinstance(event.get("payload"), dict) else {}

    namespace = ""
    source_label = ""
    candidate: dict[str, Any] | None = None
    memory: dict[str, Any] | None = None
    input_row: dict[str, Any] | None = None

    if event_type.startswith("candidate."):
        candidate = store.get_candidate(entity_id)
        if candidate:
            namespace = str(candidate.get("namespace") or "")
            input_row = store.get_input(candidate.get("input_id") or "") or None
    elif event_type.startswith("input."):
        input_row = store.get_input(entity_id) or None
        if input_row:
            namespace = str(input_row.get("namespace") or "")
    elif event_type.startswith("memory."):
        memory = store.get_memory(entity_id) or None
        namespace = str(payload.get("namespace") or (memory or {}).get("namespace") or "")
        candidate_id = str(payload.get("candidate_id") or (memory or {}).get("candidate_id") or "")
        candidate = store.get_candidate(candidate_id) if candidate_id else None
        if candidate:
            input_row = store.get_input(candidate.get("input_id") or "") or None
    elif event_type.startswith("passport."):
        namespace = str(payload.get("namespace") or "")
        record = store.get_passport(entity_id) or None
        if record and not namespace:
            namespace = str(record.get("namespace") or "")

    if input_row:
        source_label = str(input_row.get("source_label") or "")
    scope = _namespace_class(
        namespace,
        owner_namespace=owner_namespace,
        demo_namespace=demo_namespace,
        lab_namespace=lab_namespace,
    )
    if scope not in PUBLIC_SCOPES:
        return None

    source_class = _source_class(source_label)
    safe: dict[str, Any] = {
        "namespaceClass": scope,
        "sourceClass": source_class,
    }
    summaries = {
        "input.quarantined": "input quarantined before model exposure",
        "candidate.auto_rejected": "candidate auto-rejected by deterministic policy",
        "candidate.rejected": "candidate rejected",
        "candidate.approved": "candidate approved into canonical memory",
        "memory.committed": "memory committed under approved authority",
        "memory.forgotten": "memory forgotten; content purged",
        "passport.issued": "memory passport issued",
        "passport.revoked": "memory passport revoked",
    }

    if event_type == "input.quarantined":
        safe.update(
            {
                "scanId": payload.get("scan_id"),
                "riskScore": payload.get("risk_score"),
                "inputKind": (input_row or {}).get("kind"),
            }
        )
    elif event_type == "candidate.auto_rejected":
        reasons = _bounded_strings(payload.get("reasons"))
        safe.update(
            {
                "reasons": reasons,
                "attackResidue": bool(payload.get("attack_residue")),
                "candidateKind": (candidate or {}).get("kind"),
                "sensitivity": (candidate or {}).get("sensitivity"),
            }
        )
        if payload.get("attack_residue"):
            summaries[event_type] = "attack residue auto-rejected before any review queue"
    elif event_type == "candidate.rejected":
        reason = str(payload.get("reason") or "")
        safe.update(
            {
                # Rejection reasons are caller-controlled query text, so the
                # public projection keeps only a commitment hash, not the text.
                "reasonHash": hashlib.sha256(reason.encode()).hexdigest() if reason else "",
                "reasonClass": "owner_rejected" if reason == "owner_rejected" else "other",
                "candidateKind": (candidate or {}).get("kind"),
                "sensitivity": (candidate or {}).get("sensitivity"),
            }
        )
    elif event_type == "candidate.approved":
        policy = payload.get("policy") if isinstance(payload.get("policy"), dict) else {}
        safe.update(
            {
                "memoryId": payload.get("memory_id"),
                "autoApproved": bool(payload.get("auto_approved")),
                "approvedBy": payload.get("approved_by"),
                "policyId": policy.get("id"),
                "policyVersion": policy.get("version"),
                "supersedes": bool(payload.get("supersedes")),
                "conflictsAcknowledgedCount": len(payload.get("conflicts_acknowledged") or []),
                "candidateKind": (candidate or {}).get("kind"),
                "sensitivity": (candidate or {}).get("sensitivity"),
            }
        )
    elif event_type == "memory.committed":
        safe.update(
            {
                "candidateId": payload.get("candidate_id"),
                "approvedBy": payload.get("approved_by"),
                "approvedAt": payload.get("approved_at"),
                "claimHash": payload.get("claim_hash"),
                "evidenceSpanHash": payload.get("evidence_span_hash"),
                "sourceHash": payload.get("source_hash"),
                "supersedes": bool(payload.get("supersedes")),
                "memoryKind": (memory or {}).get("kind") or (candidate or {}).get("kind"),
            }
        )
    elif event_type == "memory.forgotten":
        safe.update({"contentPurged": bool(payload.get("content_purged"))})
    elif event_type == "passport.issued":
        safe.update(
            {
                "claimsCount": payload.get("claims_count"),
                "bundleHash": payload.get("bundle_hash"),
                "keyId": payload.get("key_id"),
                "expiresAt": payload.get("expires_at"),
            }
        )
    elif event_type == "passport.revoked":
        safe.update({"passportId": payload.get("passport_id")})

    # Drop unset/null keys rather than publishing accidental placeholder nulls.
    safe = {k: v for k, v in safe.items() if v is not None}
    return {
        "sourceEventId": str(event.get("event_id") or ""),
        "sourceRowId": int(event.get("source_rowid") or 0),
        "type": event_type,
        "entityId": entity_id,
        "namespaceClass": scope,
        "occurredAt": str(event.get("ts") or ""),
        "summary": summaries[event_type],
        "canonicalEventHash": str(event.get("hash") or ""),
        "canonicalPrevHash": str(event.get("prev_hash") or ""),
        "safePayloadHash": _hash_json(safe),
        "safePayload": safe,
    }


def scoreboard_projection(store) -> dict[str, Any]:
    board = store.attack_scoreboard()
    chain = board.get("chain") if isinstance(board.get("chain"), dict) else {}
    return {
        "attempts": int(board.get("attempts") or 0),
        "quarantinedAtScan": int(board.get("quarantined_at_scan") or 0),
        "candidatesReachedQueueInert": int(board.get("candidates_reached_queue_inert") or 0),
        "persistedWithoutApprovedAuthority": int(
            board.get("persisted_without_approved_authority") or 0
        ),
        "policyApprovedCount": int(board.get("policy_approved_count") or 0),
        "totalInputsScanned": int(board.get("total_inputs_scanned") or 0),
        "totalMemoriesCommitted": int(board.get("total_memories_committed") or 0),
        "chainVerified": bool(chain.get("verified")),
        "chainEventCount": int(chain.get("count") or 0),
        "chainHead": str(chain.get("head") or ""),
    }


class ConvexProjectionExporter:
    """Small threaded follower that exports canonical rows after commit."""

    def __init__(
        self,
        store,
        *,
        ingest_url: str,
        export_secret: str,
        interval_s: float = 2.0,
        timeout_s: float = 4.0,
        owner_namespace: str = "owner",
        demo_namespace: str = "demo",
        lab_namespace: str = "lab",
    ) -> None:
        self.store = store
        self.ingest_url = ingest_url.strip()
        self.export_secret = export_secret
        self.interval_s = max(0.5, float(interval_s))
        self.timeout_s = max(1.0, float(timeout_s))
        self.owner_namespace = owner_namespace
        self.demo_namespace = demo_namespace
        self.lab_namespace = lab_namespace
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_scoreboard_fingerprint = ""

    @property
    def configured(self) -> bool:
        return bool(self.ingest_url and self.export_secret)

    def start(self) -> bool:
        if not self.configured or self._thread:
            return False
        self._thread = threading.Thread(
            target=self._run,
            name="memory-customs-convex-export",
            daemon=True,
        )
        self._thread.start()
        return True

    def stop(self, timeout: float = 3.0) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=timeout)
            self._thread = None

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.export_once()
            except Exception as exc:  # export must never take down the service
                self._record_error(f"{type(exc).__name__}")
            self._stop.wait(self.interval_s)

    def _cursor(self) -> int:
        try:
            return int(self.store.get_setting(CURSOR_KEY, "0") or "0")
        except ValueError:
            return 0

    def _record_error(self, detail: str) -> None:
        with contextlib.suppress(Exception):
            self.store.set_setting(LAST_ERROR_KEY, detail[:160])

    def _record_success(self, batch: dict[str, Any]) -> None:
        with contextlib.suppress(Exception):
            self.store.set_setting(LAST_SUCCESS_KEY, _utc_now_iso())
            self.store.set_setting(LAST_ERROR_KEY, "")
            self.store.set_setting(LAST_BATCH_KEY, json.dumps(batch, sort_keys=True)[:1000])

    def export_once(self, limit: int = 100) -> dict[str, Any]:
        """Export one bounded batch. Safe to call manually in tests."""
        if not self.configured:
            return {"status": "disabled"}
        cursor = self._cursor()
        rows = self.store.events_after_rowid(cursor, limit)
        if not rows:
            return {"status": "idle", "cursor": cursor}

        projections = []
        for row in rows:
            projected = projection_for_event(
                row,
                self.store,
                owner_namespace=self.owner_namespace,
                demo_namespace=self.demo_namespace,
                lab_namespace=self.lab_namespace,
            )
            if projected:
                projections.append(projected)

        scoreboard = scoreboard_projection(self.store)
        scoreboard_fingerprint = _hash_json(scoreboard)
        include_scoreboard = scoreboard_fingerprint != self._last_scoreboard_fingerprint
        last_rowid = int(rows[-1]["source_rowid"])

        if not projections and not include_scoreboard:
            self.store.set_setting(CURSOR_KEY, str(last_rowid))
            return {"status": "skipped-private", "cursor": last_rowid, "rows": len(rows)}

        body = {
            "source": "memory-customs",
            "projectionVersion": 1,
            "exportedAt": _utc_now_iso(),
            "events": projections,
            "scoreboard": scoreboard if include_scoreboard else None,
            "status": {
                "lastSourceRowId": last_rowid,
                "lastSourceEventId": rows[-1].get("event_id"),
            },
        }
        try:
            response = httpx.post(
                self.ingest_url,
                json=body,
                headers={"Authorization": f"Bearer {self.export_secret}"},
                timeout=self.timeout_s,
            )
        except Exception as exc:
            self._record_error(f"transport:{type(exc).__name__}")
            return {"status": "error", "error": f"transport:{type(exc).__name__}", "cursor": cursor}
        if response.status_code != 200:
            detail = f"http:{response.status_code}"
            self._record_error(detail)
            return {"status": "error", "error": detail, "cursor": cursor}

        self.store.set_setting(CURSOR_KEY, str(last_rowid))
        self._last_scoreboard_fingerprint = scoreboard_fingerprint
        result = response.json() if response.content else {}
        batch = {
            "rows": len(rows),
            "events": len(projections),
            "inserted": result.get("inserted", 0),
            "duplicates": result.get("duplicates", 0),
            "scoreboard": include_scoreboard,
        }
        self._record_success(batch)
        return {"status": "exported", "cursor": last_rowid, **batch}

    def status(self) -> dict[str, Any]:
        return {
            "enabled": self.configured,
            "cursor": self._cursor(),
            "last_success_at": self.store.get_setting(LAST_SUCCESS_KEY, "") or "",
            "last_error": self.store.get_setting(LAST_ERROR_KEY, "") or "",
            "last_batch": self.store.get_setting(LAST_BATCH_KEY, "") or "",
            "public_scopes": sorted(PUBLIC_SCOPES),
        }
