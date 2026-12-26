#!/usr/bin/env python3
"""Export a submission evidence bundle: recent events, memories, scans.

    cd ~/app && .venv/bin/python scripts/export_evidence.py http://localhost:8080 out.json
"""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8080"
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("evidence.json")


def get(path: str) -> dict:
    with urllib.request.urlopen(BASE + path, timeout=30) as resp:
        return json.loads(resp.read())


def main() -> int:
    bundle = {
        "service": "memory-customs",
        "health": get("/health"),
        "memories": get("/memory"),
        "pending": get("/memory/pending"),
        "events": get("/events?limit=200"),
    }
    OUT.write_text(json.dumps(bundle, indent=2))
    print(f"wrote {OUT} — {len(bundle['events'])} events, "
          f"{len(bundle['memories'])} memories")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
