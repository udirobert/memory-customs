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
    assert "Owner approval required" in home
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
