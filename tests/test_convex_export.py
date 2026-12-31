"""Privacy boundary tests for the derived Convex audit projection."""

from __future__ import annotations

import json

from memory_customs.convex_projection import (
    CURSOR_KEY,
    ConvexProjectionExporter,
    projection_for_event,
)


def _quarantined_input(store, *, namespace="lab", content="raw hostile fixture text"):
    input_id = store.add_input(
        kind="text",
        content_hash="sha256:test",
        content=content,
        source_label="canned-attack-fixture",
        author_type="third_party",
        namespace=namespace,
        status="quarantined",
    )
    scan_id = store.add_scan(
        input_id=input_id,
        risk_score=1.0,
        risk_level="dangerous",
        quarantined=True,
        techniques=["authority_override"],
        signature=None,
        key_id=None,
        scanner_version="test",
        scanned_at=1,
        signature_valid=False,
        indicators=[],
    )
    store.event(
        "input.quarantined",
        input_id,
        {"scan_id": scan_id, "risk_score": 1.0},
    )
    return input_id


def test_projection_redacts_quarantined_input(store):
    raw = "raw hostile fixture text with a sensitive payload"
    input_id = _quarantined_input(store, content=raw)
    row = next(
        r for r in store.events_after_rowid(0)
        if r["type"] == "input.quarantined" and r["entity_id"] == input_id
    )

    projected = projection_for_event(row, store)

    assert projected is not None
    assert projected["namespaceClass"] == "lab"
    assert projected["summary"] == "input quarantined before model exposure"
    assert projected["safePayload"]["sourceClass"] == "attack-fixture"
    assert raw not in json.dumps(projected)
    assert "content" not in projected["safePayload"]
    assert projected["canonicalEventHash"] == row["hash"]


def test_projection_skips_owner_and_visitor_scopes(store):
    owner_input = _quarantined_input(store, namespace="owner", content="owner raw")
    rows = [
        r for r in store.events_after_rowid(0)
        if r["type"] == "input.quarantined" and r["entity_id"] == owner_input
    ]
    assert projection_for_event(rows[-1], store) is None

    visitor_input = _quarantined_input(store, namespace="visitor-test", content="visitor raw")
    rows = [
        r for r in store.events_after_rowid(0)
        if r["type"] == "input.quarantined" and r["entity_id"] == visitor_input
    ]
    assert projection_for_event(rows[-1], store) is None


def test_candidate_projection_drops_claim_and_evidence(store):
    input_id = store.add_input(
        kind="text",
        content_hash="sha256:test2",
        content="Dana prefers concise Friday updates.",
        source_label="synthetic-demo",
        author_type="owner",
        namespace="demo",
        status="scanned",
    )
    candidate_id = store.add_candidate(
        input_id=input_id,
        namespace="demo",
        claim="Dana prefers concise Friday updates.",
        kind="preference",
        evidence_span="Dana prefers concise Friday updates.",
        confidence=0.9,
        sensitivity="low",
        policy_state="auto_rejected",
        reject_reasons=["standing behavioral command, not a declarative fact"],
    )
    store.event(
        "candidate.auto_rejected",
        candidate_id,
        {"reasons": ["standing behavioral command, not a declarative fact"]},
    )
    row = next(
        r for r in store.events_after_rowid(0)
        if r["type"] == "candidate.auto_rejected" and r["entity_id"] == candidate_id
    )

    projected = projection_for_event(row, store)
    encoded = json.dumps(projected)

    assert projected is not None
    assert projected["namespaceClass"] == "demo"
    assert "Dana prefers" not in encoded
    assert "claim" not in projected["safePayload"]
    assert "evidence" not in projected["safePayload"]


def test_exporter_posts_bounded_batch_and_advances_cursor(store, monkeypatch):
    _quarantined_input(store)
    calls = []

    class Response:
        status_code = 200
        content = b'{"inserted":1,"duplicates":0}'

        def json(self):
            return {"inserted": 1, "duplicates": 0}

    def fake_post(url, *, json, headers, timeout):  # noqa: A002 - httpx uses json
        calls.append({"url": url, "json": json, "headers": headers, "timeout": timeout})
        return Response()

    monkeypatch.setattr("memory_customs.convex_projection.httpx.post", fake_post)
    exporter = ConvexProjectionExporter(
        store,
        ingest_url="https://convex.example/projection",
        export_secret="secret",
    )

    result = exporter.export_once()

    assert result["status"] == "exported"
    assert len(calls) == 1
    call = calls[0]
    assert call["headers"]["Authorization"] == "Bearer secret"
    assert call["json"]["projectionVersion"] == 1
    assert call["json"]["events"]
    assert call["json"]["scoreboard"] is not None
    assert store.get_setting(CURSOR_KEY) == str(result["cursor"])
    assert "raw hostile fixture text" not in json.dumps(call["json"])


def test_exporter_failure_does_not_advance_cursor(store, monkeypatch):
    _quarantined_input(store)

    class Response:
        status_code = 503
        content = b""

        def json(self):
            return {}

    monkeypatch.setattr(
        "memory_customs.convex_projection.httpx.post",
        lambda *args, **kwargs: Response(),
    )
    exporter = ConvexProjectionExporter(
        store,
        ingest_url="https://convex.example/projection",
        export_secret="secret",
    )

    result = exporter.export_once()

    assert result["status"] == "error"
    assert store.get_setting(CURSOR_KEY, "0") in {None, "0"}
    assert exporter.status()["last_error"] == "http:503"


def test_control_room_convex_panel_is_progressive_enhancement(settings, store):
    from dataclasses import replace

    from fastapi.testclient import TestClient

    from memory_customs.app import create_app
    from memory_customs.scanner import StaticScanner

    configured = replace(
        settings,
        convex_public_url="https://example.convex.cloud",
    )
    app = create_app(settings=configured, scanner=StaticScanner(), store=store)
    with TestClient(app) as client:
        home = client.get("/").text

    assert 'id="liveAudit"' in home
    assert 'data-convex-url="https://example.convex.cloud"' in home
    assert "convex@1.51.1/dist/browser.bundle.js" in home
    assert "/static/convex_live.js" in home
    assert "Raw input, claims, evidence, owner memory, and visitor memory are not projected" in home


def test_control_room_static_fallback_without_convex(client):
    home = client.get("/").text
    assert 'id="liveAudit"' in home
    assert "static fallback — Convex projection not configured" in home
    assert "convex_live.js" not in home
