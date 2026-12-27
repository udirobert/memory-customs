"""Deepgram connector — voice-note transcription with rich metadata.

Reaches Deepgram through the Sprites gateway when a connection exists; the
transcript is treated as untrusted input and goes through scan-first intake
like any other text. Returns None when no connector is available.
"""

from __future__ import annotations

import httpx

from .gateway import provider_base

_PARAMS = {
    "model": "nova-3",
    "smart_format": "true",
    "detect_entities": "true",
    "utterances": "true",
    "paragraphs": "true",
    "numerals": "true",
}


def transcribe_detailed(
    audio_bytes: bytes, content_type: str = "audio/wav"
) -> dict | None:
    """Transcribe plus confidence, duration, detected entities, and utterance
    segmentation. Returns None when the connector is unavailable or the
    request fails — callers degrade, never crash."""
    base = provider_base("deepgram")
    if not base:
        return None
    try:
        resp = httpx.post(
            f"{base}/v1/listen",
            params=_PARAMS,
            content=audio_bytes,
            headers={"Content-Type": content_type},
            timeout=60,
        )
        resp.raise_for_status()
        data = resp.json()
        channel = data["results"]["channels"][0]
        alt = channel["alternatives"][0]
        transcript = alt.get("transcript", "")
        if not transcript:
            return None
        entities = [
            {"text": e.get("text", ""), "label": e.get("label", "")}
            for e in alt.get("entities", [])
        ]
        utterances = [
            {
                "text": u.get("transcript", ""),
                "confidence": u.get("confidence"),
                "start": u.get("start"),
                "end": u.get("end"),
            }
            for u in data["results"].get("utterances", [])
        ]
        return {
            "transcript": transcript,
            "confidence": alt.get("confidence"),
            "duration": (data.get("metadata") or {}).get("duration"),
            "entities": entities,
            "utterances": utterances,
        }
    except Exception:
        return None


def transcribe(audio_bytes: bytes, content_type: str = "audio/wav") -> str | None:
    detailed = transcribe_detailed(audio_bytes, content_type)
    return detailed["transcript"] if detailed else None
