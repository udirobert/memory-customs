"""Creative-interface upgrades: seals, structured chat, handoff, tuning, rail."""

from __future__ import annotations

from conftest import OWNER
from memory_customs import recall_tuning
from memory_customs.seal import seal_svg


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
    qs = "?supersede=none" if cand["policy_state"] == "contradiction_review" else ""
    r = client.post(
        f"/memory/candidates/{cand['candidate_id']}/approve{qs}",
        headers=OWNER,
    )
    assert r.status_code == 200, r.text
    return r.json()["memory_id"]


def _event_count(client) -> int:
    return len(client.get("/events", headers=OWNER).json())


def test_hash_seal_is_deterministic_and_wired_everywhere(client):
    mid = _seed_owner_memory(client, "Dana prefers concise Friday updates.")
    receipt = client.get(f"/receipt/{mid}").json()
    key = receipt["receipt_hash"].removeprefix("sha256:")

    one = client.get(f"/seal/{key}.svg")
    two = client.get(f"/seal/{key}.svg")
    assert one.status_code == two.status_code == 200
    assert one.headers["content-type"].startswith("image/svg+xml")
    assert one.text == two.text
    assert "Memory Customs seal" in one.text
    assert one.text != client.get("/seal/" + "0" * 64 + ".svg").text
    assert client.get("/seal/not-hex.svg").status_code == 404
    assert seal_svg(receipt["receipt_hash"]) == seal_svg(key)

    home = client.get("/", headers=OWNER).text
    assert f'src="/seal/{key}.svg"' in home
    assert home.count(f'/seal/{key}.svg') >= 2  # card + records table
    assert "function sealGroup" in home
    assert "function sealNormalize" in home
    assert "CUSTOMS SEAL" in home

    page = client.get(
        f"/receipt/{mid}", headers={"Accept": "text/html"}
    ).text
    assert f'src="/seal/{key}.svg"' in page
    assert "Customs seal" in page
    assert f"/receipt/{mid}/og.png" in page
    assert "og:image" in page

    card = client.get(f"/receipt/{mid}/og.png")
    assert card.status_code == 200
    assert card.headers["content-type"] == "image/png"
    assert card.content.startswith(b"\x89PNG\r\n\x1a\n")
    assert card.content == client.get(f"/receipt/{mid}/og.png").content
    assert client.get("/receipt/mem_missing/og.png").status_code == 404

    # The share card shows the claim while the receipt is active, but drops it
    # when the memory is forgotten so link previews fail closed too.
    assert client.post(f"/memory/{mid}/forget", headers=OWNER).status_code == 200
    forgotten = client.get(f"/receipt/{mid}/og.png")
    assert forgotten.status_code == 200
    assert forgotten.content.startswith(b"\x89PNG\r\n\x1a\n")
    assert forgotten.content != card.content


def test_agent_chat_returns_short_answer_and_inline_conflict_actions(client):
    old_id = _seed_owner_memory(client, "Dana prefers concise Friday updates.")

    question = client.post(
        "/agent/chat", json={"message": "when does Dana want updates?"}, headers=OWNER
    ).json()
    assert question["short_answer"] == "Dana prefers concise Friday updates"

    ask_only = client.post(
        "/agent/chat",
        json={"message": "Remember that Dana prefers tea.", "no_save": True},
        headers=OWNER,
    ).json()
    assert ask_only["short_answer"] == "Nothing was saved — ask-only is on."

    conflict = client.post(
        "/agent/chat",
        json={"message": "Remember that Dana prefers weekly Friday updates."},
        headers=OWNER,
    ).json()
    assert conflict["kind"] == "note"
    assert "waiting for your stamp" in conflict["short_answer"]
    cand = conflict["intake"]["candidates"][0]
    assert cand["policy_state"] == "contradiction_review"
    assert cand["conflict_ids"] == [old_id]
    assert cand["conflicts"][0]["claim"] == "Dana prefers concise Friday updates"

    home = client.get("/", headers=OWNER).text
    assert "Short answer" in home
    assert "function buildShortAnswer" in home
    assert "actx-fold" in home
    assert "j.site_help" in home
    assert "const hasContext = j.kind === 'question'" in home
    assert "Agent context · evidence" in home
    assert "actions</span>" in home
    assert "ctx-diff" in home
    assert "Was</span>" in home and "Now</span>" in home
    assert "confirmDecide('${cid}','approve','${conflictId}', this)\">Replace" in home
    assert "confirmDecide('${cid}','approve','none', this)\">Keep both" in home
    assert "Nothing saved · ask-only" in home


def test_handoff_manifest_and_live_scope_preview(client):
    grant = client.post(
        "/agent/grants",
        json={
            "name": "Coding agent",
            "purpose": "handoff test",
            "namespace": "owner",
            "scopes": ["recall", "propose"],
            "expires_in_days": 30,
        },
        headers=OWNER,
    )
    assert grant.status_code == 200, grant.text
    txt = client.get("/llms.txt")
    assert txt.status_code == 200
    assert txt.headers["content-type"].startswith("text/plain")
    assert "Memory Customs" in txt.text
    assert "Authorization: Bearer" in txt.text
    assert "POST /agent/recall" in txt.text
    assert "POST /mcp" in txt.text
    assert "forget request" in txt.text
    assert "owner" in txt.text.lower()

    home = client.get("/", headers=OWNER).text
    assert 'id="access-handoff"' in home
    assert "Copy for your coding agent" in home
    assert "/llms.txt" in home
    assert "function handoffPromptText" in home
    assert "function copyHandoff(" in home
    assert "function handoffCurlText" in home
    assert "function handoffMcpConfig" in home
    assert 'id="scopeLive"' in home
    assert "function updateScopePreview" in home
    assert "function updatePreviewGrantScope" in home
    assert "data-scopes=" in home
    assert 'id="previewScopeNote"' in home
    assert "onchange=\"updateScopePreview()\"" in home


def test_recorded_sound_assets_and_first_memory_ritual(client):
    home = client.get("/", headers=OWNER).text
    for name in ("stamp", "paper", "tear", "tick"):
        body = client.get(f"/static/{name}.wav")
        assert body.status_code == 200
        assert body.headers["content-type"].startswith("audio/")
        assert body.content.startswith(b"RIFF")
        assert f"/static/{name}.wav" in home
    assert "function playSound" in home
    assert "playSound('stamp'" in home
    assert "playSound('tear'" in home
    assert "playSound('paper'" in home
    assert "function announceFirstMemory" in home
    assert "First memory filed." in home
    assert "first-memory-toast" in home
    assert "prefers-reduced-motion" in home
    # Owner view omits the visitor stepper; paintSteps must not abort the script.
    assert "if(!el) return;" in home
    # The rail count is incremented before the toast; use the pre-update flag.
    assert "const wasFirst = action !== 'reject' && approvedNow === 0;" in home
    assert "announceFirstMemory(claim, wasFirst)" in home


def test_owner_recall_tuning_preview_and_versioned_save(client, store):
    old_id = _seed_owner_memory(client, "Dana prefers concise Friday updates.")
    new_id = _seed_owner_memory(client, "Dana prefers detailed Monday updates.")
    store._conn.execute(
        "UPDATE memories SET approved_at=? WHERE memory_id=?",
        ("2025-01-01T00:00:00+00:00", old_id),
    )
    store._conn.commit()
    question = "what does Dana prefer about Monday Friday updates?"

    assert client.get("/memory/recall-tuning").status_code == 403
    assert client.post("/memory/recall-tuning", json={}).status_code == 403
    assert client.post(
        "/memory/recall-tuning/preview", json={"question": question}
    ).status_code == 403

    defaults = client.get("/memory/recall-tuning", headers=OWNER).json()
    assert defaults["tuning"] == recall_tuning.DEFAULTS
    assert defaults["version"] == 1
    assert defaults["bounds"]["feedback_weight"] == {"min": 0.0, "max": 1.5}
    assert defaults["history"] == []
    assert "not tunable" in defaults["note"]

    bad_high = {
        "feedback_weight": 9,
        "recency_weight": 0,
        "expiry_penalty": 0,
        "semantic_weight": 0.4,
    }
    bad_low = {
        "feedback_weight": 1,
        "recency_weight": -1,
        "expiry_penalty": 0,
        "semantic_weight": 0.4,
    }
    assert client.post(
        "/memory/recall-tuning", json=bad_high, headers=OWNER
    ).status_code == 422
    assert client.post(
        "/memory/recall-tuning", json=bad_low, headers=OWNER
    ).status_code == 422

    events_before = _event_count(client)
    preview = client.post(
        "/memory/recall-tuning/preview",
        json={
            "question": question,
            "tuning": {
                "feedback_weight": 1.0,
                "recency_weight": 0.5,
                "expiry_penalty": 0.0,
                "semantic_weight": 0.4,
            },
        },
        headers=OWNER,
    )
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["preview"] is True
    assert body["receipt_written"] is False
    assert body["current"][0]["memory_id"] == old_id
    assert body["tuned"][0]["memory_id"] == new_id
    assert body["changes"]["changed"] is True
    assert {m["memory_id"] for m in body["changes"]["moved"]} == {old_id, new_id}
    assert _event_count(client) == events_before  # preview writes nothing

    saved = client.post(
        "/memory/recall-tuning",
        json={
            "feedback_weight": 1.0,
            "recency_weight": 0.5,
            "expiry_penalty": 0.0,
            "semantic_weight": 0.4,
        },
        headers=OWNER,
    )
    assert saved.status_code == 200, saved.text
    data = saved.json()
    assert data["saved"] is True
    assert data["version"] == 2
    assert data["tuning"]["recency_weight"] == 0.5
    assert data["changed"] == [{"field": "recency_weight", "from": 0.0, "to": 0.5}]
    assert data["history"][0]["version"] == 2
    assert store.verify_chain()["verified"] is True
    events = store.recent_events(20)
    tuning_events = [e for e in events if e["type"] == "memory.recall_tuning.updated"]
    assert tuning_events and tuning_events[0]["payload"]["version"] == 2
    assert tuning_events[0]["payload"]["tuning"]["recency_weight"] == 0.5

    # Saved tuning applies to live recall and does not weaken approval rules.
    answer = client.post(
        "/agent/chat", json={"message": question}, headers=OWNER
    ).json()
    assert answer["memories"][0]["memory_id"] == new_id
    assert client.get("/memory/recall-tuning", headers=OWNER).json()["version"] == 2

    home = client.get("/", headers=OWNER).text
    assert 'id="recall-tuning"' in home
    assert "Shape what surfaces first" in home
    assert "ranking only" in home
    assert "not tunable" in home
    assert 'id="tuneFeedback"' in home and 'value="1.0"' in home
    assert 'id="tuneRecency"' in home and 'value="0.5"' in home
    assert "function runRecallTuningPreview" in home
    assert "function saveRecallTuning" in home
    assert "function resetRecallTuning" in home
    assert "memory.recall_tuning.updated" in home  # saved version is in the ledger


def test_status_rail_renders_and_updates(client):
    _seed_owner_memory(client, "Dana prefers concise Friday updates.")
    home = client.get("/", headers=OWNER).text
    assert 'id="statusRail"' in home
    assert "border status" in home
    assert 'id="railParcel"' in home
    assert 'id="railLast"' in home
    assert 'data-rail-count=' not in home
    assert "Review drafts</button>" not in home  # rail is status-only
    assert "function setRail" in home
    assert "function setRailCounts" in home
    assert "position:sticky" not in home  # quiet status line, not an overlay
    assert (
        "setRail(`“${text.slice(0, 42)}${text.length > 42 ? '…' : ''}” at the border`, "
        "'asked the agent');"
    ) in home
