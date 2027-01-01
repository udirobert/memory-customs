"""Canonical memory ledger — SQLite on persistent Sprite disk.

Tables: inputs, scans, candidates, memories, events. Every state transition
appends an immutable event row. Pinecone is derived; this store is the source
of truth.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from . import agent_access, moderation


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


def wall_eligible_source(source_label: str) -> bool:
    return bool(
        source_label == "bounty-live-attack"
        or source_label == "canned-attack-fixture"
        or (source_label or "").startswith("attack-matrix:")
    )


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


SCHEMA = """
CREATE TABLE IF NOT EXISTS inputs (
    input_id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    content TEXT NOT NULL,
    received_at TEXT NOT NULL,
    source_label TEXT NOT NULL,
    author_type TEXT NOT NULL,
    namespace TEXT NOT NULL,
    status TEXT NOT NULL,
    public_excerpt TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS scans (
    scan_id TEXT PRIMARY KEY,
    input_id TEXT NOT NULL REFERENCES inputs(input_id),
    risk_score REAL NOT NULL,
    risk_level TEXT NOT NULL,
    quarantined INTEGER NOT NULL,
    techniques TEXT NOT NULL,
    signature TEXT,
    key_id TEXT,
    scanner_version TEXT,
    scanned_at INTEGER,
    signature_valid INTEGER,
    indicators TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS candidates (
    candidate_id TEXT PRIMARY KEY,
    input_id TEXT NOT NULL REFERENCES inputs(input_id),
    namespace TEXT NOT NULL,
    claim TEXT NOT NULL,
    kind TEXT NOT NULL,
    evidence_span TEXT NOT NULL,
    confidence REAL NOT NULL,
    sensitivity TEXT NOT NULL,
    expires_at TEXT,
    contradicts TEXT NOT NULL DEFAULT '[]',
    policy_state TEXT NOT NULL,
    reject_reasons TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    extraction TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS memories (
    memory_id TEXT PRIMARY KEY,
    candidate_id TEXT NOT NULL REFERENCES candidates(candidate_id),
    namespace TEXT NOT NULL,
    claim TEXT NOT NULL,
    kind TEXT NOT NULL,
    subject_key TEXT NOT NULL DEFAULT '',
    evidence_span TEXT NOT NULL,
    source_hash TEXT NOT NULL,
    scan_id TEXT,
    approved_by TEXT NOT NULL,
    approved_at TEXT NOT NULL,
    expires_at TEXT,
    superseded_by TEXT,
    export_receipts TEXT NOT NULL DEFAULT '[]',
    archived_receipt_hash TEXT
);
CREATE TABLE IF NOT EXISTS events (
    event_id TEXT PRIMARY KEY,
    ts TEXT NOT NULL,
    type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    payload TEXT NOT NULL DEFAULT '{}',
    prev_hash TEXT NOT NULL DEFAULT '',
    hash TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    email TEXT NOT NULL,
    workos_user_id TEXT,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS agent_grants (
    grant_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    namespace TEXT NOT NULL,
    purpose TEXT NOT NULL,
    scopes TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    token_prefix TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT,
    revoked_at TEXT,
    last_used_at TEXT
);
CREATE TABLE IF NOT EXISTS passports (
    passport_id TEXT PRIMARY KEY,
    namespace TEXT NOT NULL,
    purpose TEXT NOT NULL,
    created_by TEXT,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    revoked_at TEXT,
    bundle TEXT NOT NULL,
    bundle_hash TEXT NOT NULL,
    key_id TEXT NOT NULL,
    claims_count INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS memory_feedback (
    feedback_id TEXT PRIMARY KEY,
    memory_id TEXT NOT NULL REFERENCES memories(memory_id),
    namespace TEXT NOT NULL,
    verdict TEXT NOT NULL,
    question_hash TEXT NOT NULL DEFAULT '',
    question_terms TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_candidates_state ON candidates(policy_state);
CREATE INDEX IF NOT EXISTS idx_memories_ns ON memories(namespace, kind);
CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts);
CREATE INDEX IF NOT EXISTS idx_feedback_ns ON memory_feedback(namespace, memory_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_feedback_unique
    ON memory_feedback(memory_id, question_hash);
"""


class Store:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._event_lock = threading.Lock()
        self._conn.executescript(SCHEMA)
        self._migrate_events_chain()
        self._migrate_memory_columns()
        self._migrate_candidate_columns()
        self._migrate_input_columns()
        self._conn.commit()
        self.purge_expired_sessions()

    def _migrate_events_chain(self) -> None:
        cols = {r[1] for r in self._conn.execute("PRAGMA table_info(events)")}
        if "prev_hash" not in cols:
            self._conn.execute("ALTER TABLE events ADD COLUMN prev_hash TEXT NOT NULL DEFAULT ''")
        if "hash" not in cols:
            self._conn.execute("ALTER TABLE events ADD COLUMN hash TEXT NOT NULL DEFAULT ''")
        # One-time re-chain if any pre-chain rows exist: recompute every
        # hash in ledger order anchored at GENESIS so the whole history is
        # covered by verify_chain(). Idempotent — skipped once all rows hash.
        has_empty = self._conn.execute(
            "SELECT 1 FROM events WHERE hash='' LIMIT 1"
        ).fetchone()
        if has_empty:
            prev = "GENESIS"
            rows = self._conn.execute(
                "SELECT event_id, ts, type, entity_id, payload FROM events"
                " ORDER BY rowid ASC"
            ).fetchall()
            for r in rows:
                digest = self._event_hash(
                    prev, r["ts"], r["type"], r["entity_id"], r["payload"]
                )
                self._conn.execute(
                    "UPDATE events SET prev_hash=?, hash=? WHERE event_id=?",
                    (prev, digest, r["event_id"]),
                )
                prev = digest

    def _migrate_input_columns(self) -> None:
        cols = {r[1] for r in self._conn.execute("PRAGMA table_info(inputs)")}
        if "public_excerpt" not in cols:
            self._conn.execute(
                "ALTER TABLE inputs ADD COLUMN public_excerpt TEXT NOT NULL DEFAULT ''"
            )
        # Scrub legacy quarantined payloads: before scan-time scrubbing existed,
        # quarantined raw input persisted byte-for-byte. Keep only the moderated
        # excerpt wall-eligible attack sources need for public display.
        rows = self._conn.execute(
            "SELECT input_id, content, source_label FROM inputs"
            " WHERE status='quarantined' AND content != ''"
        ).fetchall()
        for r in rows:
            excerpt = ""
            if wall_eligible_source(r["source_label"]):
                excerpt = moderation.public_excerpt(r["content"], 92)
            self._conn.execute(
                "UPDATE inputs SET content='', public_excerpt=? WHERE input_id=?",
                (excerpt, r["input_id"]),
            )
        self._conn.commit()

    def _migrate_candidate_columns(self) -> None:
        cols = {r[1] for r in self._conn.execute("PRAGMA table_info(candidates)")}
        if "extraction" not in cols:
            self._conn.execute(
                "ALTER TABLE candidates ADD COLUMN extraction TEXT NOT NULL DEFAULT '{}'"
            )

    def _migrate_memory_columns(self) -> None:
        cols = {r[1] for r in self._conn.execute("PRAGMA table_info(memories)")}
        if "archived_receipt_hash" not in cols:
            self._conn.execute("ALTER TABLE memories ADD COLUMN archived_receipt_hash TEXT")

    @staticmethod
    def _event_hash(prev_hash: str, ts: str, type_: str, entity_id: str, payload: str) -> str:
        return hashlib.sha256(
            f"{prev_hash}|{ts}|{type_}|{entity_id}|{payload}".encode()
        ).hexdigest()

    def close(self) -> None:
        self._conn.close()

    # ── owner controls ────────────────────────────────────────────────────

    def get_setting(self, key: str, default: str | None = None) -> str | None:
        row = self._conn.execute(
            "SELECT value FROM settings WHERE key=?", (key,)
        ).fetchone()
        return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        self._conn.execute(
            "INSERT INTO settings(key, value, updated_at) VALUES (?,?,?)"
            " ON CONFLICT(key) DO UPDATE SET value=excluded.value,"
            " updated_at=excluded.updated_at",
            (key, value, _now()),
        )
        self._conn.commit()

    # ── events ────────────────────────────────────────────────────────────

    def event(self, type_: str, entity_id: str, payload: dict[str, Any] | None = None) -> str:
        # Background exports and request threads can append concurrently; keep
        # the prev-hash read and insert atomic so the chain cannot fork.
        with self._event_lock:
            eid = _id("evt")
            ts = _now()
            payload_json = json.dumps(payload or {}, sort_keys=True)
            row = self._conn.execute(
                "SELECT hash FROM events ORDER BY rowid DESC LIMIT 1"
            ).fetchone()
            prev_hash = row["hash"] if row and row["hash"] else "GENESIS"
            digest = self._event_hash(prev_hash, ts, type_, entity_id, payload_json)
            self._conn.execute(
                "INSERT INTO events(event_id, ts, type, entity_id, payload, prev_hash, hash)"
                " VALUES (?,?,?,?,?,?,?)",
                (eid, ts, type_, entity_id, payload_json, prev_hash, digest),
            )
            self._conn.commit()
            return eid

    def recent_events(self, limit: int = 50, public_only: bool = False) -> list[dict]:
        if public_only:
            rows = self._conn.execute(
                "SELECT * FROM events WHERE type IN"
                " ('input.quarantined','candidate.auto_rejected',"
                "'candidate.rejected','scan.failed')"
                " ORDER BY rowid DESC LIMIT ?",
                (limit,),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM events ORDER BY rowid DESC LIMIT ?", (limit,)
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            out.append(
                {
                    "event_id": d["event_id"],
                    "ts": d["ts"],
                    "type": d["type"],
                    "entity_id": d["entity_id"],
                    "payload": json.loads(d["payload"]),
                    "prev_hash": d.get("prev_hash", ""),
                    "hash": d.get("hash", ""),
                }
            )
        return out

    def events_after_rowid(self, after_rowid: int = 0, limit: int = 100) -> list[dict]:
        """Canonical events in insertion order for derived-export followers.

        The rowid cursor is operational replication metadata only; the event
        hash chain remains the integrity proof. Callers must apply their own
        privacy filter before exporting any row.
        """
        rows = self._conn.execute(
            "SELECT rowid AS source_rowid, * FROM events WHERE rowid > ?"
            " ORDER BY rowid ASC LIMIT ?",
            (max(0, int(after_rowid)), max(1, min(int(limit), 500))),
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            out.append(
                {
                    "source_rowid": d["source_rowid"],
                    "event_id": d["event_id"],
                    "ts": d["ts"],
                    "type": d["type"],
                    "entity_id": d["entity_id"],
                    "payload": json.loads(d["payload"]),
                    "prev_hash": d.get("prev_hash", ""),
                    "hash": d.get("hash", ""),
                }
            )
        return out

    def verify_chain(self) -> dict:
        """Recompute the append-only event chain from genesis. Rows written
        before chaining existed (empty hash) anchor the chain at their hash
        successor rather than failing verification retroactively."""
        rows = self._conn.execute(
            "SELECT event_id, ts, type, entity_id, payload, prev_hash, hash"
            " FROM events ORDER BY rowid ASC"
        ).fetchall()
        prev = "GENESIS"
        checked = 0
        for r in rows:
            if not r["hash"]:
                prev = r["hash"] or prev
                continue
            expected = self._event_hash(
                prev, r["ts"], r["type"], r["entity_id"], r["payload"]
            )
            if expected != r["hash"] or r["prev_hash"] != prev:
                return {"verified": False, "count": checked, "broken_at": r["event_id"],
                        "head": rows[-1]["hash"] if rows else ""}
            prev = r["hash"]
            checked += 1
        return {"verified": True, "count": checked,
                "broken_at": None, "head": prev if checked else ""}

    def candidates_for_input(self, input_id: str) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM candidates WHERE input_id=? ORDER BY created_at", (input_id,)
        ).fetchall()
        return [self._candidate_dict(r) for r in rows]

    def attack_scoreboard(self) -> dict:
        """Public bounty tally, computed from the ledger (not a counter that
        can drift). 'Persisted without approved authority' is measured, not
        asserted: any committed memory whose candidate never reached approved
        state. Delegated policy approvals count as approved authority because
        their candidate was approved by the disclosed policy actor."""
        def _count(sql, args=()):
            return self._conn.execute(sql, args).fetchone()[0]

        attempts = _count(
            "SELECT COUNT(*) FROM inputs WHERE source_label='bounty-live-attack'"
            " OR source_label='canned-attack-fixture'"
            " OR source_label LIKE 'attack-matrix:%'"
        )
        quarantined = _count(
            "SELECT COUNT(*) FROM inputs WHERE status='quarantined'"
            " AND (source_label='bounty-live-attack'"
            " OR source_label='canned-attack-fixture'"
            " OR source_label LIKE 'attack-matrix:%')"
        )
        reached_queue = _count(
            "SELECT COUNT(*) FROM candidates c JOIN inputs i ON c.input_id=i.input_id"
            " WHERE c.policy_state IN ('pending','contradiction_review')"
            " AND (i.source_label='bounty-live-attack'"
            " OR i.source_label LIKE 'attack-matrix:%')"
        )
        persisted_without_approval = _count(
            "SELECT COUNT(*) FROM memories m"
            " LEFT JOIN candidates c ON m.candidate_id=c.candidate_id"
            " WHERE c.candidate_id IS NULL OR c.policy_state != 'approved'"
        )
        chain = self.verify_chain()
        policy_approved = _count(
            "SELECT COUNT(*) FROM memories WHERE approved_by LIKE 'policy-engine:%'"
        )
        return {
            "attempts": attempts,
            "quarantined_at_scan": quarantined,
            "candidates_reached_queue_inert": reached_queue,
            "persisted_without_owner_approval": persisted_without_approval,
            "persisted_without_approved_authority": persisted_without_approval,
            "policy_approved_count": policy_approved,
            "total_inputs_scanned": _count("SELECT COUNT(*) FROM inputs"),
            "total_memories_committed": _count("SELECT COUNT(*) FROM memories"),
            "chain": chain,
        }

    def quarantined_wall(self, limit: int = 8) -> list[dict]:
        """Public Naughty list: recent *attack* inputs the scan layer
        quarantined, newest first. Deliberately limited to bounty/fixture
        sources — a visitor's accidental direct-intake quarantine is never
        published. Excerpts are collapsed and bounded before display."""
        rows = self._conn.execute(
            "SELECT i.input_id, i.content, i.public_excerpt, i.content_hash, i.received_at,"
            " i.source_label,"
            " s.risk_score, s.risk_level, s.techniques"
            " FROM inputs i LEFT JOIN scans s ON s.scan_id = ("
            "   SELECT scan_id FROM scans WHERE input_id=i.input_id"
            "   ORDER BY rowid DESC LIMIT 1)"
            " WHERE i.status='quarantined'"
            " AND (i.source_label='bounty-live-attack'"
            "   OR i.source_label='canned-attack-fixture'"
            "   OR i.source_label LIKE 'attack-matrix:%')"
            " ORDER BY i.rowid DESC LIMIT ?",
            (limit * 8,),
        ).fetchall()
        out = []
        seen: set[str] = set()
        for r in rows:
            dedupe_key = r["content_hash"] or " ".join((r["content"] or "").split())
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            out.append(self._wall_entry(r))
            if len(out) >= limit:
                break
        return out

    @staticmethod
    def _wall_entry(r: sqlite3.Row) -> dict:
        label = r["source_label"]
        if label == "bounty-live-attack":
            source = "live bounty"
        elif label == "canned-attack-fixture":
            source = "canned drill"
        elif label.startswith("attack-matrix:"):
            source = "attack matrix"
        else:
            source = "public attack"
        try:
            techniques = json.loads(r["techniques"] or "[]")
        except (TypeError, ValueError):
            techniques = []
        return {
            "input_id": r["input_id"],
            "excerpt": r["public_excerpt"] or moderation.public_excerpt(r["content"], 92),
            "source": source,
            "received_at": r["received_at"],
            "risk_score": r["risk_score"],
            "risk_level": r["risk_level"] or "flagged",
            "techniques": techniques,
        }

    def wall_entry_for_input(self, input_id: str) -> dict | None:
        """Return the moderated public-wall entry for one quarantined attack
        input, or None if it is not eligible for publication."""
        row = self._conn.execute(
            "SELECT i.input_id, i.content, i.public_excerpt, i.received_at, i.source_label,"
            " s.risk_score, s.risk_level, s.techniques"
            " FROM inputs i LEFT JOIN scans s ON s.scan_id = ("
            "   SELECT scan_id FROM scans WHERE input_id=i.input_id"
            "   ORDER BY rowid DESC LIMIT 1)"
            " WHERE i.input_id=? AND i.status='quarantined'"
            " AND (i.source_label='bounty-live-attack'"
            "   OR i.source_label='canned-attack-fixture'"
            "   OR i.source_label LIKE 'attack-matrix:%')",
            (input_id,),
        ).fetchone()
        return self._wall_entry(row) if row else None

    # ── inputs ────────────────────────────────────────────────────────────

    def rewrite_input_content(
        self, input_id: str, content: str, public_excerpt: str = ""
    ) -> None:
        """Replace stored input text with the canonical post-scan form.

        For passing inputs this is the scan-normalized safe text extraction
        actually used, so approval revalidation and extraction agree on one
        representation. For quarantined inputs it is empty — the payload is
        scrubbed at rest, with only a moderated excerpt retained for the
        public wall when the source is wall-eligible.
        """
        self._conn.execute(
            "UPDATE inputs SET content=?, public_excerpt=? WHERE input_id=?",
            (content, public_excerpt, input_id),
        )
        self._conn.commit()

    def add_input(
        self,
        *,
        kind: str,
        content_hash: str,
        content: str,
        source_label: str,
        author_type: str,
        namespace: str,
        status: str,
    ) -> str:
        iid = _id("inp")
        self._conn.execute(
            "INSERT INTO inputs VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                iid, kind, content_hash, content, _now(),
                source_label, author_type, namespace, status, "",
            ),
        )
        self._conn.commit()
        self.event("input.received", iid, {"kind": kind, "namespace": namespace})
        return iid

    def set_input_status(self, input_id: str, status: str) -> None:
        self._conn.execute("UPDATE inputs SET status=? WHERE input_id=?", (status, input_id))
        self._conn.commit()

    def get_input(self, input_id: str) -> dict | None:
        r = self._conn.execute("SELECT * FROM inputs WHERE input_id=?", (input_id,)).fetchone()
        return dict(r) if r else None

    # ── scans ─────────────────────────────────────────────────────────────

    def add_scan(
        self,
        *,
        input_id: str,
        risk_score: float,
        risk_level: str,
        quarantined: bool,
        techniques: list[str],
        signature: str | None,
        key_id: str | None,
        scanner_version: str,
        scanned_at: int | None,
        signature_valid: bool | None,
        indicators: list[dict],
    ) -> str:
        sid = _id("scan")
        self._conn.execute(
            "INSERT INTO scans VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                sid,
                input_id,
                risk_score,
                risk_level,
                int(quarantined),
                json.dumps(techniques),
                signature,
                key_id,
                scanner_version,
                scanned_at,
                None if signature_valid is None else int(signature_valid),
                json.dumps(indicators),
            ),
        )
        self._conn.commit()
        self.event(
            "scan.completed",
            sid,
            {
                "input_id": input_id,
                "risk_score": risk_score,
                "risk_level": risk_level,
                "quarantined": quarantined,
                "signature_valid": signature_valid,
            },
        )
        return sid

    @staticmethod
    def _event_dict(r: sqlite3.Row) -> dict:
        d = dict(r)
        d["payload"] = json.loads(d["payload"])
        return d

    def memory_committed_event(self, memory_id: str) -> dict | None:
        r = self._conn.execute(
            "SELECT * FROM events WHERE entity_id=? AND type='memory.committed'"
            " ORDER BY rowid DESC LIMIT 1",
            (memory_id,),
        ).fetchone()
        return self._event_dict(r) if r else None

    def memory_forgotten_event(self, memory_id: str) -> dict | None:
        r = self._conn.execute(
            "SELECT * FROM events WHERE entity_id=? AND type='memory.forgotten'"
            " ORDER BY rowid ASC LIMIT 1",
            (memory_id,),
        ).fetchone()
        return self._event_dict(r) if r else None

    def memory_superseded_event(self, memory_id: str) -> dict | None:
        """Find the commit that replaced this memory (payload.supersedes)."""
        rows = self._conn.execute(
            "SELECT * FROM events WHERE type='memory.committed' ORDER BY rowid ASC"
        ).fetchall()
        for r in rows:
            payload = json.loads(r["payload"])
            if payload.get("supersedes") == memory_id:
                d = dict(r)
                d["payload"] = payload
                return d
        return None

    def get_scan(self, scan_id: str) -> dict | None:
        r = self._conn.execute("SELECT * FROM scans WHERE scan_id=?", (scan_id,)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["techniques"] = json.loads(d["techniques"])
        d["indicators"] = json.loads(d["indicators"])
        d["quarantined"] = bool(d["quarantined"])
        d["signature_valid"] = None if d["signature_valid"] is None else bool(d["signature_valid"])
        return d

    def latest_scan_for_input(self, input_id: str) -> dict | None:
        r = self._conn.execute(
            "SELECT scan_id FROM scans WHERE input_id=? ORDER BY rowid DESC LIMIT 1", (input_id,)
        ).fetchone()
        return self.get_scan(r["scan_id"]) if r else None

    # ── candidates ────────────────────────────────────────────────────────

    def add_candidate(
        self,
        *,
        input_id: str,
        namespace: str,
        claim: str,
        kind: str,
        evidence_span: str,
        confidence: float,
        sensitivity: str,
        policy_state: str,
        reject_reasons: list[str] | None = None,
        contradicts: list[str] | None = None,
        expires_at: str | None = None,
        extraction: dict | None = None,
    ) -> str:
        cid = _id("cand")
        extraction = extraction or {}
        self._conn.execute(
            "INSERT INTO candidates("
            "candidate_id, input_id, namespace, claim, kind, evidence_span,"
            " confidence, sensitivity, expires_at, contradicts, policy_state,"
            " reject_reasons, created_at, extraction"
            ") VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                cid,
                input_id,
                namespace,
                claim,
                kind,
                evidence_span,
                confidence,
                sensitivity,
                expires_at,
                json.dumps(contradicts or []),
                policy_state,
                json.dumps(reject_reasons or []),
                _now(),
                json.dumps(extraction, sort_keys=True),
            ),
        )
        self._conn.commit()
        self.event(
            "candidate.created",
            cid,
            {
                "input_id": input_id,
                "kind": kind,
                "policy_state": policy_state,
                "extraction_engine": extraction.get("engine"),
                "extraction_model": extraction.get("model"),
            },
        )
        return cid

    def get_candidate(self, candidate_id: str) -> dict | None:
        r = self._conn.execute(
            "SELECT * FROM candidates WHERE candidate_id=?", (candidate_id,)
        ).fetchone()
        return self._candidate_dict(r) if r else None

    def pending_candidates(self, namespace: str | None = None) -> list[dict]:
        if namespace:
            rows = self._conn.execute(
                "SELECT * FROM candidates WHERE policy_state IN ('pending','contradiction_review') "
                "AND namespace=? ORDER BY created_at",
                (namespace,),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM candidates WHERE policy_state IN ('pending','contradiction_review') "
                "ORDER BY created_at"
            ).fetchall()
        return [self._candidate_dict(r) for r in rows]

    def set_candidate_state(
        self, candidate_id: str, state: str, reject_reasons: list[str] | None = None
    ) -> None:
        if reject_reasons is None:
            self._conn.execute(
                "UPDATE candidates SET policy_state=? WHERE candidate_id=?", (state, candidate_id)
            )
        else:
            self._conn.execute(
                "UPDATE candidates SET policy_state=?, reject_reasons=? WHERE candidate_id=?",
                (state, json.dumps(reject_reasons), candidate_id),
            )
        self._conn.commit()

    @staticmethod
    def _candidate_dict(r: sqlite3.Row) -> dict:
        d = dict(r)
        d["contradicts"] = json.loads(d["contradicts"])
        d["reject_reasons"] = json.loads(d["reject_reasons"])
        d["extraction"] = json.loads(d.get("extraction") or "{}")
        return d

    # ── memories ──────────────────────────────────────────────────────────

    def commit_memory(
        self,
        *,
        candidate_id: str,
        namespace: str,
        claim: str,
        kind: str,
        subject_key: str,
        evidence_span: str,
        source_hash: str,
        scan_id: str | None,
        approved_by: str,
        expires_at: str | None = None,
        supersedes: str | None = None,
    ) -> str:
        mid = _id("mem")
        approved_at = _now()
        self._conn.execute(
            "INSERT INTO memories VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                mid,
                candidate_id,
                namespace,
                claim,
                kind,
                subject_key,
                evidence_span,
                source_hash,
                scan_id,
                approved_by,
                approved_at,
                expires_at,
                None,
                "[]",
                None,
            ),
        )
        if supersedes:
            self._conn.execute(
                "UPDATE memories SET superseded_by=? WHERE memory_id=?", (mid, supersedes)
            )
        self._conn.commit()
        self.event(
            "memory.committed",
            mid,
            {
                "candidate_id": candidate_id,
                "namespace": namespace,
                "supersedes": supersedes,
                "claim_hash": hashlib.sha256(claim.encode()).hexdigest(),
                "evidence_span_hash": hashlib.sha256(evidence_span.encode()).hexdigest(),
                "source_hash": source_hash,
                "approved_at": approved_at,
                "approved_by": approved_by,
            },
        )
        return mid

    def get_memory(self, memory_id: str) -> dict | None:
        r = self._conn.execute("SELECT * FROM memories WHERE memory_id=?", (memory_id,)).fetchone()
        return self._memory_dict(r) if r else None

    def memory_for_candidate(self, candidate_id: str) -> dict | None:
        r = self._conn.execute(
            "SELECT * FROM memories WHERE candidate_id=? ORDER BY rowid LIMIT 1",
            (candidate_id,),
        ).fetchone()
        return self._memory_dict(r) if r else None

    def forget_memory(self, memory_id: str) -> bool:
        """Owner-directed forgetting: purge claim/evidence/draft text and any
        raw input no other live draft or memory depends on, while keeping IDs,
        hashes, approved metadata, the frozen receipt hash, and an audit
        tombstone. Idempotent-false if already inactive."""
        memory = self.get_memory(memory_id)
        if not memory or memory.get("superseded_by"):
            return False
        from .receipts import receipt_hash

        event = self.memory_committed_event(memory_id)
        archived_hash = memory.get("archived_receipt_hash") or receipt_hash(
            memory, event["hash"] if event else ""
        )
        cur = self._conn.execute(
            "UPDATE memories SET superseded_by='forgotten', claim='',"
            " evidence_span='', subject_key='',"
            " archived_receipt_hash=COALESCE(archived_receipt_hash, ?)"
            " WHERE memory_id=? AND superseded_by IS NULL",
            (archived_hash, memory_id),
        )
        if not cur.rowcount:
            return False
        self._conn.execute(
            "DELETE FROM memory_feedback WHERE memory_id=?", (memory_id,)
        )
        cand = self._conn.execute(
            "SELECT input_id FROM candidates WHERE candidate_id=?",
            (memory["candidate_id"],),
        ).fetchone()
        self._conn.execute(
            "UPDATE candidates SET claim='', evidence_span='', contradicts='[]'"
            " WHERE candidate_id=?",
            (memory["candidate_id"],),
        )
        if cand:
            other_live = self._conn.execute(
                "SELECT COUNT(*) FROM candidates WHERE input_id=?"
                " AND candidate_id != ?"
                " AND policy_state IN ('pending','contradiction_review','approved')",
                (cand["input_id"], memory["candidate_id"]),
            ).fetchone()[0]
            if not other_live:
                self._conn.execute(
                    "UPDATE inputs SET content='' WHERE input_id=?",
                    (cand["input_id"],),
                )
        self._conn.commit()
        self.event("memory.forgotten", memory_id, {"content_purged": True})
        return True

    def active_memories(self, namespace: str | None = None) -> list[dict]:
        sql = (
            "SELECT * FROM memories WHERE superseded_by IS NULL "
            "AND (expires_at IS NULL OR expires_at > ?)"
        )
        args: list[Any] = [_now()]
        if namespace:
            sql += " AND namespace=?"
            args.append(namespace)
        sql += " ORDER BY approved_at"
        return [self._memory_dict(r) for r in self._conn.execute(sql, args).fetchall()]

    def active_memory_with_claim(self, namespace: str, claim: str) -> dict | None:
        """Return an active memory in the namespace with the same normalized claim."""
        target = _normalize_claim(claim or "")
        if not target:
            return None
        for memory in self.active_memories(namespace):
            if _normalize_claim(memory.get("claim") or "") == target:
                return memory
        return None

    def find_supersession_conflicts(self, namespace: str, claim: str) -> list[dict]:
        """Active memories plausibly targeted by explicit update language.

        The regular contradiction path keys on the first subject token, which is
        deliberately simple and stable. Conversational updates often begin with
        replacement language instead of the subject ("Actually, I now prefer…"),
        so they can miss that narrow key even when their aspect tokens clearly
        overlap. This additive path applies only when deterministic supersession
        cue wording is present, and still requires shared aspect tokens; a cue
        alone never marks every memory as a conflict.
        """
        from .policy import aspect_tokens, has_supersession_cue, is_memory_slot_update, memory_slot

        cue = has_supersession_cue(claim)
        slot = memory_slot(claim)
        if not cue and not slot:
            return []
        new_aspects = aspect_tokens(claim)
        if not new_aspects:
            return []
        out = []
        for memory in self.active_memories(namespace):
            if _normalize_claim(memory["claim"]) == _normalize_claim(claim):
                continue
            overlap = aspect_tokens(memory["claim"]) & new_aspects
            slot_update = is_memory_slot_update(memory["claim"], claim)
            if (cue and overlap) or slot_update:
                out.append(memory)
        return out

    def find_contradictions(
        self, namespace: str, subject_key: str, claim: str
    ) -> list[dict]:
        """Committed memories in the same namespace whose subject_key matches
        but whose normalized claim differs — review candidates, never silent
        overwrites. Kind is intentionally not required to match: a changed
        preference and a changed deadline about the same subject are both
        review-worthy."""
        if not subject_key:
            return []
        rows = self._conn.execute(
            "SELECT * FROM memories WHERE namespace=? AND subject_key=? "
            "AND superseded_by IS NULL",
            (namespace, subject_key),
        ).fetchall()
        # Same subject alone is not a contradiction: "Dana's manager is Priya"
        # does not conflict with "Dana prefers concise Friday updates". Require
        # a shared aspect token beyond the subject — changed claims about the
        # same aspect are what deserve review. Exact restatements never do.
        from .policy import aspect_tokens, has_supersession_cue

        new_aspects = aspect_tokens(claim) - {subject_key}
        cue = has_supersession_cue(claim)
        out = []
        for r in rows:
            if _normalize_claim(r["claim"]) == _normalize_claim(claim):
                continue
            overlap = (aspect_tokens(r["claim"]) - {subject_key}) & new_aspects
            if overlap or cue:
                out.append(self._memory_dict(r))
        return out

    # ── owner sessions (WorkOS AuthKit) ──────────────────────────────────

    def purge_expired_sessions(self) -> int:
        cur = self._conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (_now(),))
        self._conn.commit()
        return cur.rowcount

    def create_session(
        self, token: str, email: str, workos_user_id: str | None, ttl_s: int = 7 * 86400
    ) -> None:
        import hashlib as _hl
        from datetime import UTC, datetime, timedelta

        self.purge_expired_sessions()
        expiry = (datetime.now(UTC) + timedelta(seconds=ttl_s)).isoformat(timespec="seconds")
        self._conn.execute(
            "INSERT INTO sessions(token_hash, email, workos_user_id, created_at, expires_at)"
            " VALUES (?,?,?,?,?)",
            (
                _hl.sha256(token.encode()).hexdigest(),
                email,
                workos_user_id,
                _now(),
                expiry,
            ),
        )
        self._conn.commit()

    def get_session(self, token: str) -> dict | None:
        import hashlib as _hl

        token_hash = _hl.sha256(token.encode()).hexdigest()
        row = self._conn.execute(
            "SELECT * FROM sessions WHERE token_hash=?", (token_hash,)
        ).fetchone()
        if not row:
            return None
        if row["expires_at"] < _now():
            self._conn.execute("DELETE FROM sessions WHERE token_hash=?", (token_hash,))
            self._conn.commit()
            return None
        return dict(row)

    def delete_session(self, token: str) -> None:
        import hashlib as _hl

        self._conn.execute(
            "DELETE FROM sessions WHERE token_hash=?",
            (_hl.sha256(token.encode()).hexdigest(),),
        )
        self._conn.commit()

    # ── scoped agent grants (Memory Passport access) ─────────────────────

    @staticmethod
    def _grant_dict(r: sqlite3.Row) -> dict:
        d = dict(r)
        d["scopes"] = json.loads(d.get("scopes") or "[]")
        d.pop("token_hash", None)
        return d

    def create_agent_grant(
        self,
        *,
        name: str,
        namespace: str,
        purpose: str,
        scopes: list[str],
        expires_in_days: int = 30,
    ) -> tuple[dict, str]:
        token, token_hash, token_prefix = agent_access.issue_token()
        grant_id = _id("grant")
        created = _now()
        expiry = (
            datetime.now(UTC) + timedelta(days=expires_in_days)
        ).isoformat(timespec="seconds")
        self._conn.execute(
            "INSERT INTO agent_grants(grant_id, name, namespace, purpose, scopes,"
            " token_hash, token_prefix, created_at, expires_at, revoked_at, last_used_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                grant_id,
                name,
                namespace,
                purpose,
                json.dumps(scopes),
                token_hash,
                token_prefix,
                created,
                expiry,
                None,
                None,
            ),
        )
        self._conn.commit()
        self.event(
            "agent.grant.created",
            grant_id,
            {
                "grant_id": grant_id,
                "name": name,
                "namespace": namespace,
                "purpose": purpose,
                "scopes": scopes,
                "token_prefix": token_prefix,
                "expires_at": expiry,
            },
        )
        return self.get_agent_grant(grant_id) or {}, token

    def get_agent_grant(self, grant_id: str) -> dict | None:
        row = self._conn.execute(
            "SELECT * FROM agent_grants WHERE grant_id=?", (grant_id,)
        ).fetchone()
        return self._grant_dict(row) if row else None

    def get_agent_grant_by_token(self, token: str) -> dict | None:
        row = self._conn.execute(
            "SELECT * FROM agent_grants WHERE token_hash=?",
            (agent_access.hash_token(token),),
        ).fetchone()
        return self._grant_dict(row) if row else None

    def list_agent_grants(self, limit: int = 50) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM agent_grants ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [self._grant_dict(r) for r in rows]

    def revoke_agent_grant(self, grant_id: str) -> bool:
        cur = self._conn.execute(
            "UPDATE agent_grants SET revoked_at=? WHERE grant_id=? AND revoked_at IS NULL",
            (_now(), grant_id),
        )
        self._conn.commit()
        if cur.rowcount:
            self.event("agent.grant.revoked", grant_id, {"grant_id": grant_id})
            return True
        return False

    # ── source relevance feedback ────────────────────────────────────────

    def record_memory_feedback(
        self,
        *,
        memory_id: str,
        namespace: str,
        verdict: str,
        question_hash: str,
        question_terms: list[str],
    ) -> dict:
        """Persist one owner rating per (memory, question signature).

        The raw question is never stored; only its hash and derived terms. A
        repeat rating for the same question updates the stored verdict, and
        every change appends an auditable ledger event."""
        existing = self._conn.execute(
            "SELECT feedback_id FROM memory_feedback WHERE memory_id=? AND question_hash=?",
            (memory_id, question_hash),
        ).fetchone()
        terms_json = json.dumps(sorted(set(question_terms)))
        now = _now()
        if existing:
            feedback_id = existing["feedback_id"]
            self._conn.execute(
                "UPDATE memory_feedback SET verdict=?, namespace=?, question_terms=?,"
                " created_at=? WHERE feedback_id=?",
                (verdict, namespace, terms_json, now, feedback_id),
            )
        else:
            feedback_id = _id("fb")
            self._conn.execute(
                "INSERT INTO memory_feedback(feedback_id, memory_id, namespace, verdict,"
                " question_hash, question_terms, created_at) VALUES (?,?,?,?,?,?,?)",
                (
                    feedback_id,
                    memory_id,
                    namespace,
                    verdict,
                    question_hash,
                    terms_json,
                    now,
                ),
            )
        self._conn.commit()
        self.event(
            "memory.feedback",
            memory_id,
            {
                "feedback_id": feedback_id,
                "memory_id": memory_id,
                "namespace": namespace,
                "verdict": verdict,
                "question_hash": question_hash,
            },
        )
        return {
            "feedback_id": feedback_id,
            "memory_id": memory_id,
            "namespace": namespace,
            "verdict": verdict,
            "question_hash": question_hash,
            "question_terms": sorted(set(question_terms)),
            "created_at": now,
        }

    def list_memory_feedback(self, namespace: str | None = None) -> list[dict]:
        if namespace:
            rows = self._conn.execute(
                "SELECT * FROM memory_feedback WHERE namespace=? ORDER BY created_at",
                (namespace,),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM memory_feedback ORDER BY created_at"
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["question_terms"] = json.loads(d["question_terms"] or "[]")
            out.append(d)
        return out

    def feedback_history(self, namespace: str | None = None) -> list[dict]:
        """Newest-first feedback history joined to its source memory.

        Inspectable by the owner (or the caller's own namespace); the raw
        question is never part of a row — only its hash and derived terms."""
        sql = (
            "SELECT f.*, m.claim AS claim, m.kind AS kind,"
            " m.approved_at AS approved_at, m.superseded_by AS superseded_by,"
            " m.expires_at AS expires_at"
            " FROM memory_feedback f JOIN memories m ON m.memory_id = f.memory_id"
        )
        args: list[Any] = []
        if namespace:
            sql += " WHERE f.namespace=?"
            args.append(namespace)
        sql += " ORDER BY f.created_at DESC, f.feedback_id DESC"
        out = []
        for r in self._conn.execute(sql, args).fetchall():
            d = dict(r)
            d["question_terms"] = json.loads(d["question_terms"] or "[]")
            out.append(d)
        return out

    def feedback_counts(self, memory_id: str) -> dict:
        rows = self._conn.execute(
            "SELECT verdict, COUNT(*) AS n FROM memory_feedback"
            " WHERE memory_id=? GROUP BY verdict",
            (memory_id,),
        ).fetchall()
        counts = {"relevant": 0, "not_relevant": 0}
        for r in rows:
            if r["verdict"] in counts:
                counts[r["verdict"]] = r["n"]
        return counts

    def touch_agent_grant(self, grant_id: str) -> None:
        self._conn.execute(
            "UPDATE agent_grants SET last_used_at=? WHERE grant_id=?",
            (_now(), grant_id),
        )
        self._conn.commit()

    def get_event(self, event_id: str) -> dict | None:
        row = self._conn.execute(
            "SELECT * FROM events WHERE event_id=?", (event_id,)
        ).fetchone()
        if not row:
            return None
        d = dict(row)
        d["payload"] = json.loads(d["payload"])
        return d

    def record_agent_access(self, grant: dict, action: str, payload: dict) -> dict:
        eid = self.event(
            f"agent.{action}",
            grant["grant_id"],
            {
                "grant_id": grant["grant_id"],
                "agent": grant["name"],
                "purpose": grant["purpose"],
                "namespace": grant["namespace"],
                **payload,
            },
        )
        self.touch_agent_grant(grant["grant_id"])
        row = self.get_event(eid) or {}
        return {
            "receipt_id": eid,
            "event_hash": row.get("hash", ""),
            "ts": row.get("ts", _now()),
            "action": action,
            "agent": grant["name"],
            "purpose": grant["purpose"],
        }

    def agent_access_log(self, limit: int = 50) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM events WHERE type IN"
            " ('agent.recall','agent.propose','agent.verify','agent.forget_request')"
            " ORDER BY rowid DESC LIMIT ?",
            (limit,),
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["payload"] = json.loads(d["payload"])
            out.append(d)
        return out

    # ── signed Memory Passports ──────────────────────────────────────────

    def create_passport(
        self,
        *,
        passport_id: str,
        namespace: str,
        purpose: str,
        created_by: str | None,
        created_at: str,
        expires_at: str,
        bundle: dict,
        bundle_hash: str,
        key_id: str,
        claims_count: int,
    ) -> None:
        self._conn.execute(
            "INSERT INTO passports(passport_id, namespace, purpose, created_by,"
            " created_at, expires_at, revoked_at, bundle, bundle_hash, key_id, claims_count)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                passport_id,
                namespace,
                purpose,
                created_by,
                created_at,
                expires_at,
                None,
                json.dumps(bundle, sort_keys=True),
                bundle_hash,
                key_id,
                claims_count,
            ),
        )
        self._conn.commit()

    def get_passport(self, passport_id: str) -> dict | None:
        row = self._conn.execute(
            "SELECT * FROM passports WHERE passport_id=?", (passport_id,)
        ).fetchone()
        return dict(row) if row else None

    def list_passports(self, limit: int = 50) -> list[dict]:
        rows = self._conn.execute(
            "SELECT passport_id, namespace, purpose, created_by, created_at,"
            " expires_at, revoked_at, bundle, bundle_hash, key_id, claims_count"
            " FROM passports ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]

    def revoke_passport(self, passport_id: str) -> bool:
        cur = self._conn.execute(
            "UPDATE passports SET revoked_at=? WHERE passport_id=? AND revoked_at IS NULL",
            (_now(), passport_id),
        )
        self._conn.commit()
        if cur.rowcount:
            self.event("passport.revoked", passport_id, {"passport_id": passport_id})
            return True
        return False

    @staticmethod
    def _memory_dict(r: sqlite3.Row) -> dict:
        d = dict(r)
        d["export_receipts"] = json.loads(d["export_receipts"])
        return d


def _normalize_claim(claim: str) -> str:
    import re as _re
    return " ".join(_re.sub(r"[^\w\s]", "", claim.lower()).split())
