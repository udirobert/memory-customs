"""Lightweight UI regression checks for the consolidated control room and
verification pages (markup, copy, deep links, and shared badge tones)."""

from __future__ import annotations

from fastapi.testclient import TestClient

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
    assert '<div class="ws-kicker">Your memory</div>' in home
    assert '<h2 class="ws-title">' not in home
    assert "Blocked by scan" in home
    assert 'class="lab-fold"' in home
    assert "Security lab" in home
    assert 'class="owner-view"' in home
    assert 'class="owner-seal"' in home
    assert 'class="owner-menu"' in home
    assert 'class="eq"' in home
    assert "♪ sound on" not in home
    assert "Ask your agent or add a memory." not in home
    assert "Approve to save. Reject to discard." not in home
    assert '<span class="sr-label">border status</span>' in home
    assert 'class="landing-hero"' not in home
    assert 'id="how-it-works"' not in home
    assert 'id="for-evaluators"' not in home


def test_public_home_is_a_landing_page_before_the_demo_workspace(client):
    home = client.get("/").text
    assert "Approval-first memory for AI agents" in home
    assert "Agent memory" in home
    assert "with receipts." in home
    assert "that asks first." not in home

    assert "bricolage" in home
    assert (
        "For developers and teams building assistants that remember users "
        "across chats and sessions."
    ) in home
    assert 'class="lp-manifest"' in home
    assert "Memory manifest" in home
    assert "Scan cleared" in home
    assert "The user prefers aisle seats on flights." in home
    assert 'class="hero-btn primary" href="#try-it"' in home
    assert 'class="nav-cta" href="#try-it"' in home
    assert "What happens to a note" in home
    assert 'class="journey"' in home
    assert "Built for agents that remember people" not in home
    assert 'class="who-list"' not in home
    assert "Not a chatbot and not a vector database." in home
    assert "A memory layer with a gate in front of it" in home
    assert 'class="why-board"' in home
    assert 'class="compare-table"' not in home
    assert "Attacks are welcome. Silent writes are not." in home
    assert 'class="proof-zero"' in home
    assert "Your demo agent's desk" in home
    assert 'class="public-nav"' in home
    assert '<details class="lab-fold" id="lab-fold">' in home
    assert "Try to break the scanner" in home
    assert 'class="lane-evidence"' in home
    assert "valid JSON probe runs" in home
    assert "fallback ✓" in home
    assert "not a general accuracy claim" in home
    assert "not on the visitor's device" in home
    assert "a border post for agent memory" not in home
    assert "▸ your personal agent on a Fly.io Sprite" not in home
    assert "Your agent, on your side." not in home
    assert "stamp it yourself" not in home
    assert "watch it cross the border" not in home

    order = [
        'class="landing-hero"',
        'id="try-it"',
        'id="how-it-works"',
        'id="why"',
        'id="proof"',
        'id="demo-workspace"',
        'id="workspace"',
        'id="lab-fold"',
        'id="for-evaluators"',
        'id="statusRail"',
        'id="ledger"',
    ]
    positions = [home.index(marker) for marker in order]
    assert positions == sorted(positions)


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


def test_agent_chat_surface_has_run_trace_loader_and_context_cards(client):
    home = client.get("/", headers=OWNER).text
    assert "function loaderMarkup" in home
    assert "mc-loader-grid" in home
    assert "data-elapsed" in home
    assert "function buildAgentTrace" in home
    assert "function buildAgentContext" in home
    assert "function extractionLaneMeta" in home
    assert "Saved by delegated policy" in home
    assert "undo save" in home
    assert "b-extract" in home
    assert "function renderAgentRun" in home
    assert "Agent context" in home
    assert 'class="arun"' in home
    assert 'role="status"' in home
    assert "verify receipt ↗" in home
    assert "forget source" in home
    assert "confirmDecide('${cid}','approve', null, this)" in home
    assert "decide('${cid}','reject', null, this)" in home
    assert "confirmDecide('${cid}','approve','none', this)" in home
    assert ">Keep both</button>" in home
    assert ">Replace</button>" in home
    assert "openWorkspace('queue')" in home
    assert "prefers-reduced-motion" in home
    assert 'id="nosaveToggle"' in home
    assert "Ask without saving" in home
    assert "function paintNoSave" in home
    assert "no_save: noSave" in home
    assert "ask-only mode — not scanned, drafted, or saved." in home
    assert "/agent/chat/stream" in home
    assert "async function performChatStream" in home
    assert "data-stream-steps" in home
    assert "async function rateSource" in home
    assert "/feedback`" in home
    assert "Helpful" in home
    assert "Not relevant" in home
    assert "Applied source feedback" in home
    assert "ctx-fb" in home


def test_feedback_history_section_shows_demoted_sources(client):
    mid = _seed_owner_memory(client, "Dana prefers concise Friday updates.")
    question = "what does Dana prefer about Friday updates?"
    assert (
        client.post(
            f"/memory/{mid}/feedback",
            json={"verdict": "not_relevant", "question": question},
            headers=OWNER,
        ).status_code
        == 200
    )
    home = client.get("/", headers=OWNER).text
    assert 'id="feedback-history"' in home
    assert "Source feedback history" in home
    assert 'data-feedback-demoted' in home
    assert "Demoted sources" in home
    assert "1 rating · 1 demoted" in home
    assert "function refreshFeedbackHistory" in home
    assert "function feedbackBodyHtml" in home
    assert "refreshFeedbackHistory();" in home
    start = home.index('id="feedback-history"')
    history_html = home[: home.index("</details>", start)]
    assert "Dana prefers concise Friday updates" in history_html
    assert "✕ Demoted" in history_html
    assert question not in history_html


def test_correct_memory_flow_is_wired_in_control_room(client):
    memory_id = _seed_owner_memory(client, "Dana prefers concise Friday updates.")
    home = client.get("/", headers=OWNER).text
    assert f"correctMemory('{memory_id}', this)" in home
    assert "correct source" not in home
    assert 'onclick="correctMemory(' in home
    assert 'id="correctModal"' in home
    assert 'id="correctClaim"' in home
    assert "function submitCorrection" in home
    assert "/correct`" in home
    assert "/?open=queue#queue" in home
    assert "Nothing changes until you approve the correction in Review." in home
    ctx_correct = (
        "<button type=\"button\" class=\"ctx-link\" "
        "onclick=\"correctMemory('${mid}', this)\">correct</button>"
    )
    assert ctx_correct in home


def test_owner_memories_have_cards_and_records_views(client):
    _seed_owner_memory(client, "Dana prefers concise Friday updates.")
    home = client.get("/", headers=OWNER).text
    assert 'data-memview="cards"' in home
    assert 'data-memview="records"' in home
    assert 'id="memrecords"' in home
    assert 'id="memSort"' in home
    assert 'class="memrecords-scroll"' in home
    assert 'id="memrecords-body"' in home
    assert 'class="mr-claim">Dana prefers concise Friday updates' in home
    assert "receipt ↗" in home
    assert "setMemoryView(" in home and "applyMemoryView(" in home
    assert "sessionStorage.getItem('mc-memview')" in home
    assert ">Correct</button>" in home


def test_receipt_page_shows_verification_checks(client):
    memory_id = _seed_owner_memory(client, "Dana prefers aisle seats on flights.")
    active = client.get(
        f"/receipt/{memory_id}", headers={"Accept": "text/html"}
    ).text
    assert 'aria-label="Receipt verification checks"' in active
    assert "Committed event matches" in active
    assert "Ledger chain" in active
    assert "Memory status" in active
    assert "Active, recallable, and owner-approved" in active

    assert client.post(f"/memory/{memory_id}/forget", headers=OWNER).status_code == 200
    forgotten = client.get(
        f"/receipt/{memory_id}", headers={"Accept": "text/html"}
    ).text
    assert "Forgotten — content withheld, tombstone verified" in forgotten
    assert "Dana prefers aisle seats" not in forgotten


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


def test_memories_partial_renders_desk_panel_for_live_refresh(client):
    _seed_owner_memory(client, "I prefer aisle seats on flights.")
    r = client.get("/partials/memories", headers=OWNER)
    assert r.status_code == 200, r.text
    html = r.text
    assert 'id="profile"' in html
    assert "What I know about you" in html
    assert "aisle seats" in html
    assert "memitem" in html
    # the partial is a fragment, not the full control room
    assert "landing-hero" not in html
    assert 'id="queue"' not in html


def test_memories_partial_scoped_to_visitor_namespace(client):
    # first visit issues a visitor cookie; the partial must serve the same
    # namespace rather than the shared demo or owner memory
    first = client.get("/")
    assert first.status_code == 200
    cookie = first.cookies.get("mc_visitor")
    if cookie:  # cookie-aware client keeps it for the next request
        r = client.get("/partials/memories")
        assert r.status_code == 200
        assert "owner" not in r.text.split('id="profile"', 1)[0].lower()
    anon = client.get("/partials/memories")
    assert anon.status_code == 200
    assert 'id="profile"' in anon.text


def test_desk_live_refresh_wiring_is_present(client):
    home = client.get("/").text
    assert "function refreshMemoriesPanel" in home
    assert "/partials/memories" in home
    assert "refreshMemoriesPanel()" in home


def test_verdict_copy_distinguishes_empty_extraction_from_policy_stop(client):
    home = client.get("/").text
    assert "nothing quotable in that note" in home
    assert "policy stopped everything before your desk" in home
    assert "candidate(s)" not in home
    assert "function pluralize" in home


def test_theater_character_size_wins_over_cast_rule(client):
    home = client.get("/").text
    assert ".chr.tv-chr" in home


def test_visitor_policy_disclosure_renders_only_when_lane_enabled(client):
    # off by default in code: no disclosure, no policy mention in hero copy
    home = client.get("/").text
    assert 'id="visitor-policy"' not in home
    r = client.post(
        "/memory/controls",
        json={"auto_approve_visitor_low_risk": True},
        headers=OWNER,
    )
    assert r.status_code == 200, r.text
    home = client.get("/").text
    assert 'id="visitor-policy"' in home
    assert "What the visitor policy allows" in home
    assert "not your personal stamp" in home
    assert "visitor-low-risk-memory@v2" in home
    assert 'href="#visitor-policy"' in home


def test_visitor_cookie_secure_flag_follows_public_ingress_host(tmp_path):
    """On the real deployment the cookie must be Secure (TLS ingress), while
    local http tests keep a plain cookie so it round-trips."""
    from memory_customs.app import create_app
    from memory_customs.config import Settings
    from memory_customs.scanner import StaticScanner
    from memory_customs.store import Store

    settings = Settings(
        db_path=tmp_path / "t.db",
        elcaro_base_url="http://unused.local",
        elcaro_timeout_s=1.0,
        owner_token="tok",
        public_url="https://memory-customs-b3xki.sprites.app",
    )
    st = Store(tmp_path / "t.db")
    app = create_app(settings=settings, scanner=StaticScanner(), store=st)
    with TestClient(app) as c:
        # direct: Host matches public_url
        r = c.get("/", headers={"host": "memory-customs-b3xki.sprites.app"})
        cookie = r.headers.get("set-cookie", "")
        assert "mc_visitor" in cookie
        assert "Secure" in cookie
        # via the Sprites ingress: Host rewritten, x-forwarded-host preserved
        r = c.get(
            "/",
            headers={
                "host": "relay.sprites.dev",
                "x-forwarded-host": "memory-customs-b3xki.sprites.app",
                "x-forwarded-proto": "http",
            },
        )
        cookie = r.headers.get("set-cookie", "")
        assert "mc_visitor" in cookie
        assert "Secure" in cookie
        # plain local http: no Secure, so the cookie still round-trips
        r2 = c.get("/")
        cookie2 = r2.headers.get("set-cookie", "")
        if "mc_visitor" in cookie2:
            assert "Secure" not in cookie2
    st.close()
