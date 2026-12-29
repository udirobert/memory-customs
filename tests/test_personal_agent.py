"""Personal-agent strengthening:
agent-voice recall, 'what I know about you' profile, personal brief,
welcome-back persistence. Claims stay verbatim; provenance stays attached."""

from __future__ import annotations

import json

from conftest import OWNER
from memory_customs import automation, memory_query


def _seed_visitor_memory(client) -> str:
    client.get("/")  # issues mc_visitor cookie
    issued = client.cookies.get("mc_visitor", "")
    assert issued.startswith("visitor-"), issued
    client.cookies.set("mc_visitor", issued)  # ensure plain-http round-trip
    note = "Remember that I promised Mum I would call her on Christmas Day."
    client.post("/agent/chat", json={"message": note})
    pend = client.get("/memory/pending").json()["candidates"]
    cid = pend[0]["candidate_id"]
    assert client.post(f"/memory/candidates/{cid}/approve").status_code == 200
    return cid


def test_chat_answer_is_agent_voice_with_receipts(client):
    _seed_visitor_memory(client)
    r = client.post(
        "/agent/chat", json={"message": "what did I promise Mum?"}
    ).json()
    # First person, claim verbatim, provenance present but as receipts.
    assert "you approved" in r["reply"].lower()
    assert "Christmas Day" in r["reply"]
    assert "Receipts" in r["reply"]


def test_chat_empty_memory_invites_capture(client):
    r = client.post("/agent/chat", json={"message": "what is my wifi password?"}).json()
    assert "approved memory for that yet" in r["reply"]
    assert "Tell me once" in r["reply"]


def test_profile_groups_by_kind_with_provenance(client, store):
    _seed_visitor_memory(client)
    prof = client.get("/agent/profile").json()
    assert prof["total"] >= 1
    assert prof["namespace"].startswith("visitor-")
    items = [it for g in prof["groups"] for it in g["items"]]
    assert any("Christmas Day" in it["claim"] for it in items)
    assert all(it["evidence_span"] and it["approved_at"] for it in items)
    # Pure-function parity
    groups = memory_query.profile_groups(store, prof["namespace"])
    assert sum(len(g["items"]) for g in groups) == prof["total"]


def test_profile_is_namespace_isolated(client):
    _seed_visitor_memory(client)
    # Owner-token view must not leak the visitor's profile.
    prof = client.get("/agent/profile", headers=OWNER).json()
    claims = " ".join(
        it["claim"] for g in prof["groups"] for it in g["items"]
    )
    assert "Christmas Day" not in claims


def test_digest_is_a_personal_brief(client, store):
    _seed_visitor_memory(client)
    out = client.post("/automation/digest").json()["digest"]
    assert "Memory Customs digest" in out  # stable header (existing contract)
    assert "Good morning" in out
    assert "Christmas Day" in out or "promised" in out.lower()


def test_digest_empty_memory_is_an_invitation(store):
    text = automation.build_digest(store, namespace="visitor-empty")
    assert "don't know anything about you yet" in text


def test_forget_is_one_tap_and_auditable(client, store):
    _seed_visitor_memory(client)
    prof = client.get("/agent/profile").json()
    mid = prof["groups"][0]["items"][0]["memory_id"]
    r = client.post(f"/memory/{mid}/forget")
    assert r.status_code == 200 and r.json()["forgotten"] is True
    # Idempotent second tap: nothing left to forget, no error.
    assert client.post(f"/memory/{mid}/forget").json()["forgotten"] is False
    # Gone from profile and recall; the forgetting itself is a ledger event.
    assert client.get("/agent/profile").json()["total"] == 0
    q = client.post("/agent/chat", json={"message": "what did I promise Mum?"}).json()
    assert "approved memory for that yet" in q["reply"]
    types = [e["type"] for e in store.recent_events(50)]
    assert "memory.forgotten" in types


def test_forget_purges_content_and_keeps_verifiable_tombstone(client, store):
    cid = _seed_visitor_memory(client)
    item = client.get("/agent/profile").json()["groups"][0]["items"][0]
    mid = item["memory_id"]
    printed_hash = item["receipt_hash"]
    cand = store.get_candidate(cid)
    assert "Christmas Day" in cand["claim"]
    assert "Christmas Day" in store.get_input(cand["input_id"])["content"]
    committed = store.memory_committed_event(mid)
    assert "claim" not in committed["payload"]
    assert "evidence_span" not in committed["payload"]
    assert "claim_hash" in committed["payload"]
    # Ledger/API views redact committed content even for legacy-style payloads.
    assert "Christmas Day" not in client.get("/events", headers=OWNER).text
    assert store.verify_chain()["verified"] is True

    assert client.post(f"/memory/{mid}/forget").json()["forgotten"] is True
    memory = store.get_memory(mid)
    assert memory["claim"] == "" and memory["evidence_span"] == ""
    assert memory["subject_key"] == ""
    assert memory["archived_receipt_hash"] == printed_hash
    assert store.get_candidate(cid)["claim"] == ""
    assert store.get_input(cand["input_id"])["content"] == ""
    assert "Christmas Day" not in client.get("/events", headers=OWNER).text

    receipt = client.get(f"/receipt/{mid}", params={"hash": printed_hash}).json()
    assert receipt["verified"] is True
    assert receipt["status"] == "forgotten" and receipt["claim"] is None
    assert receipt["hash_matches"] is True
    assert receipt["receipt_hash"] == printed_hash
    assert store.verify_chain()["verified"] is True


def test_forget_respects_namespaces(client):
    _seed_visitor_memory(client)
    # The owner's profile view must not even expose the visitor's memory.
    other = client.get("/agent/profile", headers=OWNER).json()
    assert other["total"] == 0  # owner namespace is separate and empty here
    # Owner forgets an owner memory (seeded via owner intake + approve).
    client.post(
        "/intake/text",
        json={"content": "Dana prefers concise Friday updates."},
        headers=OWNER,
    )
    cand = client.get("/memory/pending", headers=OWNER).json()["candidates"][0]
    client.post(f"/memory/candidates/{cand['candidate_id']}/approve", headers=OWNER)
    owner_mid = client.get("/agent/profile", headers=OWNER).json()["groups"][0]["items"][0][
        "memory_id"
    ]
    # This visitor (no owner auth) cannot forget the owner's memory.
    assert client.post(f"/memory/{owner_mid}/forget").status_code == 403
    # Owner can.
    assert client.post(f"/memory/{owner_mid}/forget", headers=OWNER).json()["forgotten"]


def test_receipt_hash_and_public_verification(client):
    _seed_visitor_memory(client)
    item = client.get("/agent/profile").json()["groups"][0]["items"][0]
    mid, receipt_hash = item["memory_id"], item["receipt_hash"]
    assert receipt_hash.startswith("sha256:")
    assert item["verify_path"] == f"/receipt/{mid}"
    home = client.get("/").text
    assert f'data-receipt-hash="{receipt_hash}"' in home

    r = client.get(f"/receipt/{mid}")
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["verified"] is True and j["active"] is True
    assert j["status"] == "active"
    assert j["receipt_hash"] == receipt_hash
    assert "Christmas Day" in j["claim"]
    assert j["ledger_event"]["hash"] and len(j["ledger_event"]["hash"]) == 64
    assert j["chain"]["verified"] is True

    matched = client.get(f"/receipt/{mid}", params={"hash": receipt_hash}).json()
    assert matched["hash_matches"] is True
    tampered_hash = client.get(
        f"/receipt/{mid}", params={"hash": "sha256:" + "0" * 64}
    ).json()
    assert tampered_hash["hash_matches"] is False

    page = client.get(f"/receipt/{mid}", headers={"Accept": "text/html"}).text
    assert "Valid, active receipt" in page and "Christmas Day" in page


def test_forgotten_receipt_is_verified_but_withholds_claim(client):
    _seed_visitor_memory(client)
    mid = client.get("/agent/profile").json()["groups"][0]["items"][0]["memory_id"]
    assert client.post(f"/memory/{mid}/forget").status_code == 200
    j = client.get(f"/receipt/{mid}").json()
    assert j["verified"] is True
    assert j["active"] is False and j["status"] == "forgotten"
    assert j["claim"] is None and j["evidence_span"] is None
    page = client.get(f"/receipt/{mid}", headers={"Accept": "text/html"}).text
    assert "no longer active" in page
    assert "Christmas Day" not in page


def test_receipt_verification_detects_tampered_memory_row(client, store):
    _seed_visitor_memory(client)
    item = client.get("/agent/profile").json()["groups"][0]["items"][0]
    mid, printed_hash = item["memory_id"], item["receipt_hash"]
    store._conn.execute(
        "UPDATE memories SET claim=? WHERE memory_id=?",
        ("Dana now prefers weekly recaps.", mid),
    )
    store._conn.commit()
    j = client.get(f"/receipt/{mid}", params={"hash": printed_hash}).json()
    assert j["verified"] is False
    assert j["hash_matches"] is False
    assert j["claim"] is None and j["evidence_span"] is None
    assert "Christmas Day" not in json.dumps(j)
    page = client.get(f"/receipt/{mid}", headers={"Accept": "text/html"}).text
    assert "could not be verified" in page
    assert "claim is withheld" in page
    assert "Christmas Day" not in page


def test_receipt_verification_fails_closed_on_broken_ledger_chain(client, store):
    _seed_visitor_memory(client)
    item = client.get("/agent/profile").json()["groups"][0]["items"][0]
    mid = item["memory_id"]
    # Break the earliest chain entry: the receipt row is untouched, but the
    # public verification must not hand out its claim/evidence.
    store._conn.execute(
        "UPDATE events SET payload='{}' WHERE rowid=(SELECT MIN(rowid) FROM events)"
    )
    store._conn.commit()
    assert store.verify_chain()["verified"] is False
    j = client.get(f"/receipt/{mid}").json()
    assert j["verified"] is False
    assert j["claim"] is None and j["evidence_span"] is None and j["kind"] is None
    assert "Christmas Day" not in json.dumps(j)
    assert j["chain"]["verified"] is False
    page = client.get(f"/receipt/{mid}", headers={"Accept": "text/html"}).text
    assert "could not be verified" in page
    assert "claim is withheld" in page
    assert "Christmas Day" not in page


def test_receipt_verification_not_found(client):
    r = client.get("/receipt/mem_does_not_exist")
    assert r.status_code == 404
    j = r.json()
    assert j["verified"] is False and j["status"] == "not_found"
    page = client.get(
        "/receipt/mem_does_not_exist", headers={"Accept": "text/html"}
    )
    assert page.status_code == 404
    assert "Receipt not found" in page.text


def test_welcome_back_banner_after_return_visit(client):
    _seed_visitor_memory(client)
    home = client.get("/").text
    assert "Welcome back" in home
    assert "What I know about you" in home
    assert "sixty seconds with me" in home
    assert "Download receipt" in home
