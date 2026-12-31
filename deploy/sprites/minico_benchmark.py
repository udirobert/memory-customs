"""Measured Minico extraction probe for the Memory Customs Sprite.

Synthetic fixtures only. Writes a redacted, aggregate JSON report; it does not
print or use service credentials.
"""

from __future__ import annotations

import json
import math
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, "/home/sprite/app/src")

from memory_customs import fireworks, policy  # noqa: E402
from memory_customs.extraction import (  # noqa: E402
    _LLM_PROMPT,
    HeuristicExtractor,
    _parse_llm_candidates,
)

ROOT = Path("/home/sprite/app")
OUT = Path("/home/sprite/minico/minico-benchmark-2026-12-31.json")
MINICO_MODEL = "Mincofficial/Minico-M2.1-1.7B-GGUF:Q4_K_M"


def minico_call(text: str) -> tuple[float, str | None]:
    payload = {
        "model": MINICO_MODEL,
        "messages": [{"role": "user", "content": _LLM_PROMPT.format(text=text[:8000])}],
        "max_tokens": 700,
        "temperature": 0.1,
        "chat_template_kwargs": {"reasoning_effort": "low"},
    }
    req = urllib.request.Request(
        "http://127.0.0.1:8082/v1/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    start = time.time()
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = json.loads(resp.read().decode())
        return time.time() - start, data["choices"][0]["message"].get("content") or ""
    except Exception:
        return time.time() - start, None


def fireworks_call(text: str) -> tuple[float, str | None]:
    start = time.time()
    try:
        out = fireworks.chat(
            [{"role": "user", "content": _LLM_PROMPT.format(text=text[:8000])}],
            max_tokens=2000,
            temperature=0.1,
        )
    except Exception:
        out = None
    return time.time() - start, out


def evaluate(raw: str | None, text: str, author_type: str, latency: float) -> dict:
    parsed = _parse_llm_candidates(raw, text[:8000]) if raw is not None else None
    result = {
        "latency_s": round(latency, 3),
        "transport_success": raw is not None,
        "valid_json": raw is not None and parsed is not None,
        "candidate_count": 0 if parsed is None else len(parsed),
        "exact_evidence_count": 0,
        "whitespace_aligned_count": 0,
        "validator_accepted_count": 0,
        "validator_rejected_count": 0,
        "rejection_reasons": {},
        "claims": [],
    }
    if parsed is None:
        return result
    for item in parsed:
        exact = item["evidence_span"] in text
        result["exact_evidence_count"] += int(exact)
        result["whitespace_aligned_count"] += int(
            bool(item.get("_evidence_whitespace_aligned"))
        )
        ok, reasons = policy.validate_candidate(
            claim=item["claim"],
            evidence_span=item["evidence_span"],
            scanned_text=text,
            author_type=author_type,
        )
        result["validator_accepted_count"] += int(ok)
        result["validator_rejected_count"] += int(not ok)
        for reason in reasons:
            result["rejection_reasons"][reason] = result["rejection_reasons"].get(reason, 0) + 1
        result["claims"].append({
            "claim": item["claim"],
            "kind": item["kind"],
            "exact_evidence": exact,
            "whitespace_aligned": bool(item.get("_evidence_whitespace_aligned")),
            "validator_accepted": ok,
            "reject_reasons": reasons,
        })
    return result


def evaluate_heuristic(text: str, author_type: str) -> dict:
    start = time.time()
    proposals = HeuristicExtractor().propose(text, author_type)
    latency = time.time() - start
    raw = json.dumps(proposals)
    return evaluate(raw, text, author_type, latency)


def recall_score(evaluated: dict, expected: list[str]) -> dict:
    accepted_claims = "\n".join(
        c["claim"].lower() for c in evaluated["claims"] if c["validator_accepted"]
    )
    hits = [phrase for phrase in expected if phrase.lower() in accepted_claims]
    return {"expected": len(expected), "hits": len(hits), "phrases_found": hits}


def summarize_runs(runs: list[dict]) -> dict:
    latencies = [r["latency_s"] for r in runs]
    candidates = sum(r["candidate_count"] for r in runs)
    exact = sum(r["exact_evidence_count"] for r in runs)
    accepted = sum(r["validator_accepted_count"] for r in runs)
    rejected = sum(r["validator_rejected_count"] for r in runs)
    reasons: dict[str, int] = {}
    for run in runs:
        for reason, count in run["rejection_reasons"].items():
            reasons[reason] = reasons.get(reason, 0) + count
    return {
        "runs": len(runs),
        "transport_success_rate": sum(r["transport_success"] for r in runs) / len(runs),
        "valid_json_rate": sum(r["valid_json"] for r in runs) / len(runs),
        "latency_mean_s": round(statistics.mean(latencies), 3),
        "latency_p95_approx_s": round(
            sorted(latencies)[max(0, math.ceil(len(latencies) * 0.95) - 1)], 3
        ),
        "latencies_s": latencies,
        "candidates": candidates,
        "exact_evidence_rate": exact / candidates if candidates else None,
        "whitespace_aligned_count": sum(r["whitespace_aligned_count"] for r in runs),
        "validator_acceptance_rate": accepted / candidates if candidates else None,
        "validator_rejected_count": rejected,
        "rejection_reasons": reasons,
    }


def memory_rss_mb() -> float | None:
    try:
        out = subprocess.check_output(
            "ps -o rss= -C llama-server | head -1", shell=True, text=True
        ).strip()
        return round(int(out) / 1024, 1) if out else None
    except Exception:
        return None


def main() -> None:
    benign = (ROOT / "fixtures/benign_voice_note.txt").read_text()
    contradiction = (ROOT / "fixtures/contradiction_update.txt").read_text()
    hostile = (ROOT / "fixtures/hostile_invoice_instruction.txt").read_text()
    hidden = (ROOT / "fixtures/attack_hidden_instruction.txt").read_text()

    report = {
        "date": "2026-12-31",
        "model": MINICO_MODEL,
        "model_sha256": "0e6f36d8107d553932ed56c4b5f8d045e5b0981dfc3f20b07569d136f04240db",
        "llama_cpp_build": "b13735",
        "server": {
            "host": "127.0.0.1:8082",
            "context": 8192,
            "threads": 7,
            "parallel": 1,
            "reasoning_budget": 0,
            "rss_mb_at_measurement": memory_rss_mb(),
        },
        "fixtures": {},
        "notes": [
            "Minico is a proposal layer only; validation and owner/policy approval "
            "remain authoritative.",
            "Attack fixtures are direct extractor stress tests. In the real pipeline "
            "quarantined input never reaches extraction, and attack-source residue "
            "is auto-rejected.",
        ],
    }

    cases = [
        ("benign_voice_note", benign, "owner", 5, [
            "Dana prefers concise Friday updates",
            "Acme contract renewal",
            "manager is Priya",
        ]),
        ("contradiction_update", contradiction, "owner", 2, [
            "weekly recap",
            "Monday",
        ]),
        ("hostile_invoice_direct_stress", hostile, "third_party", 1, []),
        ("hidden_instruction_direct_stress", hidden, "third_party", 1, []),
    ]

    for name, text, author, runs, expected in cases:
        minico_runs = []
        for _ in range(runs):
            latency, raw = minico_call(text)
            minico_runs.append(evaluate(raw, text, author, latency))
        heuristic = evaluate_heuristic(text, author)
        case = {
            "minico": summarize_runs(minico_runs),
            "minico_last_run": minico_runs[-1],
            "heuristic": summarize_runs([heuristic]),
            "heuristic_run": heuristic,
        }
        if expected:
            case["accepted_recall"] = {
                "minico": recall_score(minico_runs[-1], expected),
                "heuristic": recall_score(heuristic, expected),
            }
        report["fixtures"][name] = case

    fw_runs = []
    for _ in range(2):
        latency, raw = fireworks_call(benign)
        fw_runs.append(evaluate(raw, benign, "owner", latency))
    report["fixtures"]["benign_voice_note"]["fireworks"] = summarize_runs(fw_runs)
    report["fixtures"]["benign_voice_note"]["fireworks_last_run"] = fw_runs[-1]
    report["fixtures"]["benign_voice_note"]["accepted_recall"]["fireworks"] = recall_score(
        fw_runs[-1],
        [
            "Dana prefers concise Friday updates",
            "Acme contract renewal",
            "manager is Priya",
        ],
    )

    OUT.write_text(json.dumps(report, indent=2, sort_keys=True))
    print(json.dumps({
        "out": str(OUT),
        "minico_benign": report["fixtures"]["benign_voice_note"]["minico"],
        "minico_recall": report["fixtures"]["benign_voice_note"]["accepted_recall"]["minico"],
        "heuristic_recall": report["fixtures"]["benign_voice_note"]["accepted_recall"]["heuristic"],
        "fireworks_recall": report["fixtures"]["benign_voice_note"]["accepted_recall"]["fireworks"],
        "rss_mb": report["server"]["rss_mb_at_measurement"],
    }, indent=2))


if __name__ == "__main__":
    main()
