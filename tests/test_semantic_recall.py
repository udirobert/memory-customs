"""Semantic recall blending: Pinecone hits join back to active ledger
memories only; stale/superseded/foreign-namespace index entries never
surface."""

from conftest import OWNER
from memory_customs import memory_query, pinecone_index

BENIGN = "Dana prefers concise Friday updates."


def _approve_first(client):
    out = client.post("/intake/text", json={"content": BENIGN}, headers=OWNER).json()
    cand = next(c for c in out["candidates"] if "Dana" in c["claim"])
    r = client.post(f"/memory/candidates/{cand['candidate_id']}/approve", headers=OWNER)
    return r.json()["memory_id"]


def test_semantic_only_hit_surfaces_with_marker(client, monkeypatch):
    mem_id = _approve_first(client)
    # Question shares no content words with the claim — lexical finds nothing.
    monkeypatch.setattr(
        pinecone_index,
        "query",
        lambda *a, **k: [
            {
                "id": "x",
                "score": 0.8,
                "metadata": {"memory_id": mem_id, "claim": "", "kind": "", "namespace": "owner"},
            }
        ],
    )
    q = client.post(
        "/memory/query",
        json={"question": "zebra quantum"},
        headers=OWNER,
    ).json()
    assert any(m["memory_id"] == mem_id for m in q["memories"])
    assert "semantic match" in q["answer"]


def test_stale_index_entry_never_surfaces(client, monkeypatch):
    _approve_first(client)
    monkeypatch.setattr(
        pinecone_index,
        "query",
        lambda *a, **k: [
            {
                "id": "ghost",
                "score": 0.99,
                "metadata": {
                    "memory_id": "mem_ghost", "claim": "", "kind": "", "namespace": "owner"
                },
            }
        ],
    )
    q = client.post("/memory/query", json={"question": "anything"}, headers=OWNER).json()
    assert q["memories"] == []


def test_semantic_boost_merges_with_lexical(client, monkeypatch, store):
    mem_id = _approve_first(client)
    monkeypatch.setattr(
        pinecone_index,
        "query",
        lambda *a, **k: [
            {
                "id": "x",
                "score": 0.9,
                "metadata": {"memory_id": mem_id, "claim": "", "kind": "", "namespace": "owner"},
            }
        ],
    )
    hits = memory_query.recall(store, "What does Dana prefer?", namespace="owner")
    hit = next(h for h in hits if h.memory["memory_id"] == mem_id)
    assert hit.semantic is True
    assert hit.semantic_score == 0.9
    assert "semantic match" not in memory_query.format_answer(hits)


def test_generic_question_never_semantic_matches(client, monkeypatch, store):
    mem_id = _approve_first(client)
    monkeypatch.setattr(
        pinecone_index,
        "query",
        lambda *a, **k: [
            {
                "id": "x",
                "score": 0.99,
                "metadata": {"memory_id": mem_id, "claim": "", "kind": "", "namespace": "owner"},
            }
        ],
    )
    assert memory_query.recall(store, "what is this?", namespace="owner") == []
    q = client.post(
        "/memory/query",
        json={"question": "what is this?"},
        headers=OWNER,
    ).json()
    assert q["memories"] == []


def test_pinecone_down_degrades_to_lexical(client, monkeypatch):
    mem_id = _approve_first(client)
    monkeypatch.setattr(pinecone_index, "query", lambda *a, **k: [])
    q = client.post(
        "/memory/query", json={"question": "What does Dana prefer?"}, headers=OWNER
    ).json()
    assert any(m["memory_id"] == mem_id for m in q["memories"])
