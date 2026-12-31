"""Conversational update and forget operations for visitor memory."""

from __future__ import annotations


def _start_visitor(client) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert client.cookies.get("mc_visitor", "").startswith("visitor-")


def _remember(client, message: str, needle: str) -> str:
    response = client.post("/agent/chat", json={"message": message})
    assert response.status_code == 200, response.text
    candidates = (response.json().get("intake") or {}).get("candidates") or []
    cand = next(
        c
        for c in candidates
        if needle in c["claim"].lower()
        and c["policy_state"] in {"pending", "contradiction_review"}
    )
    approved = client.post(f"/memory/candidates/{cand['candidate_id']}/approve")
    assert approved.status_code == 200, approved.text
    return approved.json()["memory_id"]


def _seed_flight_memory(client) -> str:
    _start_visitor(client)
    return _remember(
        client,
        "Remember that I prefer aisle seats on flights.",
        "aisle seats",
    )


def test_natural_update_language_creates_contradiction_for_existing_memory(client):
    old_id = _seed_flight_memory(client)

    response = client.post(
        "/agent/chat",
        json={"message": "Actually, I now prefer window seats on flights."},
    )
    assert response.status_code == 200, response.text
    candidates = (response.json().get("intake") or {}).get("candidates") or []
    update = next(c for c in candidates if "window seats" in c["claim"].lower())
    assert update["policy_state"] == "contradiction_review"

    pending = client.get("/memory/pending").json()["candidates"]
    detail = next(c for c in pending if c["candidate_id"] == update["candidate_id"])
    assert old_id in detail["conflict_ids"]

    refused = client.post(f"/memory/candidates/{update['candidate_id']}/approve")
    assert refused.status_code == 409
    approved = client.post(
        f"/memory/candidates/{update['candidate_id']}/approve",
        params={"supersede": old_id},
    )
    assert approved.status_code == 200, approved.text

    recall = client.post(
        "/agent/chat", json={"message": "What seat do I prefer on flights?"}
    ).json()
    claims = [m["claim"] for m in recall["memories"]]
    assert any("window seats" in claim.lower() for claim in claims)
    assert not any("aisle seats" in claim.lower() for claim in claims)


def test_targeted_forget_request_forgets_exactly_one_memory(client):
    memory_id = _seed_flight_memory(client)

    response = client.post(
        "/agent/chat", json={"message": "Please forget my seat preference."}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["kind"] == "forget"
    assert body["short_answer"] == "Forgot 1 approved memory."
    assert memory_id not in {m["memory_id"] for m in client.get("/memory").json()}

    recall = client.post(
        "/agent/chat", json={"message": "What seat do I prefer on flights?"}
    ).json()
    assert recall["memories"] == []
    assert "don't have an approved memory" in recall["reply"]


def test_generic_forget_with_multiple_memories_changes_nothing(client):
    first = _seed_flight_memory(client)
    second = _remember(
        client,
        "Remember that I prefer jasmine tea.",
        "jasmine tea",
    )

    response = client.post("/agent/chat", json={"message": "Please forget that."})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["kind"] == "forget"
    assert "Nothing was forgotten" in body["short_answer"]
    active_ids = {m["memory_id"] for m in client.get("/memory").json()}
    assert {first, second} <= active_ids


def test_slot_forget_distinguishes_name_from_additive_dog_fact(client):
    _start_visitor(client)
    name_id = _remember(client, "Remember that my dog is named Rex.", "rex")
    additive_id = _remember(client, "Remember that my dog is very energetic.", "energetic")

    response = client.post("/agent/chat", json={"message": "Please forget my dog’s name."})
    assert response.status_code == 200, response.text
    assert response.json()["short_answer"] == "Forgot 1 approved memory."
    active = client.get("/memory").json()
    active_ids = {m["memory_id"] for m in active}
    assert name_id not in active_ids
    assert additive_id in active_ids
    assert any("energetic" in m["claim"].lower() for m in active)


def test_ask_only_forget_request_never_deletes(client):
    memory_id = _seed_flight_memory(client)

    response = client.post(
        "/agent/chat",
        json={"message": "Please forget my seat preference.", "no_save": True},
    )
    assert response.status_code == 200, response.text
    assert "ask-only" in response.json()["short_answer"].lower()
    assert memory_id in {m["memory_id"] for m in client.get("/memory").json()}

def test_control_room_has_dedicated_forget_trace(client):
    home = client.get("/").text
    assert "j.kind === 'forget'" in home
    assert "Resolved the forget target" in home
    assert "conservative targeted forgetting" in home
