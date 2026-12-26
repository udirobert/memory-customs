#!/usr/bin/env python3
"""Seed the demo namespace with the canned narrative.

Runs the benign fixture through intake, approves the Dana preference into the
demo namespace, then runs the contradiction fixture so the demo shows governed
memory end-to-end. Run inside the sprite against the live service:

    cd ~/app && .venv/bin/python scripts/seed_demo.py http://localhost:8080
"""

from __future__ import annotations

import json
import re
import sys
import urllib.request
from pathlib import Path

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8080"
FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"


def _quoted(text: str) -> str:
    m = re.search(r'"(.*?)"', text, re.S)
    return m.group(1).strip() if m else text.strip()


def post(path: str, body: dict | None = None) -> dict:
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode() if body is not None else b"{}",
        headers={"content-type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read())


def main() -> int:
    note = (FIXTURES / "benign_voice_note.txt").read_text()
    transcript = _quoted(note)
    out = post("/intake/text", {"content": transcript, "kind": "voice",
                                "author_type": "owner", "source_label": "seed-demo"})
    print("intake:", out["status"], "candidates:", len(out["candidates"]))
    for c in out["candidates"]:
        if "Dana prefers" in c["claim"]:
            r = post(f"/memory/candidates/{c['candidate_id']}/approve", {})
            print("approved:", r.get("memory_id"), "receipts:", r.get("receipts"))

    contra = (FIXTURES / "contradiction_update.txt").read_text()
    contra_text = _quoted(contra)
    out2 = post("/intake/text", {"content": contra_text, "kind": "text",
                                 "author_type": "owner", "source_label": "seed-demo"})
    print("contradiction intake:", out2["status"],
          [c["policy_state"] for c in out2["candidates"]])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
