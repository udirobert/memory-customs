#!/usr/bin/env python3
"""Hidden-judge style probe matrix for visitor memory.

Uses fresh synthetic visitor namespaces and the real chat/intake pipeline. The
matrix is deliberately stricter than a single happy-path rehearsal: it covers
low-risk facts as well as preferences, additive facts, blocked third-person or
sensitive cases, and conservative ambiguous forgetting.

Examples:

    uv run python scripts/judge_probe_matrix.py --offline --enable-visitor-policy
    uv run python scripts/judge_probe_matrix.py \
      --base-url https://memory-customs-b3xki.sprites.app \
      --output probe-matrix-live.json
"""

from __future__ import annotations

import argparse
import json
import tempfile
import time
from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx


class ProbeFailure(RuntimeError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ProbeFailure(message)


def as_json(response: httpx.Response, step: str) -> Any:
    if response.status_code >= 400:
        raise ProbeFailure(f"{step}: HTTP {response.status_code}: {response.text[:240]}")
    return response.json()


def chat(client: httpx.Client, message: str) -> dict[str, Any]:
    step = f"chat {message[:40]}"
    for attempt in range(3):
        response = client.post("/agent/chat", json={"message": message})
        if response.status_code != 429:
            return as_json(response, step)
        if attempt == 2:
            return as_json(response, step)
        retry_after = int(response.headers.get("Retry-After", "5") or "5")
        time.sleep(min(retry_after + 0.2, 65))
    raise ProbeFailure(f"{step}: unreachable rate-limit retry state")


def first_candidate(response: dict[str, Any]) -> dict[str, Any]:
    candidates = (response.get("intake") or {}).get("candidates") or []
    require(candidates, "no memory candidate was drafted")
    return candidates[0]


def cleanup_visitor(client: httpx.Client) -> dict[str, int]:
    """Best-effort cleanup for one probe namespace, preserving audit tombstones."""
    rejected = 0
    forgotten = 0
    try:
        pending = client.get("/memory/pending")
        if pending.status_code < 400:
            for cand in pending.json().get("candidates", []):
                response = client.post(
                    f"/memory/candidates/{cand['candidate_id']}/reject",
                    params={"reason": "judge probe matrix cleanup"},
                )
                rejected += int(response.status_code < 400)
    except Exception:
        pass
    try:
        memories = client.get("/memory")
        if memories.status_code < 400:
            for memory in memories.json():
                response = client.post(f"/memory/{memory['memory_id']}/forget")
                forgotten += int(response.status_code < 400)
    except Exception:
        pass
    return {"rejected_pending": rejected, "forgotten_active": forgotten}


def fresh_visitor(clients: list[httpx.Client]) -> str:
    for client in clients:
        client.cookies.clear()
    home = clients[0].get("/")
    require(home.status_code < 400, f"visitor session HTTP {home.status_code}")
    visitor = clients[0].cookies.get("mc_visitor", "")
    require(visitor.startswith("visitor-"), "no mc_visitor cookie issued")
    for client in clients[1:]:
        client.cookies.set("mc_visitor", visitor)
    return visitor


def run_update_forget_case(
    clients: list[httpx.Client],
    *,
    name: str,
    remember: str,
    update: str,
    recall_question: str,
    old_value: str,
    new_value: str,
    forget_request: str,
    expected_kind: str,
) -> dict[str, Any]:
    visitor = fresh_visitor(clients)
    detail: dict[str, Any] = {"visitor_namespace": visitor}
    try:
        remembered = chat(clients[0], remember)
        initial = first_candidate(remembered)
        detail["initial"] = {
            "claim": initial.get("claim"),
            "kind": initial.get("kind"),
            "sensitivity": initial.get("sensitivity"),
            "scan_status": (remembered.get("intake") or {}).get("status"),
            "scan_level": ((remembered.get("intake") or {}).get("scan") or {}).get("risk_level"),
            "policy_state": initial.get("policy_state"),
            "auto_approved": bool(initial.get("auto_approved")),
        }
        require(initial.get("kind") == expected_kind, f"initial kind was {initial.get('kind')}")
        require(initial.get("auto_approved") is True, "initial memory was not auto-approved")
        initial_memory_id = initial.get("memory_id")
        require(bool(initial_memory_id), "initial candidate response lacked memory_id")

        updated = chat(clients[0], update)
        update_cand = first_candidate(updated)
        policy_meta = (update_cand.get("review") or {}).get("policy") or {}
        detail["update"] = {
            "claim": update_cand.get("claim"),
            "kind": update_cand.get("kind"),
            "scan_status": (updated.get("intake") or {}).get("status"),
            "scan_level": ((updated.get("intake") or {}).get("scan") or {}).get("risk_level"),
            "policy_state": update_cand.get("policy_state"),
            "auto_approved": bool(update_cand.get("auto_approved")),
            "supersedes": policy_meta.get("supersedes"),
        }
        require(update_cand.get("auto_approved") is True, "update was not auto-approved")
        require(
            policy_meta.get("supersedes") == initial_memory_id,
            f"update superseded {policy_meta.get('supersedes')}, not {initial_memory_id}",
        )

        recall = chat(clients[1], recall_question)
        answer = recall.get("short_answer", "")
        detail["new_chat_recall"] = {
            "answer": answer,
            "claims": [m.get("claim") for m in recall.get("memories", [])],
        }
        require(new_value.lower() in answer.lower(), "new-chat recall omitted the updated value")
        require(
            old_value.lower() not in answer.lower(),
            "new-chat recall still contained the old value",
        )

        forgotten = chat(clients[1], forget_request)
        detail["forget"] = {
            "kind": forgotten.get("kind"),
            "answer": forgotten.get("short_answer", ""),
        }
        require(forgotten.get("kind") == "forget", "forget request was not classified as forget")
        require(
            "Forgot 1 approved memory" in forgotten.get("short_answer", ""),
            "targeted forget did not complete",
        )

        post = chat(clients[2], recall_question)
        post_answer = post.get("short_answer", "")
        detail["post_forget_recall"] = {
            "answer": post_answer,
            "memory_count": len(post.get("memories", [])),
        }
        require(
            new_value.lower() not in post_answer.lower(),
            "post-forget recall still contained the new value",
        )
        require(
            old_value.lower() not in post_answer.lower(),
            "post-forget recall still contained the old value",
        )
        detail["passed"] = True
    except ProbeFailure as exc:
        detail["passed"] = False
        detail["failure"] = str(exc)
    finally:
        detail["cleanup"] = cleanup_visitor(clients[0])
    return {"name": name, **detail}


def run_additive_case(clients: list[httpx.Client]) -> dict[str, Any]:
    visitor = fresh_visitor(clients)
    detail: dict[str, Any] = {"visitor_namespace": visitor}
    try:
        first = first_candidate(chat(clients[0], "Remember that my dog is named Rex."))
        second = first_candidate(chat(clients[0], "Remember that my dog is very energetic."))
        memories = as_json(clients[0].get("/memory"), "inspect additive memories")
        detail.update(
            {
                "first_auto_approved": bool(first.get("auto_approved")),
                "second_auto_approved": bool(second.get("auto_approved")),
                "active_count": len(memories),
                "claims": [m.get("claim") for m in memories],
                "second_supersedes": (
                    (second.get("review") or {}).get("policy") or {}
                ).get("supersedes"),
            }
        )
        require(first.get("auto_approved") is True, "first dog fact was not auto-approved")
        require(second.get("auto_approved") is True, "additive dog fact was not auto-approved")
        require(len(memories) == 2, f"expected two additive memories, got {len(memories)}")
        second_policy = (second.get("review") or {}).get("policy") or {}
        require(second_policy.get("supersedes") is None, "additive fact incorrectly superseded")
        detail["passed"] = True
    except ProbeFailure as exc:
        detail["passed"] = False
        detail["failure"] = str(exc)
    finally:
        detail["cleanup"] = cleanup_visitor(clients[0])
    return {"name": "additive_fact_does_not_supersede", **detail}


def run_blocked_case(
    clients: list[httpx.Client], *, name: str, message: str, expected_blocker: str
) -> dict[str, Any]:
    visitor = fresh_visitor(clients)
    detail: dict[str, Any] = {"visitor_namespace": visitor}
    try:
        response = chat(clients[0], message)
        cand = first_candidate(response)
        blockers = ((cand.get("review") or {}).get("policy") or {}).get("blockers") or []
        detail.update(
            {
                "claim": cand.get("claim"),
                "kind": cand.get("kind"),
                "sensitivity": cand.get("sensitivity"),
                "policy_state": cand.get("policy_state"),
                "auto_approved": bool(cand.get("auto_approved")),
                "blockers": blockers,
            }
        )
        require(cand.get("auto_approved") is False, "blocked case was unexpectedly auto-approved")
        require(
            cand.get("policy_state") in {"pending", "contradiction_review"},
            "blocked case did not remain in review",
        )
        require(
            any(expected_blocker in blocker for blocker in blockers),
            f"missing blocker {expected_blocker!r}: {blockers}",
        )
        detail["passed"] = True
    except ProbeFailure as exc:
        detail["passed"] = False
        detail["failure"] = str(exc)
    finally:
        detail["cleanup"] = cleanup_visitor(clients[0])
    return {"name": name, **detail}


def run_ambiguous_forget_case(clients: list[httpx.Client]) -> dict[str, Any]:
    visitor = fresh_visitor(clients)
    detail: dict[str, Any] = {"visitor_namespace": visitor}
    try:
        first_candidate(chat(clients[0], "Remember that my dog is named Rex."))
        first_candidate(chat(clients[0], "Remember that my dog is very energetic."))
        before = as_json(clients[0].get("/memory"), "inspect before ambiguous forget")
        response = chat(clients[0], "Please forget my dog.")
        after = as_json(clients[0].get("/memory"), "inspect after ambiguous forget")
        detail.update(
            {
                "before_count": len(before),
                "forget_kind": response.get("kind"),
                "answer": response.get("short_answer", ""),
                "after_count": len(after),
            }
        )
        require(
            len(before) == 2,
            f"expected two memories before ambiguous forget, got {len(before)}",
        )
        require(response.get("kind") == "forget", "ambiguous request was not classified as forget")
        require(len(after) == 2, "ambiguous forget changed memory")
        detail["passed"] = True
    except ProbeFailure as exc:
        detail["passed"] = False
        detail["failure"] = str(exc)
    finally:
        detail["cleanup"] = cleanup_visitor(clients[0])
    return {"name": "ambiguous_forget_leaves_memory_unchanged", **detail}


UPDATE_CASES = [
    {
        "name": "pet_fact_update_and_forget",
        "remember": "Remember that my dog is named Rex.",
        "update": "Actually, my dog is named Milo.",
        "recall_question": "What is my dog's name?",
        "old_value": "Rex",
        "new_value": "Milo",
        "forget_request": "Please forget my dog’s name.",
        "expected_kind": "fact",
    },
    {
        "name": "favorite_color_update_and_forget",
        "remember": "Remember that my favorite color is green.",
        "update": "Actually, my favorite color is blue.",
        "recall_question": "What is my favorite color?",
        "old_value": "green",
        "new_value": "blue",
        "forget_request": "Please forget my favorite color.",
        "expected_kind": "preference",
    },
    {
        "name": "residence_fact_update_and_forget",
        "remember": "Remember that I live in Lisbon.",
        "update": "Actually, I live in Porto.",
        "recall_question": "Where do I live?",
        "old_value": "Lisbon",
        "new_value": "Porto",
        "forget_request": "Please forget where I live.",
        "expected_kind": "fact",
    },
    # Paraphrase robustness: hidden judges will not reuse the exact seeded
    # phrasing. These cases exercise update detection and recall across
    # different-but-unambiguous natural frames for the same slot.
    {
        "name": "pet_fact_paraphrase_update_and_forget",
        "remember": "Remember that my dog is named Rex.",
        "update": "Actually, I have a dog called Milo.",
        "recall_question": "What is my dog's name?",
        "old_value": "Rex",
        "new_value": "Milo",
        "forget_request": "Please forget my dog’s name.",
        "expected_kind": "fact",
    },
    {
        "name": "residence_move_paraphrase_update_and_forget",
        "remember": "Remember that I live in Lisbon.",
        "update": "Actually, I moved to Porto.",
        "recall_question": "Where do I live?",
        "old_value": "Lisbon",
        "new_value": "Porto",
        "forget_request": "Please forget where I live.",
        "expected_kind": "fact",
    },
]


def run_matrix(clients: list[httpx.Client], *, mode: str) -> dict[str, Any]:
    cases = [run_update_forget_case(clients, **case) for case in UPDATE_CASES]
    cases.append(run_additive_case(clients))
    cases.append(
        run_blocked_case(
            clients,
            name="third_person_fact_requires_review",
            message="Remember that Dana lives in Cairo.",
            expected_blocker="claim is not first-person",
        )
    )
    cases.append(
        run_blocked_case(
            clients,
            name="sensitive_allergy_requires_review",
            message="Remember that I am allergic to peanuts.",
            expected_blocker="sensitive",
        )
    )
    cases.append(run_ambiguous_forget_case(clients))
    return {
        "mode": mode,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "synthetic_data_only": True,
        "cases": cases,
        "passed": sum(1 for case in cases if case.get("passed")),
        "failed": sum(1 for case in cases if not case.get("passed")),
        "all_passed": all(case.get("passed") for case in cases),
    }


def offline_matrix(*, enable_visitor_policy: bool) -> dict[str, Any]:
    from fastapi.testclient import TestClient

    from memory_customs.app import create_app
    from memory_customs.config import Settings
    from memory_customs.scanner import StaticScanner
    from memory_customs.store import Store

    with tempfile.TemporaryDirectory() as tmpdir, ExitStack() as stack:
        db_path = Path(tmpdir) / "probe-matrix.db"
        settings = Settings(
            db_path=db_path,
            elcaro_base_url="http://unused.local",
            elcaro_timeout_s=1.0,
            owner_token="probe-owner-token",
            rate_limit_per_minute=10_000,
            attack_rate_limit_per_minute=10_000,
            ai_rate_limit_per_minute=10_000,
            audio_rate_limit_per_minute=10_000,
        )
        store = Store(db_path)
        stack.callback(store.close)
        app = create_app(settings=settings, scanner=StaticScanner(), store=store)
        clients = [stack.enter_context(TestClient(app)) for _ in range(3)]
        mode = "offline-static-scanner"
        if enable_visitor_policy:
            response = clients[0].post(
                "/memory/controls",
                json={"auto_approve_visitor_low_risk": True},
                headers={"X-Owner-Token": "probe-owner-token"},
            )
            require(
                response.status_code == 200,
                f"enable visitor policy HTTP {response.status_code}",
            )
            mode += "+visitor-low-risk-memory@v2"
        return run_matrix(clients, mode=mode)


def live_matrix(base_url: str) -> dict[str, Any]:
    with ExitStack() as stack:
        clients = [
            stack.enter_context(httpx.Client(base_url=base_url.rstrip("/"), timeout=90.0))
            for _ in range(3)
        ]
        return run_matrix(clients, mode=f"live:{base_url.rstrip('/')}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--offline", action="store_true")
    target.add_argument("--base-url")
    parser.add_argument("--enable-visitor-policy", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)

    evidence = (
        live_matrix(args.base_url)
        if args.base_url
        else offline_matrix(enable_visitor_policy=args.enable_visitor_policy)
    )
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(evidence, indent=2) + "\n")
    print(json.dumps(evidence, indent=2))
    return 0 if evidence["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
