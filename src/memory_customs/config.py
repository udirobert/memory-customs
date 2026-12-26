"""Environment-driven configuration. No secrets live here — only names."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    db_path: Path
    elcaro_base_url: str
    elcaro_timeout_s: float
    # Owner token gates approval writes. Empty = approvals open (local dev only).
    owner_token: str
    # Public demo namespace; anonymous writes land here, never in "owner".
    demo_namespace: str = "demo"
    owner_namespace: str = "owner"
    max_intake_chars: int = 20_000
    rate_limit_per_minute: int = 30
    # Connector base URLs are discovered at runtime via the Sprites gateway
    # (https://api.sprites.dev/v1/gateway/<provider>/...). These env vars only
    # select provider names / optional direct overrides for local dev.
    gateway_url: str = "https://api.sprites.dev/v1/gateway"
    extra: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_env(cls) -> Settings:
        db = os.environ.get("MC_DB_PATH", "./data/memory.db")
        Path(db).parent.mkdir(parents=True, exist_ok=True)
        return cls(
            db_path=Path(db),
            elcaro_base_url=os.environ.get(
                "ELCARO_BASE_URL", "https://api.elcaro.trustfall.xyz"
            ).rstrip("/"),
            elcaro_timeout_s=float(os.environ.get("ELCARO_TIMEOUT_S", "15")),
            owner_token=os.environ.get("MC_OWNER_TOKEN", ""),
            demo_namespace=os.environ.get("MC_DEMO_NAMESPACE", "demo"),
            owner_namespace=os.environ.get("MC_OWNER_NAMESPACE", "owner"),
            max_intake_chars=int(os.environ.get("MC_MAX_INTAKE_CHARS", "20000")),
            rate_limit_per_minute=int(os.environ.get("MC_RATE_LIMIT_PER_MIN", "30")),
            gateway_url=os.environ.get(
                "MC_GATEWAY_URL", "https://api.sprites.dev/v1/gateway"
            ).rstrip("/"),
        )
