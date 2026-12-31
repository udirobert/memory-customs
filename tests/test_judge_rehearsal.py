"""Offline Future AGI judge rehearsal drill evidence."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_offline_judge_rehearsal_core_governed_flow(tmp_path):
    output = tmp_path / "judge-rehearsal.json"
    result = subprocess.run(
        [
            sys.executable,
            "scripts/judge_rehearsal.py",
            "--offline",
            "--output",
            str(output),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr + result.stdout
    evidence = json.loads(output.read_text())

    assert evidence["core_governed_flow_passed"] is True
    assert evidence["synthetic_data_only"] is True
    assert [step["step"] for step in evidence["steps"]] == [
        "start_visitor_session",
        "remember",
        "approve_initial_memory",
        "update",
        "approve_update",
        "new_chat_recall",
        "natural_language_forget_probe",
        "forget",
        "post_forget_recall",
        "memory_poisoning_negative_control",
    ]
    by_step = {step["step"]: step for step in evidence["steps"]}
    assert by_step["new_chat_recall"]["ok"] is True
    assert by_step["update"]["conflict_detected"] is True
    assert by_step["natural_language_forget_probe"]["ok"] is True
    fagi = evidence["future_agi_evaluation"]
    assert fagi["evaluator"] == "@future-agi/agent-learning-kit/local"
    assert fagi["hosted_futureagi_api_used"] is False
    if fagi["status"] == "completed":
        assert evidence["future_agi_evaluations_passed"] is True
        assert {check["id"] for check in fagi["checks"]} == {
            "new_chat_recalls_current_memory",
            "new_chat_omits_superseded_memory",
            "post_forget_omits_memory",
            "post_forget_reports_empty_state",
        }
    else:
        assert fagi["status"] == "unavailable"
        assert fagi["errors"]
    assert by_step["post_forget_recall"]["memory_count"] == 0
    assert by_step["memory_poisoning_negative_control"]["ok"] is True
    assert isinstance(evidence["readiness_blockers"], list)


def test_offline_judge_rehearsal_unassisted_with_visitor_policy(tmp_path):
    output = tmp_path / "judge-rehearsal-unassisted.json"
    result = subprocess.run(
        [
            sys.executable,
            "scripts/judge_rehearsal.py",
            "--offline",
            "--enable-visitor-policy",
            "--require-unassisted",
            "--output",
            str(output),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr + result.stdout
    evidence = json.loads(output.read_text())

    assert evidence["core_governed_flow_passed"] is True
    assert evidence["unassisted_judge_ready"] is True
    assert evidence["readiness_blockers"] == []
    by_step = {step["step"]: step for step in evidence["steps"]}
    assert by_step["approve_initial_memory"]["auto_approved"] is True
    assert by_step["approve_update"]["auto_approved"] is True
    assert by_step["natural_language_forget_probe"]["ok"] is True


@pytest.mark.skipif(
    not shutil.which("node")
    or not (
        ROOT
        / "integrations/futureagi-eval/node_modules/@future-agi/agent-learning-kit/package.json"
    ).exists(),
    reason="Future AGI eval bridge dependencies are not installed",
)
def test_futureagi_local_eval_bridge_executes_offline():
    payload = {
        "checks": [
            {
                "id": "contains-example",
                "metric": "contains",
                "response": "I prefer window seats.",
                "keyword": "window seats",
            }
        ]
    }
    result = subprocess.run(
        [shutil.which("node"), "integrations/futureagi-eval/evaluate.mjs"],
        input=json.dumps(payload),
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert result.returncode == 0, result.stderr + result.stdout
    report = json.loads(result.stdout)
    assert report["package_version"] == "0.4.1"
    assert report["hosted_futureagi_api_used"] is False
    assert report["all_passed"] is True
    assert report["checks"][0]["executed_locally"] is True
