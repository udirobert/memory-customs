"""Store/ledger tests: approval state machine, recall, contradiction."""

from memory_customs.store import Store


def _add_candidate(store: Store, claim="Dana prefers concise updates", **kw):
    return store.add_candidate(
        input_id=kw.pop("input_id", "inp_test"),
        namespace=kw.pop("namespace", "owner"),
        claim=claim,
        kind=kw.pop("kind", "preference"),
        evidence_span=kw.pop("evidence_span", claim + "."),
        confidence=0.7,
        sensitivity="low",
        policy_state=kw.pop("policy_state", "pending"),
        **kw,
    )


def test_commit_and_recall(store):
    cid = _add_candidate(store)
    mid = store.commit_memory(
        candidate_id=cid,
        namespace="owner",
        claim="Dana prefers concise updates",
        kind="preference",
        subject_key="dana",
        evidence_span="Dana prefers concise updates.",
        source_hash="sha256:abc",
        scan_id=None,
        approved_by="owner",
    )
    store.set_candidate_state(cid, "approved")
    memories = store.active_memories("owner")
    assert len(memories) == 1
    assert memories[0]["memory_id"] == mid
    assert memories[0]["source_hash"] == "sha256:abc"


def test_events_are_immutable_and_ordered(store):
    store.event("a.one", "e1")
    store.event("b.two", "e2")
    events = store.recent_events()
    assert [e["type"] for e in events] == ["b.two", "a.one"]


def test_contradiction_detection(store):
    cid = _add_candidate(store, claim="Dana prefers concise updates")
    store.commit_memory(
        candidate_id=cid, namespace="owner", claim="Dana prefers concise updates",
        kind="preference", subject_key="dana",
        evidence_span="Dana prefers concise updates.",
        source_hash="sha256:x", scan_id=None, approved_by="owner",
    )
    conflicts = store.find_contradictions("owner", "dana", "Dana now wants weekly recaps instead")
    assert len(conflicts) == 1
    # Same claim is not a contradiction.
    assert store.find_contradictions("owner", "dana",
                                     "Dana prefers concise updates") == []


def test_expired_sessions_are_pruned(store):
    store.create_session("expired-token", "owner@example.com", "user_1", ttl_s=-10)
    assert store.purge_expired_sessions() == 1
    assert store.get_session("expired-token") is None
    store.create_session("lazy-token", "owner@example.com", "user_1", ttl_s=-10)
    assert store.get_session("lazy-token") is None
    assert store._conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0


def test_supersede_marks_old_memory(store):
    cid1 = _add_candidate(store, claim="old fact")
    old = store.commit_memory(
        candidate_id=cid1, namespace="owner", claim="old fact", kind="fact",
        subject_key="old", evidence_span="old fact.", source_hash="sha256:1",
        scan_id=None, approved_by="owner",
    )
    cid2 = _add_candidate(store, claim="new fact")
    new = store.commit_memory(
        candidate_id=cid2, namespace="owner", claim="new fact", kind="fact",
        subject_key="new", evidence_span="new fact.", source_hash="sha256:2",
        scan_id=None, approved_by="owner", supersedes=old,
    )
    assert store.get_memory(old)["superseded_by"] == new
    assert all(m["memory_id"] != old for m in store.active_memories("owner"))


def _commit_dana_pref(store: Store, namespace="demo"):
    cid = _add_candidate(store, claim="Dana prefers concise Friday updates", namespace=namespace)
    store.commit_memory(
        candidate_id=cid, namespace=namespace,
        claim="Dana prefers concise Friday updates",
        kind="preference", subject_key="dana",
        evidence_span="Dana prefers concise Friday updates.",
        source_hash="sha256:x", scan_id=None, approved_by="owner",
    )


def test_unrelated_same_subject_facts_do_not_contradict(store):
    """The false-positive regression: 'Dana's manager is Priya' must not
    contradict 'Dana prefers concise Friday updates' — shared subject alone
    is not a conflict."""
    _commit_dana_pref(store)
    assert store.find_contradictions("demo", "dana", "Dana's manager is Priya") == []
    # and a same-subject deadline about budget numbers is not either
    assert store.find_contradictions(
        "demo", "dana", "Dana wants budget numbers before Thursday"
    ) == []


def test_aspect_overlap_does_contradict(store):
    _commit_dana_pref(store)
    conflicts = store.find_contradictions(
        "demo", "dana",
        "Dana wants a short weekly recap instead of the concise Friday updates",
    )
    assert len(conflicts) == 1


def test_supersession_cue_alone_contradicts(store):
    _commit_dana_pref(store)
    conflicts = store.find_contradictions(
        "demo", "dana", "Dana now wants a short weekly recap every Monday instead.",
    )
    assert len(conflicts) == 1


def test_candidate_extraction_provenance_roundtrip(store):
    cid = _add_candidate(
        store,
        extraction={
            "engine": "minico",
            "model": "Mincofficial/Minico-M2.1-1.7B-GGUF:Q4_K_M",
            "fallback": False,
        },
    )
    candidate = store.get_candidate(cid)
    assert candidate["extraction"]["engine"] == "minico"
    assert candidate["extraction"]["fallback"] is False


def test_legacy_candidate_rows_gain_empty_extraction_metadata(tmp_path):
    import sqlite3

    db = tmp_path / "legacy.db"
    conn = sqlite3.connect(db)
    conn.execute(
        """CREATE TABLE candidates (
            candidate_id TEXT PRIMARY KEY,
            input_id TEXT NOT NULL,
            namespace TEXT NOT NULL,
            claim TEXT NOT NULL,
            kind TEXT NOT NULL,
            evidence_span TEXT NOT NULL,
            confidence REAL NOT NULL,
            sensitivity TEXT NOT NULL,
            expires_at TEXT,
            contradicts TEXT NOT NULL DEFAULT '[]',
            policy_state TEXT NOT NULL,
            reject_reasons TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL
        )"""
    )
    conn.execute(
        "INSERT INTO candidates VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            "cand_legacy",
            "inp_legacy",
            "owner",
            "Dana prefers concise updates",
            "preference",
            "Dana prefers concise updates.",
            0.7,
            "low",
            None,
            "[]",
            "pending",
            "[]",
            "2026-01-01T00:00:00+00:00",
        ),
    )
    conn.commit()
    conn.close()

    legacy_store = Store(db)
    try:
        candidate = legacy_store.get_candidate("cand_legacy")
        assert candidate is not None
        assert candidate["extraction"] == {}
    finally:
        legacy_store.close()
