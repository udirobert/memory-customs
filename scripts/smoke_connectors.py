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
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from memory_customs import box_export, deepgram, gateway, pinecone_index  # noqa: E402


def probe(name: str, fn) -> dict:
    started = time.time()
    try:
        result = fn()
        return {
            "connector": name,
            "ok": bool(result),
            "detail": result if isinstance(result, str) else str(result)[:300],
            "elapsed_ms": int((time.time() - started) * 1000),
        }
    except Exception as exc:  # noqa: BLE001 — smoke test records failures
        return {
            "connector": name,
            "ok": False,
            "detail": f"{type(exc).__name__}: {exc}",
            "elapsed_ms": int((time.time() - started) * 1000),
        }


def main() -> int:
    conns, available = gateway.list_connections()
    report = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "inside_sprite": gateway.is_sprite(),
        "live_connections": [
            {"provider": c.provider, "base": c.gateway_base_url, "scopes": c.scopes}
            for c in conns
        ],
        "available_providers": available,
        "probes": [],
    }

    wanted = {"pinecone", "box", "deepgram", "openai", "fireworks", "anthropic"}
    live = {c.provider for c in conns}
    report["probes"].append(
        probe("gateway-discovery", lambda: f"{len(conns)} live, {len(available)} available")
    )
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
                "pinecone:upsert+query",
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
    if "deepgram" in live:
        # 0.1s of silence WAV — enough to exercise the transcription path.
        import base64
        import io
        import wave

        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(8000)
            w.writeframes(b"\x00\x00" * 800)
        report["probes"].append(
            probe("deepgram:transcribe", lambda: deepgram.transcribe(buf.getvalue()))
        )
    if "box" in live:
        report["probes"].append(
            probe(
                "box:export",
                lambda: box_export.export_receipt({"smoke": True, "at": time.time()}),
            )
        )

    out = Path(__file__).resolve().parent.parent / "deploy" / "sprites" / "connector-smoke.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
