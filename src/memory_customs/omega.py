"""Optional Omega Memory mirror.

Omega is a derived, operator-enabled sidecar. SQLite and the Memory Customs
ledger remain canonical. Only approved memory rows are mirrored; pending,
quarantined, rejected, or scan-stage content never crosses this boundary.
Bridge failures are reported to the caller but must not change canonical
memory decisions.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any

from .policy import memory_slot_key

OMEGA_PACKAGE = "@future-agi/omega-memory"
OMEGA_PACKAGE_VERSION = "1.9.3"


class OmegaMirrorError(RuntimeError):
    pass


class OmegaMemoryMirror:
    def __init__(
        self,
        *,
        enabled: bool,
        file_path: Path,
        bridge_path: Path,
        timeout_s: float = 15.0,
    ) -> None:
        self.enabled = enabled
        self.file_path = file_path
        self.bridge_path = bridge_path
        self.timeout_s = timeout_s
        # FileMemoryStore maintains an internal audit log, so even searches
        # write; concurrent node processes can contend on the encrypted file.
        # Every bridge operation is serialised per process — the mirror is a
        # best-effort derived sidecar, so backpressure here never blocks the
        # canonical pipeline beyond one subprocess timeout.
        self._lock = threading.Lock()

    @property
    def available(self) -> bool:
        return bool(
            self.enabled
            and self.bridge_path.exists()
            and (self.bridge_path.parent / "node_modules" / "@future-agi" / "omega-memory").exists()
            and shutil.which("node")
        )

    def _run(self, command: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not self.enabled:
            raise OmegaMirrorError("omega memory mirror is disabled")
        if not self.available:
            raise OmegaMirrorError("omega memory bridge is unavailable")
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        body = {
            "command": command,
            "filePath": str(self.file_path),
            **payload,
        }
        try:
            with self._lock:
                proc = subprocess.run(
                    ["node", str(self.bridge_path)],
                    input=json.dumps(body),
                    capture_output=True,
                    text=True,
                    timeout=self.timeout_s,
                    check=False,
                )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise OmegaMirrorError(type(exc).__name__) from exc
        try:
            result = json.loads((proc.stdout or "").strip().splitlines()[-1])
        except (IndexError, json.JSONDecodeError) as exc:
            raise OmegaMirrorError("invalid bridge response") from exc
        if proc.returncode != 0 or not result.get("ok"):
            detail = str(result.get("error") or "bridge failed")
            if result.get("reason"):
                detail += f":{result['reason']}"
            raise OmegaMirrorError(detail)
        return result

    def upsert_memory(
        self, memory: dict[str, Any], supersedes: str | None = None
    ) -> dict[str, Any]:
        claim = memory.get("claim") or ""
        payload = {
            "memory": {
                "canonicalMemoryId": memory.get("memory_id") or "",
                "namespace": memory.get("namespace") or "",
                "claim": claim,
                "kind": memory.get("kind") or "fact",
                "approvedBy": memory.get("approved_by") or "",
                "approvedAt": memory.get("approved_at") or "",
                "memorySlot": memory_slot_key(claim),
                "supersedesCanonicalId": supersedes or None,
            }
        }
        return self._run("upsert", payload)

    def erase_memory(self, memory: dict[str, Any], *, reason: str) -> dict[str, Any]:
        return self._run(
            "erase",
            {
                "canonicalMemoryId": memory.get("memory_id") or "",
                "namespace": memory.get("namespace") or "",
                "reason": reason,
            },
        )

    def search(self, *, namespace: str, text: str, limit: int = 5) -> dict[str, Any]:
        return self._run(
            "search",
            {"namespace": namespace, "text": text, "limit": limit},
        )

    def status(self, *, namespace: str) -> dict[str, Any]:
        return self._run("status", {"namespace": namespace})


def project_bridge_path() -> Path:
    return Path(__file__).resolve().parents[2] / "integrations" / "omega-memory" / "bridge.mjs"
