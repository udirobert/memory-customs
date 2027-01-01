"""Opt-in visitor low-risk memory policy for unassisted demo judging."""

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
    assert "What the visitor policy allows" in home
    assert "the only way anything saves without your personal stamp" in home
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


def test_visitor_policy_v2_supports_low_risk_fact_update_and_forget(client, store):
    _enable_visitor_policy(client)
    _start_visitor(client)

    remembered = _chat(client, "Remember that my dog is named Rex.")
    initial = remembered["intake"]["candidates"][0]
    assert initial["kind"] == "fact"
    assert initial["policy_state"] == "approved"
    assert initial["auto_approved"] is True
    assert initial["review"]["policy"]["label"] == review_assistant.VISITOR_POLICY_LABEL
    assert initial["review"]["policy"]["version"] == 2
    initial_id = initial["memory_id"]

    updated = _chat(client, "Actually, my dog is named Milo.")
    update = updated["intake"]["candidates"][0]
    assert update["kind"] == "fact"
    assert update["policy_state"] == "approved"
    assert update["auto_approved"] is True
    assert update["review"]["policy"]["supersedes"] == initial_id
    assert store.get_memory(initial_id)["superseded_by"] == update["memory_id"]

    recall = _chat(client, "What is my dog's name?")
    assert "Milo" in recall["short_answer"]
    assert "Rex" not in recall["short_answer"]

    forgotten = _chat(client, "Please forget my dog's name.")
    assert forgotten["kind"] == "forget"
    assert forgotten["short_answer"] == "Forgot 1 approved memory."
    assert client.get("/memory").json() == []


def test_visitor_policy_v2_blocks_third_person_sensitive_and_additive_cases(client, store):
    _enable_visitor_policy(client)
    _start_visitor(client)

    third_person = _chat(client, "Remember that Dana lives in Cairo.")
    third_cand = third_person["intake"]["candidates"][0]
    assert third_cand["policy_state"] == "pending"
    assert third_cand["auto_approved"] is False
    assert "claim is not first-person" in third_cand["review"]["policy"]["blockers"]

    sensitive = _chat(client, "Remember that I am allergic to peanuts.")
    sensitive_cand = sensitive["intake"]["candidates"][0]
    assert sensitive_cand["policy_state"] == "pending"
    assert sensitive_cand["auto_approved"] is False
    assert "sensitivity is high, not low" in sensitive_cand["review"]["policy"]["blockers"]
    blockers = sensitive_cand["review"]["policy"]["blockers"]
    assert "contains sensitive or irreversible terms" in blockers

    first = _chat(client, "Remember that my dog is named Rex.")
    assert first["intake"]["candidates"][0]["auto_approved"] is True
    first_id = first["intake"]["candidates"][0]["memory_id"]

    additive = _chat(client, "Remember that my dog is very energetic.")
    additive_cand = additive["intake"]["candidates"][0]
    assert additive_cand["policy_state"] == "approved"
    assert additive_cand["auto_approved"] is True
    assert additive_cand["review"]["policy"].get("supersedes") is None

    claims = [m["claim"] for m in client.get("/memory").json()]
    assert len(claims) == 2
    assert store.get_memory(first_id)["superseded_by"] is None


def test_visitor_policy_update_survives_paraphrased_frames(client, store):
    """Hidden-judge robustness: the correction need not reuse the original
    phrasing — any unambiguous frame for the same slot must supersede."""
    _enable_visitor_policy(client)
    _start_visitor(client)

    remembered = _chat(client, "Remember that my dog is named Rex.")
    initial = remembered["intake"]["candidates"][0]
    assert initial["auto_approved"] is True
    initial_id = initial["memory_id"]

    # different frame for the same slot: "i have a dog called X"
    updated = _chat(client, "Actually, I have a dog called Milo.")
    update = updated["intake"]["candidates"][0]
    assert update["auto_approved"] is True, update["review"]["policy"]["blockers"]
    assert update["review"]["policy"]["supersedes"] == initial_id
    assert store.get_memory(initial_id)["superseded_by"] == update["memory_id"]

    recall = _chat(client, "What is my dog's name?")
    assert "Milo" in recall["short_answer"]
    assert "Rex" not in recall["short_answer"]


def test_visitor_policy_update_survives_residence_paraphrase(client, store):
    _enable_visitor_policy(client)
    _start_visitor(client)

    remembered = _chat(client, "Remember that I live in Lisbon.")
    initial = remembered["intake"]["candidates"][0]
    assert initial["auto_approved"] is True
    initial_id = initial["memory_id"]

    updated = _chat(client, "Actually, I moved to Cairo.")
    update = updated["intake"]["candidates"][0]
    assert update["auto_approved"] is True, update["review"]["policy"]["blockers"]
    assert update["review"]["policy"]["supersedes"] == initial_id
    assert store.get_memory(initial_id)["superseded_by"] == update["memory_id"]

    recall = _chat(client, "Where do I live?")
    assert "Cairo" in recall["short_answer"]
    assert "Lisbon" not in recall["short_answer"]
