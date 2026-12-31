"""Opt-in visitor low-risk preference policy for unassisted demo judging."""

from __future__ import annotations

from conftest import OWNER
from memory_customs import review_assistant

VISITOR_ACTOR = review_assistant.VISITOR_POLICY_ACTOR


def _enable_visitor_policy(client) -> None:
    response = client.post(
        "/memory/controls",
        json={"auto_approve_visitor_low_risk": True},
        headers=OWNER,
    )
    assert response.status_code == 200, response.text
    assert response.json()["controls"]["auto_approve_visitor_low_risk"] is True


def _start_visitor(client) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert client.cookies.get("mc_visitor", "").startswith("visitor-")


def _chat(client, message: str) -> dict:
    response = client.post("/agent/chat", json={"message": message})
    assert response.status_code == 200, response.text
    return response.json()


def test_visitor_policy_supports_unassisted_remember_update_and_forget(client, store):
    _enable_visitor_policy(client)
    _start_visitor(client)

    remembered = _chat(client, "Remember that I prefer aisle seats on flights.")
    initial = remembered["intake"]["candidates"][0]
    assert initial["policy_state"] == "approved"
    assert initial["auto_approved"] is True
    assert initial["review"]["approved_by"] == VISITOR_ACTOR
    assert initial["review"]["policy"]["label"] == review_assistant.VISITOR_POLICY_LABEL
    assert initial["review"]["policy"]["actor"] == VISITOR_ACTOR
    assert initial["review"]["policy"]["blockers"] == []
    assert "waiting for your stamp" not in remembered["short_answer"]
    assert initial["memory_id"]
    assert initial["extraction"]["engine"]
    assert "under delegated policy" in remembered["short_answer"]

    home = client.get("/").text
    assert "memitem-policy" in home
    assert "policy save" in home
    assert "Undo policy save" in home
    assert "policy-stamped" in home
    assert "explicitly enabled narrow low-risk preference policy" in home
    assert "lane-evidence" in home

    memories = client.get("/memory").json()
    assert len(memories) == 1
    assert memories[0]["approved_by"] == VISITOR_ACTOR
    assert memories[0]["namespace"].startswith("visitor-")
    initial_id = memories[0]["memory_id"]

    updated = _chat(client, "Actually, I now prefer window seats on flights.")
    update = updated["intake"]["candidates"][0]
    assert update["policy_state"] == "approved"
    assert update["auto_approved"] is True
    assert update["review"]["approved_by"] == VISITOR_ACTOR
    assert update["review"]["policy"]["supersedes"] == initial_id

    memories = client.get("/memory").json()
    assert len(memories) == 1
    assert "window seats" in memories[0]["claim"]
    assert memories[0]["memory_id"] != initial_id
    assert store.get_memory(initial_id)["superseded_by"] == memories[0]["memory_id"]

    recall = _chat(client, "What seat do I prefer on flights?")
    assert "window seats" in recall["short_answer"]
    assert "aisle seats" not in recall["short_answer"]

    forgotten = _chat(client, "Please forget my seat preference.")
    assert forgotten["kind"] == "forget"
    assert forgotten["short_answer"] == "Forgot 1 approved memory."
    assert client.get("/memory").json() == []

    events = store.recent_events(200)
    approved = next(
        e
        for e in events
        if e["type"] == "candidate.approved"
        and e["entity_id"] == update["candidate_id"]
    )
    assert approved["payload"]["approved_by"] == VISITOR_ACTOR
    assert approved["payload"]["supersedes"] == initial_id
    assert approved["payload"]["policy"] == {
        "id": review_assistant.VISITOR_POLICY_ID,
        "version": review_assistant.VISITOR_POLICY_VERSION,
    }


def test_visitor_policy_is_off_by_default(client):
    _start_visitor(client)
    remembered = _chat(client, "Remember that I prefer aisle seats on flights.")
    candidate = remembered["intake"]["candidates"][0]
    assert candidate["policy_state"] == "pending"
    assert candidate["auto_approved"] is False
    assert candidate["review"]["provenance_risk"] == "medium"
    assert "isolated visitor namespace" in candidate["review"]["reason"]
    assert candidate["review"]["policy"]["id"] == review_assistant.VISITOR_POLICY_ID
    assert client.get("/memory").json() == []


def test_visitor_policy_never_applies_to_shared_demo_namespace(client):
    _enable_visitor_policy(client)
    client.cookies.clear()
    remembered = _chat(client, "Remember that I prefer aisle seats on flights.")
    candidate = remembered["intake"]["candidates"][0]
    assert candidate["namespace"] == "demo"
    assert candidate["policy_state"] == "pending"
    assert candidate["auto_approved"] is False


def test_visitor_policy_skips_sensitive_or_ambiguous_cases(client):
    _enable_visitor_policy(client)
    _start_visitor(client)

    sensitive = _chat(client, "Remember that I prefer aspirin for medication.")
    sensitive_cand = sensitive["intake"]["candidates"][0]
    assert sensitive_cand["policy_state"] == "pending"
    assert sensitive_cand["auto_approved"] is False

    first = _chat(client, "Remember that I prefer aisle seats on flights.")
    assert first["intake"]["candidates"][0]["auto_approved"] is True
    second = _chat(client, "Remember that I prefer window seats on trains.")
    second_cand = second["intake"]["candidates"][0]
    assert second_cand["policy_state"] == "contradiction_review"
    assert second_cand["auto_approved"] is False
    first_memory = client.get("/memory").json()[0]
    keep_both = client.post(
        f"/memory/candidates/{second_cand['candidate_id']}/approve",
        params={"supersede": "none"},
    )
    assert keep_both.status_code == 200, keep_both.text
    assert keep_both.json()["memory_id"] != first_memory["memory_id"]

    ambiguous = _chat(client, "Actually, I now prefer aisle seats for travel.")
    ambiguous_cand = ambiguous["intake"]["candidates"][0]
    assert ambiguous_cand["policy_state"] == "contradiction_review"
    assert ambiguous_cand["auto_approved"] is False
    assert len(client.get("/memory").json()) == 2
