"""Fireworks connector — chat-completions inference through the Sprites
gateway. No API key on the Sprite; the gateway injects it. Used by the LLM
extractor. Returns None when the connector is unavailable or the call fails.
"""

from __future__ import annotations

import os
import time

import httpx

from .gateway import provider_base

_MODEL = os.environ.get(
    "MC_LLM_MODEL", "accounts/fireworks/models/deepseek-v4p1-flash-1214"
)


def model() -> str:
    return _MODEL


def available() -> bool:
    return provider_base("fireworks") is not None


def chat(messages: list[dict], max_tokens: int = 2000, temperature: float = 0.0) -> str | None:
    """Single non-streaming chat completion. Returns assistant content or
    None on any failure — callers degrade to the heuristic extractor."""
    base = provider_base("fireworks")
    if not base:
        return None
    for attempt in range(3):
        try:
            resp = httpx.post(
                f"{base}/inference/v1/chat/completions",
                json={
                    "model": _MODEL,
                    "messages": messages,
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                },
                timeout=90,
            )
            if resp.status_code == 502 and attempt < 2:
                time.sleep(1.5 * (attempt + 1))
                continue
            if resp.status_code != 200:
                return None
            content = resp.json()["choices"][0]["message"].get("content")
            return content or None
        except Exception:
            if attempt == 2:
                return None
            time.sleep(1.5 * (attempt + 1))
    return None
