"""Deepgram connector — short voice-note transcription.

Reaches Deepgram through the Sprites gateway when a connection exists; the
transcript is treated as untrusted input and goes through scan-first intake
like any other text. Returns None when no connector is available.
"""

from __future__ import annotations

import httpx

from .gateway import provider_base


def transcribe(audio_bytes: bytes, content_type: str = "audio/wav") -> str | None:
    base = provider_base("deepgram")
    if not base:
        return None
    try:
        resp = httpx.post(
            f"{base}/v1/listen",
            params={"model": "nova-3", "smart_format": "true"},
            content=audio_bytes,
            headers={"Content-Type": content_type},
            timeout=60,
        )
        resp.raise_for_status()
        return resp.json()["results"]["channels"][0]["alternatives"][0]["transcript"]
    except Exception:
        return None
