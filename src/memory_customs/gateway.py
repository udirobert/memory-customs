"""Sprites API-gateway connector discovery.

Connectors reach third-party APIs through the Sprites gateway, which injects
credentials server-side. We never hold provider keys. From inside a sprite the
gateway is reachable directly; the same code works locally when the gateway is
reachable (it authenticates by sprite identity, so outside a sprite it returns
nothing useful — connectors then report unavailable and the app degrades).
"""

from __future__ import annotations

import os
from dataclasses import dataclass

import httpx

GATEWAY_LIST = "https://api.sprites.dev/v1/gateway/list"


@dataclass(frozen=True)
class ConnectorInfo:
    provider: str
    gateway_base_url: str
    scopes: list[str]
    available: bool


def list_connections(timeout_s: float = 10.0) -> tuple[list[ConnectorInfo], list[str]]:
    """Return (live connections, available-but-not-connected provider names)."""
    try:
        resp = httpx.get(GATEWAY_LIST, timeout=timeout_s)
        resp.raise_for_status()
        data = resp.json()
    except Exception:
        return [], []
    conns = [
        ConnectorInfo(
            provider=c.get("provider", ""),
            gateway_base_url=c.get("gateway_base_url", "").rstrip("/"),
            scopes=c.get("scopes", []),
            available=True,
        )
        for c in data.get("connections", [])
    ]
    available = [a.get("provider", "") for a in data.get("available", [])]
    return conns, available


def provider_base(provider: str, timeout_s: float = 10.0) -> str | None:
    """Resolve a live connector's gateway base URL for ``provider``."""
    conns, _ = list_connections(timeout_s)
    for c in conns:
        if c.provider == provider:
            return c.gateway_base_url
    return None


def is_sprite() -> bool:
    return os.path.exists("/.sprite/api.sock")
