"""Lightweight UI regression checks for the consolidated control room and
verification pages (markup, copy, deep links, and shared badge tones)."""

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
        f"/memory/candidates/{cand['candidate_id']}/approve",
        headers=OWNER,
    )
    assert r.status_code == 200, r.text
    return r.json()["memory_id"]


def test_owner_access_task_groups_and_guardrails_tab_are_ordered(client):
    home = client.get("/", headers=OWNER).text
    assert 'data-wtab="guardrails"' in home
    assert 'data-wpanel="guardrails"' in home
    assert 'data-wpanel="access"' in home

    access_start = home.index('id="access"')
    guardrails_start = home.index('id="guardrails"')
    assert access_start < guardrails_start
    access_html = home[access_start:guardrails_start]
    assert 'id="memory-controls"' not in access_html
    guardrails_html = home[guardrails_start:]
    assert 'id="memory-controls"' in guardrails_html

    ordered = [
        access_html.index(marker)
        for marker in (
            'id="access-connect"',
            'id="access-share"',
            'id="agent-preview"',
            'id="access-activity"',
        )
    ]
    assert ordered == sorted(ordered)
    for href, label in (
        ("#access-connect", "Connect an agent"),
        ("#access-share", "Share a snapshot"),
        ("#agent-preview", "Preview an action"),
        ("#access-activity", "Activity"),
    ):
        assert f'href="{href}"' in access_html
        assert label in access_html
    assert "Issue an agent key" in access_html
    assert "Issue a memory passport" in access_html
    assert "Pause new agent drafts" in guardrails_html


def test_owner_home_is_a_compact_workspace_with_review_and_lab_disclosed(client):
    home = client.get("/", headers=OWNER).text
    assert "OWNER WORKSPACE" in home
    assert "Your agent, on your side." not in home
    assert 'id="stepper"' not in home
    assert 'data-workspace-default="memories"' in home
    assert "Your memory" in home
    assert "Blocked by scan" in home
    assert 'class="lab-fold"' in home
    assert "Security lab" in home


def test_owner_ledger_shows_latest_events_with_older_disclosed(client, store):
    for i in range(12):
        store.event("scan.completed", f"scan_{i}")
    home = client.get("/", headers=OWNER).text
    ledger = home[home.index('id="ledger"'):home.index("Direct intake")]
    total = len(store.recent_events(50))
    assert f"{total} events total · latest 8 shown" in ledger
    assert f"Show {total - 8} older events" in ledger


def test_owner_reminders_dedupe_drafts_and_link_guardrails(client, store):
    r = client.post(
        "/intake/text",
        json={
            "content": "Dana prefers weekly summary notes on Thursdays.",
            "kind": "text",
        },
        headers=OWNER,
    )
    assert r.status_code == 200, r.text
    home = client.get("/", headers=OWNER).text
    assert 'data-workspace-default="queue"' in home
    assert 'class="wpanel active" data-wpanel="queue"' in home
    assert "Review drafts" in home
    assert 'id="nextstep"' not in home
    notifications_start = home.index('id="owner-notifications"')
    notifications_html = home[notifications_start:]
    assert "Pending proposals need review" not in notifications_html
    assert "Nothing needs attention" in notifications_html

    store.set_setting("pause_agent_proposals", "1")
    paused_home = client.get("/", headers=OWNER).text
    paused_start = paused_home.index('id="owner-notifications"')
    paused_html = paused_home[paused_start:]
    assert "New agent drafts are paused" in paused_html
    assert "1 item needs attention" in paused_html
    assert "openWorkspace('guardrails')" in paused_html
    assert "Pause new agent drafts" in paused_home
    assert 'id="ctlPause"' in paused_home and "checked" in paused_home


def test_owner_deep_links_support_access_guardrails_and_queue(client):
    home = client.get("/", headers=OWNER).text
    assert "const openParam = new URLSearchParams(location.search).get('open');" in home
    assert "['access', 'guardrails', 'queue'].includes(openParam)" in home
    assert "openWorkspace(openParam)" in home
    workspace_guard = (
        "if(!panels.length || "
        "!document.querySelector(`[data-wpanel=\"${name}\"]`)) return;"
    )
    assert workspace_guard in home


def test_verification_pages_use_shared_badge_tones(client):
    memory_id = _seed_owner_memory(client, "Dana prefers aisle seats on flights.")
    active_receipt = client.get(
        f"/receipt/{memory_id}", headers={"Accept": "text/html"}
    ).text
    assert "mc-badge-ok" in active_receipt
    assert 'class="badge' not in active_receipt

    missing_receipt = client.get(
        "/receipt/mem_missing", headers={"Accept": "text/html"}
    ).text
    assert "mc-badge-neutral" in missing_receipt
    assert 'class="badge' not in missing_receipt

    passport_id = client.post(
        "/passport",
        json={"purpose": "ui badge test", "expires_in_days": 7},
        headers=OWNER,
    ).json()["passport_id"]
    active_passport = client.get(
        f"/passport/{passport_id}", headers={"Accept": "text/html"}
    ).text
    assert "mc-badge-ok" in active_passport
    assert 'class="badge' not in active_passport

    assert (
        client.post(f"/passports/{passport_id}/revoke", headers=OWNER).status_code
        == 200
    )
    revoked_passport = client.get(
        f"/passport/{passport_id}", headers={"Accept": "text/html"}
    ).text
    assert "mc-badge-danger" in revoked_passport
    assert 'class="badge' not in revoked_passport

    assert client.post(f"/memory/{memory_id}/forget", headers=OWNER).status_code == 200

    memory_two = _seed_owner_memory(client, "Morgan prefers quiet hotels near trains.")
    passport_stale_id = client.post(
        "/passport",
        json={"purpose": "ui stale badge test", "expires_in_days": 7},
        headers=OWNER,
    ).json()["passport_id"]
    assert client.post(f"/memory/{memory_two}/forget", headers=OWNER).status_code == 200
    stale_passport = client.get(
        f"/passport/{passport_stale_id}", headers={"Accept": "text/html"}
    ).text
    assert "mc-badge-warn" in stale_passport
    assert 'class="badge' not in stale_passport

    missing_passport = client.get(
        "/passport/pass_missing", headers={"Accept": "text/html"}
    ).text
    assert "mc-badge-neutral" in missing_passport
    assert 'class="badge' not in missing_passport
