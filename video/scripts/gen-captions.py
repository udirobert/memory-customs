#!/usr/bin/env python3
"""caption_groups.json + compositions/captions.html from audio_meta.json + scene starts."""
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAX_WORDS = 7
SCENES = [(0.0, 15.0), (15.0, 15.0), (30.0, 17.5), (47.5, 18.5), (66.0, 16.5), (82.5, 16.5)]
TOTAL = SCENES[-1][0] + SCENES[-1][1]

meta = json.loads((ROOT / "audio_meta.json").read_text())
by_frame = {v["frame"]: v for v in meta["voices"]}
groups = []
for i, (start, _dur) in enumerate(SCENES):
    voice = by_frame.get(i + 1)
    if not voice:
        continue
    bucket = []
    frame_no = i + 1

    def flush(frame=frame_no, bucket=bucket):
        if not bucket:
            return
        groups.append({
            "id": f"caption-group-{len(groups)}",
            "frame": frame,
            "start": round(bucket[0]["start"], 3),
            "end": round(bucket[-1]["end"], 3),
            "text": " ".join(w["text"] for w in bucket),
            "words": list(bucket),
        })
        bucket.clear()
    for w in voice["words"]:
        ws = round(start + w["start"], 3)
        we = round(start + w["end"], 3)
        bucket.append({
            "id": f"caption-word-{len(groups)}-{len(bucket)}",
            "text": w["text"],
            "start": ws,
            "end": we,
        })
        if w["text"].rstrip().endswith((".", "!", "?")) or len(bucket) >= MAX_WORDS:
            flush()
    flush()

(ROOT / "caption_groups.json").write_text(
    json.dumps({"groups": groups, "total": TOTAL}, indent=2) + "\n"
)

esc = html.escape
groups_html = "\n".join(
    f'  <div class="cap" id="{g["id"]}">'
    + "".join(
        f'<span class="w" id="{w["id"]}">{esc(w["text"])} </span>'
        for w in g["words"]
    )
    + "</div>"
    for g in groups
)
DATA = json.dumps(groups, separators=(",", ":"))
out = f'''<!doctype html>
<html>
<head><meta charset="UTF-8" /></head>
<body>
<template>
<style>
  #root{{position:absolute;inset:0;overflow:hidden;pointer-events:none}}
  .cap{{position:absolute;left:50%;bottom:56px;transform:translateX(-50%);display:none;
    background:rgba(13,17,23,.82);border:1px solid rgba(212,162,78,.25);border-radius:12px;
    padding:13px 26px;font-family:"JetBrains Mono",monospace;font-size:25px;font-weight:600;
    color:rgba(230,237,243,.85);white-space:nowrap;letter-spacing:.01em}}
  .w{{color:rgba(139,148,158,.55)}}
</style>
<div id="root" data-composition-id="captions" data-width="1920" data-height="1080">
{groups_html}
</div>
<script>
  window.__timelines = window.__timelines || {{}};
  const DATA = {DATA};
  const tl = gsap.timeline({{ paused: true }});
  DATA.forEach((g) => {{
    const el = document.getElementById(g.id);
    if (!el) return;
    tl.set(el, {{ display: "block" }}, g.start);
    g.words.forEach((w) => {{
      const span = document.getElementById(w.id);
      if (span) tl.set(span, {{ color: "#E6EDF3" }}, w.start);
    }});
    tl.set(el, {{ display: "none" }}, g.end + 0.12);
  }});
  window.__timelines["captions"] = tl;
</script>
</template>
</body>
</html>
'''
(ROOT / "compositions" / "captions.html").write_text(out)
print(f"{len(groups)} caption groups, total {TOTAL}s")
