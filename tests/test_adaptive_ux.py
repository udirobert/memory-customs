"""Research-informed UX: queue controls, consequence previews, scope drawers,
expandable agent log details, and a stage-based next-step card."""

from __future__ import annotations

from conftest import OWNER


def _seed_owner_memory(client, content: str) -> str:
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


def test_public_home_has_queue_controls_and_consequence_copy(client):
    home = client.get("/").text
    assert 'id="nextstep"' in home
    assert 'data-next-stage="start"' in home
    assert "Start with one true thing." in home
    assert "Dismiss next step" in home
    assert 'data-qfilter="all"' in home
    assert 'data-qfilter="contradiction"' in home
    assert 'id="queueSort"' in home
    assert 'title="Conflicts first, then sensitive drafts"' in home
    assert 'id="queue-order-note"' not in home
    assert 'id="queue-main"' in home
    assert 'id="queue-more"' in home
    # Feedforward copy is rendered with the page so confirmations explain
    # consequences before the request is sent.
    assert "Approve & replace this memory?" in home
    assert "Approve alongside the old memory?" in home
    assert "Forget this memory?" in home
    assert "Revoke this agent key?" in home
    assert "Revoke this passport?" in home
    assert "Sign this memory passport?" in home
    # Owner-only scope drawers and log details stay absent for the public.
    assert "What this key can see" not in home
    assert "What this passport reveals" not in home
    assert "Why allowed" not in home


def test_owner_home_exposes_conflict_preview_scopes_and_log_details(client):
    old_id = _seed_owner_memory(client, "Dana prefers concise Friday updates.")
    grant = client.post(
        "/agent/grants",
        json={
            "name": "Claude Desktop",
            "purpose": "personal assistant",
            "namespace": "owner",
            "scopes": ["recall", "propose", "verify", "forget"],
            "expires_in_days": 30,
        },
        headers=OWNER,
    ).json()
    recalled = client.post(
        "/agent/recall",
        json={"question": "what does Dana prefer?"},
        headers={"Authorization": f"Bearer {grant['token']}"},
    )
    assert recalled.status_code == 200, recalled.text
    passport = client.post(
        "/passport",
        json={"purpose": "ui test", "expires_in_days": 7},
        headers=OWNER,
    ).json()

    intake = client.post(
        "/intake/text",
        json={"content": "Dana prefers weekly Friday updates.", "kind": "text"},
        headers=OWNER,
    )
    assert intake.status_code == 200, intake.text
    pending = client.get("/memory/pending", headers=OWNER).json()["candidates"]
    contra = next(c for c in pending if c["policy_state"] == "contradiction_review")
    assert contra["conflict_ids"] == [old_id]
    assert contra["conflicts"][0]["claim"] == "Dana prefers concise Friday updates"

    home = client.get("/", headers=OWNER).text
    assert 'data-workspace-default="queue"' in home
    assert 'class="wpanel active" data-wpanel="queue"' in home
    assert 'id="nextstep"' not in home
    assert 'data-conflict-claim="Dana prefers concise Friday updates"' in home
    assert "confirmDecide(" in home
    assert 'data-sensitivity="' in home
    assert "What this key can see &amp; do" in home
    assert "approved claim" in home and "in <code>owner</code> only" in home
    assert "What this passport reveals" in home
    assert passport["passport_id"] in home
    assert 'class="logitem"' in home
    assert "Why allowed" in home
    assert "Context boundary" in home
    assert "Ledger receipt" in home
    assert grant["grant"]["token_prefix"] in home


def test_owner_next_step_stage_moves_from_access_to_ask(client):
    _seed_owner_memory(client, "Dana prefers concise Friday updates.")
    home = client.get("/", headers=OWNER).text
    assert 'data-next-stage="access"' in home
    assert "Your memory is live." in home
    assert "Set up access" in home

    client.post(
        "/passport",
        json={"purpose": "ui test", "expires_in_days": 7},
        headers=OWNER,
    )
    home = client.get("/", headers=OWNER).text
    assert 'data-next-stage="ask"' in home
    assert "Ask it back" in home
