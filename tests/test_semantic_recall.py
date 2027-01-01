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


class FakeOmega:
    """Stand-in for the OmegaMemoryMirror subprocess bridge."""

    def __init__(self, results=None, error=None):
        self.enabled = True
        self._results = results or []
        self._error = error

    def search(self, *, namespace, text, limit=5):
        if self._error:
            raise RuntimeError(self._error)
        return {"ok": True, "results": self._results}


def test_omega_recall_unit(client, store):
    """Direct coverage of the omega pass: corroboration, omega-only
    surfacing, divergence dropping, and error resilience. Memories are
    seeded through the real governed pipeline into the shared test db."""
    from memory_customs import memory_query

    m1 = _approve_first(client)  # seeds: Dana prefers concise Friday updates
    out = client.post(
        "/intake/text", json={"content": "I have a dog named Milo."}, headers=OWNER
    ).json()
    cand = next(c for c in out["candidates"] if "Milo" in c["claim"])
    r = client.post(f"/memory/candidates/{cand['candidate_id']}/approve", headers=OWNER)
    m2 = r.json()["memory_id"]

    # 1. omega-only hit surfaces for a zero-lexical-overlap question —
    # the load-bearing property: recall materially depends on Omega here
    omega = FakeOmega(results=[{"canonicalMemoryId": m1, "score": 5.2}])
    hits = memory_query.recall(store, "zebra quantum airplanes", namespace="owner", omega=omega)
    assert any(h.memory["memory_id"] == m1 and h.omega for h in hits)

    # 2. corroboration on a lexically matched hit
    omega = FakeOmega(results=[{"canonicalMemoryId": m1, "score": 5.2}])
    meta = {}
    hits = memory_query.recall(
        store, "what does Dana prefer", namespace="owner", omega=omega, meta=meta
    )
    hit = next((h for h in hits if h.memory["memory_id"] == m1), None)
    assert hit is not None and hit.omega is True
    assert meta["omega"]["participated"] is True

    # 3. divergent omega hit (not active in canonical) is dropped and counted
    omega = FakeOmega(results=[
        {"canonicalMemoryId": "mem_ghost", "score": 5.2},
        {"canonicalMemoryId": m2, "score": 2.6},
    ])
    meta = {}
    hits = memory_query.recall(store, "zebra quantum", namespace="owner", omega=omega, meta=meta)
    assert all(h.memory["memory_id"] != "mem_ghost" for h in hits)
    assert meta["omega"]["divergent_dropped"] == 1

    # 4. omega failure never breaks recall
    omega = FakeOmega(error="bridge exploded")
    meta = {}
    hits = memory_query.recall(
        store, "what does Dana prefer", namespace="owner", omega=omega, meta=meta
    )
    assert any(h.memory["memory_id"] == m1 for h in hits)
    assert meta["omega"]["error"] == "RuntimeError"

    # 5. disabled mirror is not consulted
    omega = FakeOmega(results=[{"canonicalMemoryId": m1, "score": 5.2}])
    omega.enabled = False
    hits = memory_query.recall(store, "zebra quantum airplanes", namespace="owner", omega=omega)
    assert all(not h.omega for h in hits)
