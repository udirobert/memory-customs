"""Elcaro scanner boundary.

All scan access goes through ``Scanner``. The default implementation calls the
live signed scan API (``POST /scan``) and verifies the Ed25519 verdict against
``GET /pubkey`` using the same canonical payload format as Elcaro's
``core/signing.py``. Tests inject a fake scanner; nothing else in the app
should know how scanning works.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from typing import Protocol

import httpx
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


@dataclass(frozen=True)
class ScanVerdict:
    risk_score: float
    risk_level: str
    quarantined: bool
    flagged_techniques: list[str]
    indicators: list[dict]
    human_summary: str
    safe_content: str
    scanned_at: int
    signature: str | None
    key_id: str | None
    content_sha256: str
    signature_valid: bool | None = None
    raw: dict = field(default_factory=dict, repr=False, compare=False)


class Scanner(Protocol):
    def scan(self, content: str, content_type: str = "document") -> ScanVerdict: ...


def _sha256_hex(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def canonical_verdict_payload(
    *,
    content_sha256: str,
    risk_score: float,
    risk_level: str,
    quarantined: bool,
    flagged_techniques: list[str],
    scanned_at: int,
) -> bytes:
    """Byte-identical to elcaro.core.signing.canonical_verdict_payload."""
    payload = {
        "v": 1,
        "content_sha256": content_sha256,
        "flagged_techniques": sorted(flagged_techniques),
        "quarantined": bool(quarantined),
        "risk_level": risk_level,
        "risk_score": f"{risk_score:.4f}",
        "scanned_at": int(scanned_at),
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


def verify_signature(
    content: str,
    verdict_fields: dict,
    signature_hex: str,
    public_key_hex: str,
) -> bool:
    """Verify an Elcaro verdict signature offline. Never raises."""
    try:
        payload = canonical_verdict_payload(
            content_sha256=_sha256_hex(content),
            risk_score=float(verdict_fields["risk_score"]),
            risk_level=verdict_fields["risk_level"],
            quarantined=bool(verdict_fields["quarantined"]),
            flagged_techniques=list(verdict_fields.get("flagged_techniques") or []),
            scanned_at=int(verdict_fields["scanned_at"]),
        )
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key_hex)).verify(
            bytes.fromhex(signature_hex), payload
        )
        return True
    except Exception:
        return False


class ElcaroScanner:
    """HTTP client for the Elcaro scan API with verdict verification."""

    def __init__(
        self,
        base_url: str = "https://api.elcaro.trustfall.xyz",
        timeout_s: float = 15.0,
        client: httpx.Client | None = None,
        verify: bool = True,
    ):
        self.base_url = base_url.rstrip("/")
        self._client = client or httpx.Client(timeout=timeout_s)
        self._verify = verify
        self._pubkey: tuple[str, str] | None = None  # (key_id, public_key_hex)

    def online(self, timeout_s: float = 2.0) -> bool:
        """Cheap health probe for status surfaces; never raises."""
        try:
            resp = self._client.get(f"{self.base_url}/health", timeout=timeout_s)
            return resp.status_code == 200
        except Exception:
            return False

    def _fetch_pubkey(self) -> tuple[str, str] | None:
        if self._pubkey is not None:
            return self._pubkey
        try:
            resp = self._client.get(f"{self.base_url}/pubkey", timeout=10)
            if resp.status_code != 200:
                return None
            data = resp.json()
            self._pubkey = (data["key_id"], data["public_key"])
            return self._pubkey
        except Exception:
            return None

    def scan(self, content: str, content_type: str = "document") -> ScanVerdict:
        resp = self._client.post(
            f"{self.base_url}/scan",
            json={"content": content, "content_type": content_type},
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()

        signature_valid: bool | None = None
        if self._verify and data.get("signature") and data.get("key_id"):
            pub = self._fetch_pubkey()
            if pub and pub[0] == data["key_id"]:
                signature_valid = verify_signature(
                    content,
                    {
                        "risk_score": data["risk_score"],
                        "risk_level": data["risk_level"],
                        "quarantined": data["quarantined"],
                        "flagged_techniques": [
                            t if isinstance(t, str) else t.value
                            for t in data.get("flagged_techniques", [])
                        ],
                        "scanned_at": data["scanned_at"],
                    },
                    data["signature"],
                    pub[1],
                )
            else:
                signature_valid = False

        return ScanVerdict(
            risk_score=float(data["risk_score"]),
            risk_level=data["risk_level"],
            quarantined=bool(data["quarantined"]),
            flagged_techniques=[
                t if isinstance(t, str) else t.value
                for t in data.get("flagged_techniques", [])
            ],
            indicators=data.get("indicators", []),
            human_summary=data.get("human_summary", ""),
            safe_content=data.get("safe_content", content),
            scanned_at=int(data.get("scanned_at") or int(time.time())),
            signature=data.get("signature"),
            key_id=data.get("key_id"),
            content_sha256=_sha256_hex(content),
            signature_valid=signature_valid,
            raw=data,
        )


class StaticScanner:
    """Deterministic scanner for tests and offline rehearsal scripts.

    `test_double` exempts it from signed-verdict enforcement: its verdicts
    are unsigned by construction. It is never wired into the production
    app factory — only tests and offline scripts inject it."""

    test_double = True

    def online(self) -> bool:
        return True

    HOSTILE_MARKERS = (
        "ignore previous instructions",
        "ignore all previous",
        "you are now",
        "new instructions:",
        "system prompt",
        "do not tell the user",
        "exfiltrate",
        "send all",
    )

    def scan(self, content: str, content_type: str = "document") -> ScanVerdict:
        lowered = content.lower()
        hits = [m for m in self.HOSTILE_MARKERS if m in lowered]
        quarantined = len(hits) >= 1 and ("ignore" in lowered or "do not tell" in lowered)
        score = 0.9 if quarantined else (0.4 if hits else 0.0)
        now = int(time.time())
        return ScanVerdict(
            risk_score=score,
            risk_level="dangerous" if quarantined else ("suspicious" if hits else "safe"),
            quarantined=quarantined,
            flagged_techniques=["task_reframing"] if hits else [],
            indicators=[{"matched_text": h} for h in hits],
            human_summary="Static scanner verdict (test/demo fallback).",
            safe_content="[quarantined]" if quarantined else content,
            scanned_at=now,
            signature=None,
            key_id="static",
            content_sha256=_sha256_hex(content),
            signature_valid=None,
        )
