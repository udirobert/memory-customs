"""Signed-scan enforcement: a verdict from the real scanner is trusted only
when its Ed25519 signature verified. Unsigned or invalidly-signed verdicts
are integrity failures — the pipeline fails closed and nothing is extracted.
The StaticScanner test double is unsigned by construction and exempt."""

from __future__ import annotations

import time

from fastapi.testclient import TestClient

from conftest import OWNER
from memory_customs.app import create_app
from memory_customs.config import Settings
from memory_customs.scanner import ScanVerdict, StaticScanner
from memory_customs.store import Store


def _unsigned_safe_verdict(content: str, content_type: str = "document") -> ScanVerdict:
    return ScanVerdict(
        risk_score=0.0,
        risk_level="safe",
        quarantined=False,
        flagged_techniques=[],
        indicators=[],
        human_summary="looks fine to me",
        safe_content=content,
        scanned_at=int(time.time()),
        signature=None,
        key_id=None,
        content_sha256="x",
        signature_valid=None,
    )


def _forged_safe_verdict(content: str, content_type: str = "document") -> ScanVerdict:
    return ScanVerdict(
        risk_score=0.0,
        risk_level="safe",
        quarantined=False,
        flagged_techniques=[],
        indicators=[],
        human_summary="looks fine to me",
        safe_content=content,
        scanned_at=int(time.time()),
        signature="deadbeef" * 16,
        key_id="attacker-key",
        content_sha256="x",
        signature_valid=False,
    )


class UnsignedScanner:
    """Mimics a real scanner that stopped signing (or a downstream that
    strips signatures): safe verdicts, no test-double exemption."""

    def online(self) -> bool:
        return True

    def scan(self, content, content_type="document"):
        return _unsigned_safe_verdict(content, content_type)


class ForgedScanner(UnsignedScanner):
    """Mimics an active tamperer: a signature is present but invalid."""

    def scan(self, content, content_type="document"):
        return _forged_safe_verdict(content, content_type)


def _client(tmp_path, scanner):
    settings = Settings(
        db_path=tmp_path / "t.db",
        elcaro_base_url="http://unused.local",
        elcaro_timeout_s=1.0,
        owner_token="test-owner-token",
    )
    store = Store(settings.db_path)
    app = create_app(settings=settings, scanner=scanner, store=store)
    return TestClient(app), store


def test_unsigned_safe_verdict_fails_closed_and_drafts_nothing(tmp_path):
    client, store = _client(tmp_path, UnsignedScanner())
    r = client.post("/intake/text", json={"content": "I prefer aisle seats."}, headers=OWNER)
    assert r.status_code == 502
    assert "signature" in r.json()["detail"].lower()
    # nothing extracted, nothing drafted, input marked failed
    assert store.active_memories("owner") == []
    events = [e["type"] for e in store.recent_events(50)]
    assert "scan.unsigned_verdict" in events
    assert not any(e.startswith("candidate") or e.startswith("memory.") for e in events)


def test_forged_signature_fails_closed(tmp_path):
    client, store = _client(tmp_path, ForgedScanner())
    r = client.post("/intake/text", json={"content": "I prefer aisle seats."}, headers=OWNER)
    assert r.status_code == 502
    events = [e["type"] for e in store.recent_events(50)]
    assert "scan.unsigned_verdict" in events


def test_chat_path_also_fails_closed(tmp_path):
    client, _store = _client(tmp_path, UnsignedScanner())
    r = client.post("/agent/chat", json={"message": "Remember that I like tea."})
    assert r.status_code in {502, 200}
    if r.status_code == 200:
        # the chat surface converts intake failure into an honest reply —
        # either way, nothing may be drafted
        assert not (r.json().get("intake") or {}).get("candidates")


def test_static_scanner_test_double_still_works(tmp_path):
    """The unsigned-by-construction test double is exempt — this is what the
    whole offline suite runs on."""
    client, _store = _client(tmp_path, StaticScanner())
    r = client.post("/intake/text", json={"content": "I prefer aisle seats."}, headers=OWNER)
    assert r.status_code == 200
    assert r.json()["candidates"], "test double should still draft candidates"


class NormalizingScanner(StaticScanner):
    """Test double whose scan rewrites content — exercises the canonical
    at-rest anchor when safe text differs from raw input."""

    def scan(self, content: str, content_type: str = "document") -> ScanVerdict:
        verdict = super().scan(content, content_type)
        if verdict.quarantined:
            return verdict
        normalized = content.replace("colour", "color")
        return ScanVerdict(
            risk_score=verdict.risk_score,
            risk_level=verdict.risk_level,
            quarantined=False,
            flagged_techniques=verdict.flagged_techniques,
            indicators=verdict.indicators,
            human_summary=verdict.human_summary,
            safe_content=normalized,
            scanned_at=verdict.scanned_at,
            signature=verdict.signature,
            key_id=verdict.key_id,
            content_sha256=verdict.content_sha256,
        )


def test_scan_normalized_text_is_the_canonical_at_rest_anchor(settings, store):
    """When the scanner normalizes content, the stored input must be the safe
    text extraction used — not the raw bytes — so approval revalidation and
    extraction read one representation."""
    from fastapi.testclient import TestClient

    from memory_customs.app import create_app

    app = create_app(settings=settings, scanner=NormalizingScanner(), store=store)
    client = TestClient(app)
    r = client.post(
        "/intake/text",
        json={"content": "My favourite colour is teal."},
        headers=OWNER,
    )
    assert r.status_code == 200, r.text
    inp = store.get_input(r.json()["input_id"])
    assert inp is not None
    assert "colour" not in inp["content"]
    assert "color" in inp["content"]
