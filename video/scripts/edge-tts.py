#!/usr/bin/env python3
"""edge-tts narration for memory-customs — parses SCRIPT.md frames."""
import asyncio
import re
import sys
from pathlib import Path

import edge_tts

ROOT = Path(__file__).resolve().parent.parent
VOICE = sys.argv[1] if len(sys.argv) > 1 else "en-US-ChristopherNeural"
RATE = sys.argv[2] if len(sys.argv) > 2 else "+0%"

text = (ROOT / "SCRIPT.md").read_text()
frames = []
cur = None
for line in text.splitlines():
    m = re.match(r"^#{2,3}\s+.*?\(frame\s+(\d+)\)", line, re.I)
    if m:
        cur = {"frame": int(m.group(1)), "text": ""}
        frames.append(cur)
        continue
    if cur and re.match(r"^\s{4,}", line) and not line.lstrip().startswith("*"):
        cur["text"] += (" " if cur["text"] else "") + line.strip()

async def main():
    out = ROOT / "assets" / "voice"
    out.mkdir(parents=True, exist_ok=True)
    for f in frames:
        if not f["text"].strip():
            continue
        fn = out / f"{f['frame']:02d}.mp3"
        comm = edge_tts.Communicate(f["text"], VOICE, rate=RATE)
        await comm.save(str(fn))
        print(fn.name, len(f["text"]), "chars")

asyncio.run(main())
