"""Personal-agent strengthening:
agent-voice recall, 'what I know about you' profile, personal brief,
welcome-back persistence. Claims stay verbatim; provenance stays attached."""

from __future__ import annotations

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


def test_welcome_back_banner_after_return_visit(client):
    _seed_visitor_memory(client)
    home = client.get("/").text
    assert "Welcome back" in home
    assert "What I know about you" in home
    assert "sixty seconds with me" in home
    assert "Download receipt" in home
