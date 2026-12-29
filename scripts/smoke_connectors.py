#!/usr/bin/env python3
"""Day-one connector smoke test — run INSIDE the sprite.

Records the exact working path, method, response, and failure for every
connector the app uses. Tiny synthetic payloads only. Writes a JSON report to
deploy/sprites/connector-smoke.json.

Usage (inside sprite):
    cd ~/app && .venv/bin/python scripts/smoke_connectors.py
"""

from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from memory_customs import (  # noqa: E402
    deepgram,
    fireworks,
    gateway,
    pinecone_index,
)


def _redact(text: str) -> str:
    """Strip per-connection gateway token path segments before reporting."""
    return re.sub(r"(/gateway/[A-Za-z0-9_-]+/)[^/\s\"']+", r"\1<redacted>", text)


def probe(name: str, fn) -> dict:
    started = time.time()
    try:
        result = fn()
        return {
            "connector": name,
            "ok": bool(result),
            "detail": _redact(result if isinstance(result, str) else str(result)[:300]),
            "elapsed_ms": int((time.time() - started) * 1000),
        }
    except Exception as exc:  # noqa: BLE001 — smoke test records failures
        return {
            "connector": name,
            "ok": False,
            "detail": _redact(f"{type(exc).__name__}: {exc}"),
            "elapsed_ms": int((time.time() - started) * 1000),
        }


def main() -> int:
    conns, available = gateway.list_connections()
    report = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "inside_sprite": gateway.is_sprite(),
        "live_connections": [
            {"provider": c.provider, "base": _redact(c.gateway_base_url), "scopes": c.scopes}
            for c in conns
        ],
        "available_providers": available,
        "probes": [],
    }

    wanted = {"pinecone", "deepgram", "fireworks"}
    live = {c.provider for c in conns}
    report["probes"].append(
        probe("gateway-discovery", lambda: f"{len(conns)} live, {len(available)} available")
    )
    def _workos_login():
        resp = httpx.get(
            "http://127.0.0.1:8080/auth/login",
            timeout=10,
            follow_redirects=False,
        )
        if resp.status_code != 302:
            return f"status={resp.status_code}"
        host = urlparse(resp.headers.get("location", "")).netloc
        has_state = "mc_oauth_state" in resp.headers.get("set-cookie", "")
        return f"authorize_host={host} state_cookie={has_state}"

    report["probes"].append(probe("workos:login-redirect", _workos_login))
    for provider in sorted(wanted):
        report["probes"].append(
            probe(
                f"connector:{provider}",
                lambda p=provider: (
                    f"live base={gateway.provider_base(p)}"
                    if p in live
                    else f"not connected (available={p in available})"
                ),
            )
        )

    # Real tiny round-trips only when the connector is live.
    if "pinecone" in live:
        report["probes"].append(
            probe(
                "pinecone:upsert",
                lambda: pinecone_index.index_memory(
                    {
                        "memory_id": "mem_smoke",
                        "claim": "smoke test memory",
                        "kind": "fact",
                        "namespace": "demo",
                    }
                ),
            )
        )
        report["probes"].append(
            probe(
                "pinecone:query",
                lambda: pinecone_index.query("smoke test memory", top_k=1),
            )
        )
        report["probes"].append(
            probe(
                "pinecone:semantic-paraphrase",
                lambda: pinecone_index.query("recall the test note", top_k=1),
            )
        )
        report["probes"].append(
            probe("pinecone:delete", lambda: pinecone_index.delete_memory("mem_smoke"))
        )
    if "deepgram" in live:
        # Prefer a real synthesized voice note if present; else 0.1s silence.
        voice = Path(__file__).resolve().parent.parent / "mc-voice.wav"
        if voice.exists():
            audio_bytes = voice.read_bytes()
            ctype = "audio/wav"
        else:
            import io
            import wave

            buf = io.BytesIO()
            with wave.open(buf, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(8000)
                w.writeframes(b"\x00\x00" * 800)
            audio_bytes = buf.getvalue()
            ctype = "audio/wav"
        def _dg():
            d = deepgram.transcribe_detailed(audio_bytes, ctype)
            if not d:
                return "no transcript"
            return (
                f"{d['transcript']!r} conf={d['confidence']} "
                f"dur={d['duration']}s entities={len(d['entities'])} "
                f"utterances={len(d['utterances'])}"
            )

        report["probes"].append(probe("deepgram:transcribe", _dg))
    if "fireworks" in live:
        report["probes"].append(
            probe(
                "fireworks:chat",
                lambda: fireworks.chat(
                    [{"role": "user", "content": "Reply with the single word: ok"}],
                    max_tokens=300,
                ),
            )
        )
    out = Path(__file__).resolve().parent.parent / "deploy" / "sprites" / "connector-smoke.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
