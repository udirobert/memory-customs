#!/usr/bin/env python3
"""edge-tts narration + word-boundary timings -> assets/voice/NN.mp3 + audio_meta.json"""
import asyncio
import json
import re
from pathlib import Path

import edge_tts

ROOT = Path(__file__).resolve().parent.parent
VOICE = "en-US-ChristopherNeural"
RATE = "+2%"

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

async def gen(f):
    out = ROOT / "assets" / "voice"
    fn = out / f"{f['frame']:02d}.mp3"
    comm = edge_tts.Communicate(f["text"], VOICE, rate=RATE, boundary="WordBoundary")
    audio = bytearray()
    words = []
    async for chunk in comm.stream():
        if chunk["type"] == "audio":
            audio.extend(chunk["data"])
        elif chunk["type"] == "WordBoundary":
            words.append({
                "text": chunk["text"],
                "start": chunk["offset"] / 10_000_000,
                "end": (chunk["offset"] + chunk["duration"]) / 10_000_000,
            })
    fn.write_bytes(bytes(audio))
    return {"id": f"voice-{f['frame']:02d}", "frame": f["frame"], "file": fn.name, "words": words}

async def main():
    (ROOT / "assets" / "voice").mkdir(parents=True, exist_ok=True)
    voices = [await gen(f) for f in frames if f["text"].strip()]
    meta = {"provider": "edge-tts", "voice": VOICE, "rate": RATE, "voices": voices}
    (ROOT / "audio_meta.json").write_text(json.dumps(meta, indent=2))
    for v in voices:
        print(v["file"], len(v["words"]), "words")

asyncio.run(main())
