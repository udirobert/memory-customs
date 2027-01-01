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
    # Attack drills always land here and auto-reject as residue; never owner.
    lab_namespace: str = "lab"
    max_intake_chars: int = 20_000
    rate_limit_per_minute: int = 30
    # Stricter per-IP budget for public attack endpoints that grow the wall
    # and scoreboard (bounty, canned drill, attack matrix).
    attack_rate_limit_per_minute: int = 6
    # Per-IP budgets for model/transcription-backed public routes.
    ai_rate_limit_per_minute: int = 12
    audio_rate_limit_per_minute: int = 3
    # Connector base URLs are discovered at runtime via the Sprites gateway
    # (https://api.sprites.dev/v1/gateway/<provider>/...). These env vars only
    # select provider names / optional direct overrides for local dev.
    gateway_url: str = "https://api.sprites.dev/v1/gateway"
    # Extraction providers. ``auto`` keeps hosted extraction first and uses
    # Minico only when the hosted connector is unavailable; explicit provider
    # names select a single primary lane. Every lane still falls back to the
    # deterministic heuristic extractor on transport/parse failure.
    extractor_provider: str = "auto"
    minico_base_url: str = "http://127.0.0.1:8082/v1"
    minico_model: str = "Mincofficial/Minico-M2.1-1.7B-GGUF:Q4_K_M"
    minico_api_key: str = ""
    minico_timeout_s: float = 30.0
    minico_max_tokens: int = 700
    minico_temperature: float = 0.1
    minico_reasoning_effort: str = "low"
    # Optional Omega Memory sidecar. Disabled by default; when enabled it is a
    # derived encrypted local mirror of approved memories, never the canonical
    # ledger and never a path for pending/quarantined content.
    omega_memory_enabled: bool = False
    omega_memory_file: Path = Path("./data/omega-memory.json")
    omega_memory_bridge_path: Path | None = None
    omega_memory_timeout_s: float = 15.0
    # WorkOS AuthKit owner sign-in. Both must be set for /auth/* to activate.
    # WORKOS_API_KEY is the client_secret for the code exchange — WorkOS
    # requires it in the request body, which gateway connectors cannot inject,
    # so it lives in the service env (never committed).
    workos_client_id: str = ""
    workos_api_key: str = ""
    workos_owner_email: str = ""
    public_url: str = "https://memory-customs-b3xki.sprites.app"
    # Optional derived Convex projection. The ingest URL and export secret
    # authorize the service-to-Convex audit feed; the public URL is the
    # non-secret Convex cloud deployment used by browsers for live queries.
    convex_ingest_url: str = ""
    convex_export_secret: str = ""
    convex_public_url: str = ""
    convex_export_interval_s: float = 2.0
    convex_export_timeout_s: float = 4.0
    extra: dict[str, str] = field(default_factory=dict)

    @property
    def workos_enabled(self) -> bool:
        return bool(self.workos_client_id and self.workos_api_key)

    @property
    def owner_emails(self) -> set[str]:
        return {e.strip().lower() for e in self.workos_owner_email.split(",") if e.strip()}

    @property
    def convex_export_enabled(self) -> bool:
        return bool(self.convex_ingest_url and self.convex_export_secret)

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
            lab_namespace=os.environ.get("MC_LAB_NAMESPACE", "lab"),
            max_intake_chars=int(os.environ.get("MC_MAX_INTAKE_CHARS", "20000")),
            rate_limit_per_minute=int(os.environ.get("MC_RATE_LIMIT_PER_MIN", "30")),
            attack_rate_limit_per_minute=int(
                os.environ.get("MC_ATTACK_RATE_LIMIT_PER_MIN", "6")
            ),
            ai_rate_limit_per_minute=int(
                os.environ.get("MC_AI_RATE_LIMIT_PER_MIN", "12")
            ),
            audio_rate_limit_per_minute=int(
                os.environ.get("MC_AUDIO_RATE_LIMIT_PER_MIN", "3")
            ),
            gateway_url=os.environ.get(
                "MC_GATEWAY_URL", "https://api.sprites.dev/v1/gateway"
            ).rstrip("/"),
            extractor_provider=os.environ.get("MC_EXTRACTOR_PROVIDER", "auto"),
            minico_base_url=os.environ.get(
                "MC_MINICO_BASE_URL", "http://127.0.0.1:8082/v1"
            ).rstrip("/"),
            minico_model=os.environ.get(
                "MC_MINICO_MODEL", "Mincofficial/Minico-M2.1-1.7B-GGUF:Q4_K_M"
            ),
            minico_api_key=os.environ.get("MC_MINICO_API_KEY", ""),
            minico_timeout_s=float(os.environ.get("MC_MINICO_TIMEOUT_S", "30")),
            minico_max_tokens=int(os.environ.get("MC_MINICO_MAX_TOKENS", "700")),
            minico_temperature=float(os.environ.get("MC_MINICO_TEMPERATURE", "0.1")),
            minico_reasoning_effort=os.environ.get("MC_MINICO_REASONING_EFFORT", "low"),
            omega_memory_enabled=os.environ.get("MC_OMEGA_MEMORY_ENABLED", "")
            .strip()
            .lower()
            in {"1", "true", "yes", "on"},
            omega_memory_file=Path(
                os.environ.get("MC_OMEGA_MEMORY_FILE", "./data/omega-memory.json")
            ),
            omega_memory_bridge_path=(
                Path(os.environ["MC_OMEGA_MEMORY_BRIDGE"])
                if os.environ.get("MC_OMEGA_MEMORY_BRIDGE")
                else None
            ),
            omega_memory_timeout_s=float(os.environ.get("MC_OMEGA_MEMORY_TIMEOUT_S", "15")),
            workos_client_id=os.environ.get("WORKOS_CLIENT_ID", ""),
            workos_api_key=os.environ.get("WORKOS_API_KEY", ""),
            workos_owner_email=os.environ.get("MC_OWNER_EMAIL", ""),
            public_url=os.environ.get(
                "MC_PUBLIC_URL", "https://memory-customs-b3xki.sprites.app"
            ).rstrip("/"),
            convex_ingest_url=os.environ.get("MC_CONVEX_INGEST_URL", "").rstrip("/"),
            convex_export_secret=os.environ.get("MC_CONVEX_EXPORT_SECRET", ""),
            convex_public_url=os.environ.get("MC_CONVEX_PUBLIC_URL", "").rstrip("/"),
            convex_export_interval_s=float(os.environ.get("MC_CONVEX_EXPORT_INTERVAL_S", "2")),
            convex_export_timeout_s=float(os.environ.get("MC_CONVEX_EXPORT_TIMEOUT_S", "4")),
        )
