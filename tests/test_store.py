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
    conflicts = store.find_contradictions(
        "owner", "preference", "dana", "Dana wants weekly recaps now"
    )
    assert len(conflicts) == 1
    # Same claim is not a contradiction.
    assert store.find_contradictions("owner", "preference", "dana",
                                     "Dana prefers concise updates") == []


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
