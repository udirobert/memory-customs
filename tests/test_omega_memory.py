"""Optional Omega Memory sidecar integration tests."""

from __future__ import annotations

import shutil
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from memory_customs.app import create_app
from memory_customs.config import Settings
from memory_customs.omega import OMEGA_PACKAGE_VERSION, OmegaMemoryMirror, project_bridge_path
from memory_customs.scanner import StaticScanner
from memory_customs.store import Store

BRIDGE = project_bridge_path()
NODE_MODULES = BRIDGE.parent / "node_modules" / "@future-agi" / "omega-memory"
pytestmark = pytest.mark.skipif(
    not (shutil.which("node") and BRIDGE.exists() and NODE_MODULES.exists()),
    reason="Omega bridge dependencies are not installed",
)


def wait_for(predicate, timeout: float = 5.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return False


def make_client(tmp_path: Path):
    settings = Settings(
        db_path=tmp_path / "memory.db",
        elcaro_base_url="http://unused.local",
        elcaro_timeout_s=1.0,
        owner_token="owner-token",
        omega_memory_enabled=True,
        omega_memory_file=tmp_path / "omega-memory.json",
        rate_limit_per_minute=10_000,
        attack_rate_limit_per_minute=10_000,
        ai_rate_limit_per_minute=10_000,
        audio_rate_limit_per_minute=10_000,
    )
    store = Store(settings.db_path)
    app = create_app(settings=settings, scanner=StaticScanner(), store=store)
    client = TestClient(app)
    response = client.post(
        "/memory/controls",
        json={"auto_approve_visitor_low_risk": True},
        headers={"X-Owner-Token": "owner-token"},
    )
    assert response.status_code == 200
    client.get("/")
    return client, settings, store


def test_omega_mirrors_only_approved_memory_and_erases_superseded_chain(tmp_path):
    client, settings, _store = make_client(tmp_path)
    mirror = OmegaMemoryMirror(
        enabled=True,
        file_path=settings.omega_memory_file,
        bridge_path=BRIDGE,
    )

    first = client.post("/agent/chat", json={"message": "Remember that my dog is named Rex."})
    assert first.status_code == 200
    first_cand = first.json()["intake"]["candidates"][0]
    assert first_cand["auto_approved"] is True
    assert wait_for(
        lambda: mirror.status(namespace=client.cookies["mc_visitor"])["activeCount"] == 1
    )

    second = client.post("/agent/chat", json={"message": "Actually, my dog is named Milo."})
    assert second.status_code == 200
    second_cand = second.json()["intake"]["candidates"][0]
    assert second_cand["auto_approved"] is True
    visitor = client.cookies["mc_visitor"]
    assert wait_for(
        lambda: mirror.status(namespace=visitor)["activeCount"] == 1
        and mirror.status(namespace=visitor)["inactiveCount"] == 1
    )
    recalled = mirror.search(namespace=visitor, text="What is my dog's name?", limit=3)
    assert recalled["packageVersion"] == OMEGA_PACKAGE_VERSION
    assert [row["content"] for row in recalled["results"]] == [second_cand["claim"]]
    endpoint = client.get(
        "/memory/omega/search",
        params={"namespace": visitor, "text": "What is my dog's name?"},
        headers={"X-Owner-Token": "owner-token"},
    )
    assert endpoint.status_code == 200
    assert [row["content"] for row in endpoint.json()["results"]] == [second_cand["claim"]]
    denied = client.get(
        "/memory/omega/status",
        params={"namespace": visitor},
    )
    assert denied.status_code == 403

    forgotten = client.post("/agent/chat", json={"message": "Please forget my dog's name."})
    assert forgotten.status_code == 200
    assert forgotten.json()["kind"] == "forget"
    assert wait_for(
        lambda: mirror.status(namespace=visitor)["activeCount"] == 0
        and mirror.status(namespace=visitor)["inactiveCount"] == 0
    )
    post = mirror.search(namespace=visitor, text="What is my dog's name?", limit=3)
    assert post["results"] == []

    events = _store.recent_events(200)
    export_events = [event for event in events if event["type"] == "memory.omega_exported"]
    forget_events = [event for event in events if event["type"] == "memory.omega_forgotten"]
    assert len(export_events) == 2
    assert forget_events
    assert forget_events[-1]["payload"]["all_verified"] is True
    assert forget_events[-1]["payload"]["verified_count"] == 2
    assert "Rex" not in str(forget_events[-1]["payload"])
    assert "Milo" not in str(forget_events[-1]["payload"])


def test_omega_disabled_by_default_leaves_no_mirror_file(tmp_path):
    settings = Settings(
        db_path=tmp_path / "memory.db",
        elcaro_base_url="http://unused.local",
        elcaro_timeout_s=1.0,
        owner_token="owner-token",
        rate_limit_per_minute=10_000,
        attack_rate_limit_per_minute=10_000,
        ai_rate_limit_per_minute=10_000,
        audio_rate_limit_per_minute=10_000,
    )
    store = Store(settings.db_path)
    app = create_app(settings=settings, scanner=StaticScanner(), store=store)
    client = TestClient(app)
    response = client.post(
        "/memory/controls",
        json={"auto_approve_visitor_low_risk": True},
        headers={"X-Owner-Token": "owner-token"},
    )
    assert response.status_code == 200
    client.get("/")
    chat = client.post("/agent/chat", json={"message": "Remember that my dog is named Rex."})
    assert chat.status_code == 200
    assert chat.json()["intake"]["candidates"][0]["auto_approved"] is True
    assert not (tmp_path / "omega-memory.json").exists()


def test_omega_corroborates_recall_end_to_end(tmp_path):
    """The load-bearing property, end to end through the real bridge: a
    paraphrase question with zero lexical overlap surfaces the memory only
    because Omega's semantic retrieval finds it, and the response carries
    the corroboration provenance."""
    client, settings, _store = make_client(tmp_path)
    mirror = OmegaMemoryMirror(
        enabled=True,
        file_path=settings.omega_memory_file,
        bridge_path=BRIDGE,
    )
    teach = client.post(
        "/agent/chat",
        json={"message": "Remember that I prefer aisle seats on flights."},
    )
    assert teach.status_code == 200
    assert teach.json()["intake"]["candidates"][0]["auto_approved"] is True
    visitor = client.cookies["mc_visitor"]
    assert wait_for(lambda: mirror.status(namespace=visitor)["activeCount"] == 1)

    # "like"/"airplanes" share no content words with the claim, so lexical
    # recall alone cannot surface it; only Omega can.
    q = client.post("/agent/chat", json={"message": "what do I like on airplanes"})
    assert q.status_code == 200
    mems = q.json()["memories"]
    assert mems, "omega-only recall surfaced nothing"
    assert any(m["omega_corroborated"] for m in mems)
    corroborated = next(m for m in mems if m["omega_corroborated"])
    assert "aisle seats" in corroborated["claim"]
    assert corroborated["omega_score"]
