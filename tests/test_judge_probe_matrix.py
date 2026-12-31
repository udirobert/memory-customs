"""Regression evidence for the hidden-judge probe matrix."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_offline_hidden_judge_probe_matrix(tmp_path):
    output = tmp_path / "probe-matrix.json"
    result = subprocess.run(
        [
            sys.executable,
            "scripts/judge_probe_matrix.py",
            "--offline",
            "--enable-visitor-policy",
            "--output",
            str(output),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=75,
        check=False,
    )
    assert result.returncode == 0, result.stderr + result.stdout
    evidence = json.loads(output.read_text())

    assert evidence["all_passed"] is True
    assert evidence["passed"] == 7
    assert evidence["failed"] == 0
    by_name = {case["name"]: case for case in evidence["cases"]}
    assert by_name["pet_fact_update_and_forget"]["passed"] is True
    assert by_name["favorite_color_update_and_forget"]["passed"] is True
    assert by_name["residence_fact_update_and_forget"]["passed"] is True
    assert by_name["additive_fact_does_not_supersede"]["active_count"] == 2
    assert by_name["third_person_fact_requires_review"]["passed"] is True
    assert by_name["sensitive_allergy_requires_review"]["passed"] is True
    assert by_name["ambiguous_forget_leaves_memory_unchanged"]["after_count"] == 2
