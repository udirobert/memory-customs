"""Global memory controls, view-as-agent preview, and passport timelines."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

from conftest import OWNER


def _seed_owner_memory(
    client, content: str = "Dana prefers concise Friday updates."
) -> str:
    r = client.post(
        "/intake/text",
        json={"content": content, "kind": "text"},
        headers=OWNER,
    )
    assert r.status_code == 200, r.text
    cand = next(
        c
        for c in r.json()["candidates"]
        if c["policy_state"] in {"pending", "contradiction_review"}
    )
    r = client.post(
        f"/memory/candidates/{cand['candidate_id']}/approve", headers=OWNER
    )
    assert r.status_code == 200, r.text
    return r.json()["memory_id"]


def _grant(client, **overrides):
    body = {
        "name": "Claude Desktop",
        "purpose": "personal assistant",
        "namespace": "owner",
        "scopes": ["recall", "propose", "verify", "forget"],
        "expires_in_days": 30,
        **overrides,
    }
    r = client.post("/agent/grants", json=body, headers=OWNER)
    assert r.status_code == 200, r.text
    return r.json()


def _bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_memory_controls_persist_and_enforce_pause_retention_and_namespace(
    client, store
):
    assert client.get("/memory/controls").status_code == 403
    assert client.post("/memory/controls", json={}).status_code == 403

    defaults = client.get("/memory/controls", headers=OWNER).json()
    assert defaults["controls"] == {
        "pause_agent_proposals": False,
        "auto_approve_owner_low_risk": False,
        "auto_approve_visitor_low_risk": False,
        "default_retention_days": 0,
        "default_agent_namespace": "owner",
        "approval_required": True,
    }
    assert defaults["stats"]["owner_approved_count"] == 0

    bad_retention = client.post(
        "/memory/controls",
        json={"default_retention_days": -1},
        headers=OWNER,
    )
    assert bad_retention.status_code == 422
    bad_namespace = client.post(
        "/memory/controls",
        json={"default_agent_namespace": "Bad Namespace!"},
        headers=OWNER,
    )
    assert bad_namespace.status_code == 422

    updated = client.post(
        "/memory/controls",
        json={
            "pause_agent_proposals": True,
            "default_retention_days": 30,
            "default_agent_namespace": "vault",
        },
        headers=OWNER,
    )
    assert updated.status_code == 200, updated.text
    controls = updated.json()["controls"]
    assert controls["pause_agent_proposals"] is True
    assert controls["default_retention_days"] == 30
    assert controls["default_agent_namespace"] == "vault"
    assert client.get("/memory/controls", headers=OWNER).json()["controls"] == controls
    assert store.verify_chain()["verified"] is True

    # The owner-only controls panel renders the saved values.
    home = client.get("/", headers=OWNER).text
    assert 'id="memory-controls"' in home
    assert "Owner approval lock" in home
    assert 'id="ctlPause" checked' in home
    assert 'value="vault"' in home
    assert 'id="agent-preview"' in home

    # Default agent namespace applies when a new key does not specify one.
    defaulted = client.post(
        "/agent/grants",
        json={"name": "Vault agent", "scopes": ["recall"]},
        headers=OWNER,
    )
    assert defaulted.status_code == 200, defaulted.text
    assert defaulted.json()["grant"]["namespace"] == "vault"

    # Retention applies to future approvals that have no explicit expiry.
    mid = _seed_owner_memory(client, "Dana prefers concise Friday updates.")
    memory = next(m for m in client.get("/memory", headers=OWNER).json() if m["memory_id"] == mid)
    assert memory["expires_at"]
    expires = datetime.fromisoformat(memory["expires_at"])
    delta = expires - datetime.now(UTC)
    assert timedelta(days=29) < delta <= timedelta(days=31)
    stats = client.get("/memory/controls", headers=OWNER).json()["stats"]
    assert stats["owner_approved_count"] == 1

    # Paused proposals are refused (REST + MCP) without touching memory.
    owner_grant = _grant(client, scopes=["recall", "propose"])
    headers = _bearer(owner_grant["token"])
    pending_before = len(client.get("/memory/pending", headers=OWNER).json()["candidates"])
    paused = client.post(
        "/agent/propose",
        json={"content": "Dana prefers tea."},
        headers=headers,
    )
    assert paused.status_code == 409
    assert "paused" in paused.json()["detail"]
    mcp_paused = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "propose_memory", "arguments": {"content": "Dana prefers tea."}},
        },
        headers=headers,
    ).json()
    assert "paused" in mcp_paused["error"]["message"]
    assert len(client.get("/memory/pending", headers=OWNER).json()["candidates"]) == pending_before

    # Resume proposals; the same call now queues a proposal normally.
    resumed = client.post(
        "/memory/controls",
        json={
            "pause_agent_proposals": False,
            "default_retention_days": 30,
            "default_agent_namespace": "vault",
        },
        headers=OWNER,
    )
    assert resumed.status_code == 200
    accepted = client.post(
        "/agent/propose",
        json={"content": "Dana prefers tea."},
        headers=headers,
    )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["candidates"]


def test_agent_preview_shows_only_scoped_approved_claims_and_writes_no_receipt(client):
    dana_id = _seed_owner_memory(client, "Dana prefers concise Friday updates.")
    pending = client.post(
        "/intake/text",
        json={"content": "I promised Mum I would call her this weekend.", "kind": "text"},
        headers=OWNER,
    )
    assert pending.status_code == 200
    grant = _grant(client, scopes=["recall", "verify"])
    grant_id = grant["grant"]["grant_id"]
    log_before = len(client.get("/agent/access-log", headers=OWNER).json()["events"])

    assert client.post(
        "/agent/preview", json={"grant_id": grant_id, "question": "Dana?"}
    ).status_code == 403
    preview = client.post(
        "/agent/preview",
        json={"grant_id": grant_id, "question": "what does Dana prefer?"},
        headers=OWNER,
    )
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["preview"] is True
    assert body["receipt_written"] is False
    assert body["allowed"] is True
    assert body["returned_count"] == 1
    assert body["memories"][0]["memory_id"] == dana_id
    assert body["memories"][0]["claim"] == "Dana prefers concise Friday updates"
    assert body["memories"][0]["receipt_hash"].startswith("sha256:")
    assert body["memories"][0]["verify_path"] == f"/receipt/{dana_id}"
    assert body["withheld"]["pending_proposals"] == 1
    assert body["would_write_receipt"]["action"] == "recall"
    assert body["would_write_receipt"]["memory_ids"] == [dana_id]
    assert "no read receipt was written" in body["note"].lower()
    assert "Mum" not in json.dumps(body)
    # Preview is a dry run: no agent access event was added.
    log_after = len(client.get("/agent/access-log", headers=OWNER).json()["events"])
    assert log_after == log_before

    # Missing recall scope and revoked keys report the real refusal reason.
    verify_only = _grant(client, name="Verifier", scopes=["verify"])
    denied = client.post(
        "/agent/preview",
        json={"grant_id": verify_only["grant"]["grant_id"], "question": "Dana?"},
        headers=OWNER,
    ).json()
    assert denied["allowed"] is False
    assert "lacks the recall scope" in denied["reason"]
    assert denied["memories"] == []

    client.post(f"/agent/grants/{grant_id}/revoke", headers=OWNER)
    revoked = client.post(
        "/agent/preview",
        json={"grant_id": grant_id, "question": "Dana?"},
        headers=OWNER,
    ).json()
    assert revoked["allowed"] is False
    assert "revoked" in revoked["reason"]
    assert len(client.get("/agent/access-log", headers=OWNER).json()["events"]) == log_before


def test_export_contains_only_active_approved_owner_memories(client):
    assert client.get("/memory/export").status_code == 403
    mid = _seed_owner_memory(client, "Dana prefers concise Friday updates.")
    pending = client.post(
        "/intake/text",
        json={"content": "I promised Mum I would call her this weekend.", "kind": "text"},
        headers=OWNER,
    )
    assert pending.status_code == 200
    r = client.get("/memory/export", headers=OWNER)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["namespace"] == "owner"
    assert data["count"] == 1
    assert data["memories"][0]["memory_id"] == mid
    assert data["memories"][0]["claim"] == "Dana prefers concise Friday updates"
    assert data["memories"][0]["receipt_hash"].startswith("sha256:")
    assert data["memories"][0]["verify_path"] == f"/receipt/{mid}"
    assert "Mum" not in json.dumps(data)
    client.post(f"/memory/{mid}/forget", headers=OWNER)
    assert client.get("/memory/export", headers=OWNER).json()["count"] == 0


def test_passport_timeline_reports_issuance_forget_revoke_and_expiry(client, store):
    dana_id = _seed_owner_memory(client, "Dana prefers concise Friday updates.")
    _seed_owner_memory(client, "I prefer aisle seats on flights.")
    bundle = client.post(
        "/passport",
        json={"purpose": "timeline test", "expires_in_days": 7},
        headers=OWNER,
    ).json()
    pid = bundle["passport_id"]
    active = client.get(f"/passport/{pid}").json()
    si = active["since_issuance"]
    assert si["covered"] == 2
    assert si["active_in_ledger"] == 2
    assert si["withheld"] == 0
    assert si["passport_status"] == "active"
    labels = [e["label"] for e in si["changes"]]
    assert "Passport issued" in labels
    assert "No changes since issuance" in labels

    assert client.post(f"/memory/{dana_id}/forget", headers=OWNER).status_code == 200
    stale = client.get(f"/passport/{pid}").json()
    assert stale["status"] == "stale"
    si = stale["since_issuance"]
    assert si["covered"] == 2
    assert si["active_in_ledger"] == 1
    assert si["withheld"] == 1
    forgotten = next(e for e in si["changes"] if e["kind"] == "claim_forgotten")
    assert forgotten["at"]
    assert "Dana prefers concise" not in json.dumps(si)
    page = client.get(f"/passport/{pid}", headers={"Accept": "text/html"}).text
    assert "Since issuance" in page
    assert "Claim withheld — forgotten" in page
    assert "Ledger head at verification" in page
    assert "Dana prefers concise" not in page

    assert client.post(f"/passports/{pid}/revoke", headers=OWNER).status_code == 200
    revoked = client.get(f"/passport/{pid}").json()
    assert revoked["status"] == "revoked"
    kinds = [e["kind"] for e in revoked["since_issuance"]["changes"]]
    assert "revoked" in kinds
    revoke_event = next(
        e for e in revoked["since_issuance"]["changes"] if e["kind"] == "revoked"
    )
    assert revoke_event["at"]
    revoked_page = client.get(
        f"/passport/{pid}", headers={"Accept": "text/html"}
    ).text
    assert "Passport revoked" in revoked_page
    assert "Since issuance" in revoked_page

    # Expired passports also explain the withholding in the timeline.
    _seed_owner_memory(client, "I prefer a window seat.")
    pid2 = client.post(
        "/passport",
        json={"purpose": "expiry test", "expires_in_days": 7},
        headers=OWNER,
    ).json()["passport_id"]
    store._conn.execute(
        "UPDATE passports SET expires_at='2000-01-01T00:00:00+00:00' WHERE passport_id=?",
        (pid2,),
    )
    store._conn.commit()
    expired = client.get(f"/passport/{pid2}").json()
    assert expired["status"] == "expired"
    assert "expired" in [e["kind"] for e in expired["since_issuance"]["changes"]]


def test_preview_actions_paused_mcp_and_revoked_or_expired_grants(client, store):
    mid = _seed_owner_memory(client, "Dana prefers concise Friday updates.")
    grant = _grant(client)
    gid = grant["grant"]["grant_id"]
    headers = _bearer(grant["token"])
    log_before = len(client.get("/agent/access-log", headers=OWNER).json()["events"])
    pending_before = len(client.get("/memory/pending", headers=OWNER).json()["candidates"])

    proposed = client.post(
        "/agent/preview",
        json={"grant_id": gid, "action": "propose", "content": "Dana prefers tea."},
        headers=OWNER,
    )
    assert proposed.status_code == 200, proposed.text
    body = proposed.json()
    assert body["allowed"] is True
    assert body["approval_required"] is True
    assert "Review" in body["approval_step"]
    assert body["would_write_receipt"]["action"] == "propose"
    assert body["would_write_receipt"]["content_chars"] == len("Dana prefers tea.")
    plan = {a["action"]: a for a in body["actions"]}
    assert all(plan[a]["allowed"] for a in ("recall", "propose", "verify", "forget"))

    verified = client.post(
        "/agent/preview",
        json={"grant_id": gid, "action": "verify", "memory_id": mid},
        headers=OWNER,
    ).json()
    assert verified["allowed"] is True
    assert verified["approval_required"] is False
    assert verified["verification"]["memory_id"] == mid
    assert verified["verification"]["verified"] is True
    assert verified["verification"]["claim"] == "Dana prefers concise Friday updates"
    assert verified["would_write_receipt"]["action"] == "verify"

    forgotten = client.post(
        "/agent/preview",
        json={"grant_id": gid, "action": "forget", "memory_id": mid},
        headers=OWNER,
    ).json()
    assert forgotten["allowed"] is True
    assert forgotten["approval_required"] is True
    assert "confirm" in forgotten["approval_step"].lower()
    assert forgotten["target"]["memory_id"] == mid
    assert forgotten["would_write_receipt"]["action"] == "forget_request"
    assert any(
        m["memory_id"] == mid for m in client.get("/memory", headers=OWNER).json()
    )
    assert len(client.get("/agent/access-log", headers=OWNER).json()["events"]) == log_before
    assert (
        len(client.get("/memory/pending", headers=OWNER).json()["candidates"])
        == pending_before
    )

    # Paused proposals show the real refusal in preview and through MCP.
    assert client.post(
        "/memory/controls", json={"pause_agent_proposals": True}, headers=OWNER
    ).status_code == 200
    paused = client.post(
        "/agent/preview",
        json={"grant_id": gid, "action": "propose", "content": "Dana prefers tea."},
        headers=OWNER,
    ).json()
    assert paused["allowed"] is False
    assert "paused" in paused["reason"]
    assert "409" in paused["reason"]
    assert {a["action"]: a for a in paused["actions"]}["propose"]["allowed"] is False
    mcp_paused = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 9,
            "method": "tools/call",
            "params": {
                "name": "propose_memory",
                "arguments": {"content": "Dana prefers tea."},
            },
        },
        headers=headers,
    ).json()
    assert "paused" in mcp_paused["error"]["message"]
    assert len(client.get("/agent/access-log", headers=OWNER).json()["events"]) == log_before
    assert (
        len(client.get("/memory/pending", headers=OWNER).json()["candidates"])
        == pending_before
    )

    # Scope refusals are reported per action without writing anything.
    verify_only = _grant(client, name="Verifier", scopes=["verify"])
    vgid = verify_only["grant"]["grant_id"]
    denied = client.post(
        "/agent/preview",
        json={"grant_id": vgid, "action": "forget", "memory_id": mid},
        headers=OWNER,
    ).json()
    assert denied["allowed"] is False
    assert "lacks the forget scope" in denied["reason"]
    plan = {a["action"]: a for a in denied["actions"]}
    assert plan["verify"]["allowed"] is True
    assert plan["recall"]["allowed"] is False

    # Missing memory ids are validation errors, not implicit memory reads.
    assert client.post(
        "/agent/preview",
        json={"grant_id": gid, "action": "verify"},
        headers=OWNER,
    ).status_code == 422

    # Revoked and expired grants fail closed in preview for every action.
    client.post(f"/agent/grants/{gid}/revoke", headers=OWNER)
    revoked = client.post(
        "/agent/preview",
        json={"grant_id": gid, "action": "verify", "memory_id": mid},
        headers=OWNER,
    ).json()
    assert revoked["allowed"] is False
    assert "revoked" in revoked["reason"]
    assert revoked["would_write_receipt"] is None
    assert all(not a["allowed"] for a in revoked["actions"])

    expired_grant = _grant(client, name="Expired")
    egid = expired_grant["grant"]["grant_id"]
    store._conn.execute(
        "UPDATE agent_grants SET expires_at=? WHERE grant_id=?",
        ("2000-01-01T00:00:00+00:00", egid),
    )
    store._conn.commit()
    expired = client.post(
        "/agent/preview",
        json={"grant_id": egid, "action": "recall", "question": "Dana?"},
        headers=OWNER,
    ).json()
    assert expired["allowed"] is False
    assert "expired" in expired["reason"]
    assert "401" in expired["reason"]


def test_owner_passport_list_reports_stale_and_invalid_with_fresh_shortcut(client, store):
    mid = _seed_owner_memory(client, "Dana prefers concise Friday updates.")
    first = client.post(
        "/passport",
        json={"purpose": "status test", "expires_in_days": 7},
        headers=OWNER,
    ).json()
    pid = first["passport_id"]
    listed = next(
        p for p in client.get("/passports", headers=OWNER).json()["passports"]
        if p["passport_id"] == pid
    )
    assert listed["status"] == "active"
    assert listed["active_claims"] == 1 and listed["withheld_claims"] == 0

    row = store.get_passport(pid)
    tampered = json.loads(row["bundle"])
    tampered["claims"][0]["claim"] = "Tampered claim"
    store._conn.execute(
        "UPDATE passports SET bundle=? WHERE passport_id=?",
        (json.dumps(tampered, sort_keys=True), pid),
    )
    store._conn.commit()
    listed = next(
        p for p in client.get("/passports", headers=OWNER).json()["passports"]
        if p["passport_id"] == pid
    )
    assert listed["status"] == "invalid"
    assert listed["active_claims"] == 0 and listed["withheld_claims"] == 1

    second = client.post(
        "/passport",
        json={"purpose": "fresh copy test", "expires_in_days": 7},
        headers=OWNER,
    ).json()
    pid2 = second["passport_id"]
    assert client.post(f"/memory/{mid}/forget", headers=OWNER).status_code == 200
    listed = next(
        p for p in client.get("/passports", headers=OWNER).json()["passports"]
        if p["passport_id"] == pid2
    )
    assert listed["status"] == "stale"
    assert listed["active_claims"] == 0 and listed["withheld_claims"] == 1
    home = client.get("/", headers=OWNER).text
    assert "mc-badge-warn" in home and "stale" in home
    assert "issue fresh passport ↗" in home
    verify_page = client.get(
        f"/passport/{pid2}", headers={"Accept": "text/html"}
    ).text
    assert "Owner: issue fresh passport" in verify_page
    assert "/?open=access#access" in verify_page


def test_owner_notifications_reminders_and_digest_are_owner_scoped(client, store):
    assert client.get("/owner/notifications").status_code == 403
    assert client.post("/owner/notifications/digest").status_code == 403
    controls = client.post(
        "/memory/controls",
        json={
            "pause_agent_proposals": False,
            "default_retention_days": 1,
            "default_agent_namespace": "owner",
        },
        headers=OWNER,
    )
    assert controls.status_code == 200, controls.text
    _seed_owner_memory(client, "Dana prefers concise Friday updates.")
    aisle = _seed_owner_memory(client, "I prefer aisle seats on flights.")
    passport = client.post(
        "/passport",
        json={"purpose": "notification test", "expires_in_days": 7},
        headers=OWNER,
    ).json()
    assert client.post(f"/memory/{aisle}/forget", headers=OWNER).status_code == 200
    assert client.post(
        "/intake/text",
        json={"content": "I promised Mum I would call her this weekend.", "kind": "text"},
        headers=OWNER,
    ).status_code == 200
    assert client.post(
        "/intake/text",
        json={"content": "Visitor prefers jasmine tea.", "kind": "text"},
    ).status_code == 200

    r = client.get("/owner/notifications", headers=OWNER)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["namespace"] == "owner"
    counts = data["counts"]
    assert counts["pending_proposals"] == 1
    assert counts["expiring_soon"] == 1
    assert counts["passports_needing_refresh"] == 1
    assert counts["proposals_paused"] is False
    kinds = {rem["kind"] for rem in data["reminders"]}
    assert {"pending_proposals", "memory_expiring", "passport_refresh"} <= kinds
    digest = data["digest"]
    assert "Review queue" in digest
    assert "Expiring in the next 7 days" in digest
    assert "Passports needing a fresh copy" in digest
    assert "Dana prefers concise Friday updates" in digest
    assert "Mum" in digest
    assert "Visitor prefers jasmine tea" not in digest
    assert "aisle seats" not in digest
    assert passport["passport_id"] in json.dumps(data["reminders"])

    refreshed = client.post("/owner/notifications/digest", headers=OWNER)
    assert refreshed.status_code == 200, refreshed.text
    payload = refreshed.json()
    assert payload["event_id"]
    assert "Dana prefers concise Friday updates" in payload["digest"]
    events = store.recent_events(20)
    digest_event = next(e for e in events if e["type"] == "owner.notifications.digest")
    assert "Dana" not in json.dumps(digest_event)
    assert store.verify_chain()["verified"] is True

    owner_home = client.get("/", headers=OWNER).text
    assert 'id="owner-notifications"' in owner_home
    assert "refresh digest" in owner_home
    public_home = client.get("/").text
    assert 'id="owner-notifications"' not in public_home
    assert "refresh digest" not in public_home
