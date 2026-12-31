"""Minico OpenAI-compatible local inference client.

The typical deployment is llama.cpp's ``llama-server`` bound to localhost on
the same Sprite as Memory Customs. Transport or shape failures return None so
the app can degrade to the deterministic extractor; candidate quality is still
decided by policy validation downstream.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request


def configured(base_url: str) -> bool:
    return bool((base_url or "").strip())


def available(base_url: str, api_key: str = "", timeout_s: float = 1.5) -> bool:
    if not configured(base_url):
        return False
    url = base_url.rstrip("/") + "/models"
    req = urllib.request.Request(url, headers=_headers(api_key))
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            return 200 <= resp.status < 300
    except (OSError, urllib.error.URLError):
        return False


def chat(
    messages: list[dict],
    *,
    base_url: str,
    model: str,
    api_key: str = "",
    timeout_s: float = 30.0,
    max_tokens: int = 700,
    temperature: float = 0.1,
    reasoning_effort: str = "",
) -> str | None:
    """One chat completion, or None on any transport/protocol failure."""
    if not configured(base_url):
        return None
    payload = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    if reasoning_effort:
        payload["chat_template_kwargs"] = {"reasoning_effort": reasoning_effort}
    body = json.dumps(payload).encode()
    req = urllib.request.Request(
        base_url.rstrip("/") + "/chat/completions",
        data=body,
        headers={**_headers(api_key), "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            payload = json.loads(resp.read().decode())
        return payload["choices"][0]["message"].get("content")
    except (OSError, ValueError, KeyError, IndexError, TypeError, urllib.error.URLError):
        return None


def _headers(api_key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {api_key}"} if api_key else {}
