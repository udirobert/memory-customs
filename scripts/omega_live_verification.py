#!/usr/bin/env python3
"""Live Omega Memory mirror verification for a deployed Memory Customs service.

Uses synthetic visitor memory only. The owner token is read from
``MC_OWNER_TOKEN`` and is never printed. Typical Sprite use:

    MC_OWNER_TOKEN=... python scripts/omega_live_verification.py \
      --base-url http://127.0.0.1:8080 --output omega-live.json
"""

from __future__ import annotations

import argparse
import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx


def step(evidence: dict[str, Any], name: str, ok: bool, **detail: Any) -> None:
    evidence["steps"].append({"step": name, "ok": bool(ok), **detail})
    if not ok:
        raise RuntimeError(f"{name}: {detail!r}")


def chat(client: httpx.Client, message: str) -> dict[str, Any]:
    for attempt in range(3):
        response = client.post("/agent/chat", json={"message": message}, timeout=60)
        if response.status_code != 429 or attempt == 2:
            response.raise_for_status()
            return response.json()
        retry_after = int(response.headers.get("Retry-After", "5") or "5")
        time.sleep(min(retry_after + 0.2, 65))
    raise RuntimeError("unreachable rate-limit retry state")


def run(base_url: str, owner_token: str) -> dict[str, Any]:
    evidence: dict[str, Any] = {
        "run_at": datetime.now(UTC).isoformat(),
        "base_url": base_url,
        "synthetic_data": True,
        "checks": {},
        "steps": [],
    }
    headers = {"X-Owner-Token": owner_token}

    def owner_get(path: str) -> Any:
        response = httpx.get(base_url + path, headers=headers, timeout=15)
        response.raise_for_status()
        return response.json()

    def omega_status(namespace: str) -> dict[str, Any]:
        return owner_get(f"/memory/omega/status?namespace={namespace}")

    def wait_status(
        namespace: str, *, active: int, inactive: int, timeout: float = 15
    ) -> dict[str, Any]:
        end = time.time() + timeout
        last: dict[str, Any] = {}
        while time.time() < end:
            try:
                last = omega_status(namespace)
            except Exception as exc:  # polling evidence only; final mismatch fails below
                last = {"error": type(exc).__name__}
            if last.get("activeCount") == active and last.get("inactiveCount") == inactive:
                return last
            time.sleep(0.5)
        raise RuntimeError(
            f"omega status timeout active={active} inactive={inactive} last={last}"
        )

    clients = [
        httpx.Client(base_url=base_url, timeout=60, follow_redirects=True)
        for _ in range(3)
    ]
    home = clients[0].get("/")
    home.raise_for_status()
    visitor = clients[0].cookies.get("mc_visitor", "")
    if not visitor.startswith("visitor-"):
        raise RuntimeError("visitor cookie missing")
    for client in clients[1:]:
        client.cookies.set("mc_visitor", visitor)
    evidence["visitor_namespace"] = visitor

    initial_id = ""
    update_id = ""
    try:
        remembered = chat(clients[0], "Remember that my dog is named Rex.")
        initial = (remembered.get("intake") or {}).get("candidates", [{}])[0]
        initial_id = initial.get("memory_id") or ""
        step(
            evidence,
            "initial_auto_approved",
            initial.get("auto_approved") is True and bool(initial_id),
            memory_id=initial_id,
            kind=initial.get("kind"),
            policy_state=initial.get("policy_state"),
        )
        status = wait_status(visitor, active=1, inactive=0)
        step(evidence, "omega_initial_active", True, status=status)

        search = owner_get(f"/memory/omega/search?namespace={visitor}&text=Rex&limit=5")
        hits = search.get("results", [])
        step(
            evidence,
            "omega_search_initial",
            len(hits) == 1 and "Rex" in hits[0].get("content", ""),
            result_count=len(hits),
            canonical_id=hits[0].get("canonicalMemoryId") if hits else None,
        )

        updated = chat(clients[0], "Actually, my dog is named Milo.")
        update = (updated.get("intake") or {}).get("candidates", [{}])[0]
        update_id = update.get("memory_id") or ""
        supersedes = ((update.get("review") or {}).get("policy") or {}).get("supersedes")
        step(
            evidence,
            "update_auto_superseded",
            update.get("auto_approved") is True and supersedes == initial_id,
            memory_id=update_id,
            supersedes=supersedes,
        )
        status = wait_status(visitor, active=1, inactive=1)
        step(evidence, "omega_supersession_counts", True, status=status)

        search_new = owner_get(f"/memory/omega/search?namespace={visitor}&text=Milo&limit=5")
        search_old = owner_get(f"/memory/omega/search?namespace={visitor}&text=Rex&limit=5")
        step(
            evidence,
            "omega_search_replacement_only",
            len(search_new.get("results", [])) == 1
            and len(search_old.get("results", [])) == 0,
            new_count=len(search_new.get("results", [])),
            old_count=len(search_old.get("results", [])),
        )

        recall = chat(clients[1], "What is my dog's name?")
        answer = recall.get("short_answer", "")
        step(
            evidence,
            "canonical_new_chat_recall",
            "Milo" in answer and "Rex" not in answer,
            answer=answer,
        )

        forgotten = chat(clients[1], "Please forget my dog’s name.")
        step(
            evidence,
            "targeted_forget",
            forgotten.get("kind") == "forget"
            and "Forgot 1 approved memory" in forgotten.get("short_answer", ""),
            answer=forgotten.get("short_answer", ""),
        )
        status = wait_status(visitor, active=0, inactive=0)
        step(evidence, "omega_post_forget_empty", True, status=status)

        post = chat(clients[2], "What is my dog's name?")
        post_answer = post.get("short_answer", "")
        step(
            evidence,
            "canonical_post_forget_empty",
            "Milo" not in post_answer
            and "Rex" not in post_answer
            and len(post.get("memories", [])) == 0,
            answer=post_answer,
            memory_count=len(post.get("memories", [])),
        )

        events = owner_get("/events?limit=200")
        omega_events = [
            {"type": e.get("type"), "entity_id": e.get("entity_id"), "payload": e.get("payload")}
            for e in events
            if str(e.get("type", "")).startswith("memory.omega")
            and e.get("entity_id") in {initial_id, update_id}
        ]
        evidence["omega_events"] = omega_events
        export_count = sum(1 for e in omega_events if e["type"] == "memory.omega_exported")
        forget_events = [e for e in omega_events if e["type"] == "memory.omega_forgotten"]
        forget_ok = any(
            (e.get("payload") or {}).get("all_verified") is True
            and (e.get("payload") or {}).get("deleted_count", 0) >= 2
            for e in forget_events
        )
        step(
            evidence,
            "omega_ledger_evidence",
            export_count >= 2 and forget_ok,
            export_events=export_count,
            forget_events=forget_events,
        )
        evidence["checks"]["all_passed"] = True
    except Exception as exc:
        evidence["checks"]["all_passed"] = False
        evidence["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        try:
            for memory in clients[0].get("/memory", timeout=10).json():
                clients[0].post(f"/memory/{memory['memory_id']}/forget", timeout=10)
        except Exception:
            pass
    return evidence


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8080")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    owner_token = os.environ.get("MC_OWNER_TOKEN", "")
    if not owner_token:
        raise SystemExit("MC_OWNER_TOKEN is required and is never printed")
    evidence = run(args.base_url.rstrip("/"), owner_token)
    rendered = json.dumps(evidence, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(rendered)
    print(rendered, end="")
    return 0 if evidence.get("checks", {}).get("all_passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
