#!/usr/bin/env node
/**
 * Builds caption_groups.json + compositions/captions.html from audio_meta.json
 * (word-level ElevenLabs alignments) and timeline.json (absolute frame starts).
 * Deterministic: no network, no clock.
 */
import { readFile, writeFile } from "node:fs/promises";
import { join, resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const PROJECT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const MAX_WORDS = 7;

const meta = JSON.parse(await readFile(join(PROJECT, "audio_meta.json"), "utf8"));
const timeline = JSON.parse(await readFile(join(PROJECT, "timeline.json"), "utf8"));

const byVoice = new Map(meta.voices.map((v) => [v.id, v]));
const groups = [];

for (const [i, frame] of timeline.frames.entries()) {
  const voice = byVoice.get(frame.voice);
  if (!voice) throw new Error(`no voice for frame ${frame.id}`);
  let bucket = [];
  const flush = () => {
    if (!bucket.length) return;
    groups.push({
      id: `caption-group-${groups.length}`,
      frame: i + 1,
      start: Number(bucket[0].start.toFixed(3)),
      end: Number(bucket[bucket.length - 1].end.toFixed(3)),
      text: bucket.map((w) => w.text).join(" "),
      words: bucket,
    });
    bucket = [];
  };
  for (const w of voice.words) {
    const start = Number((frame.start + w.start).toFixed(3));
    const end = Number((frame.start + w.end).toFixed(3));
    bucket.push({
      id: `caption-word-${groups.length}-${bucket.length}`,
      text: w.text,
      start,
      end,
    });
    if (/[.!?]$/.test(w.text) || bucket.length >= MAX_WORDS) flush();
  }
  flush();
}

await writeFile(
  join(PROJECT, "caption_groups.json"),
  JSON.stringify({ groups, total: timeline.total }, null, 2) + "\n",
);

const esc = (s) =>
  s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

const capHtml = groups
  .map(
    (g) =>
      `  <div class="cap" id="${g.id}">${g.words
        .map((w) => `<span class="w" id="${w.id}">${esc(w.text)} </span>`)
        .join("")}</div>`,
  )
  .join("\n");

const out = `<!doctype html>
<html>
<head><meta charset="UTF-8" /></head>
<body>
<template>
<style>
  #root{position:absolute;inset:0;overflow:hidden;pointer-events:none}
  .cap{position:absolute;left:50%;bottom:64px;transform:translateX(-50%);display:none;
    background:rgba(0,0,0,.78);border-radius:12px;padding:14px 26px;
    font-family:"JetBrains Mono",monospace;font-size:26px;font-weight:600;
    color:rgba(255,255,255,.82);white-space:nowrap;letter-spacing:.01em}
  .w{transition:none}
</style>
<div id="root" data-composition-id="captions" data-width="1920" data-height="1080">
${capHtml}
</div>
<script>
  window.__timelines = window.__timelines || {};
  const DATA = ${JSON.stringify(groups)};
  const tl = gsap.timeline({ paused: true });
  DATA.forEach((g) => {
    const el = document.getElementById(g.id);
    if (!el) return;
    tl.set(el, { display: "block" }, g.start);
    g.words.forEach((w) => {
      const span = document.getElementById(w.id);
      if (span) tl.set(span, { color: "#ffffff" }, w.start);
    });
    tl.set(el, { display: "none" }, g.end);
  });
  window.__timelines["captions"] = tl;
</script>
</template>
</body>
</html>
`;

await writeFile(join(PROJECT, "compositions", "captions.html"), out);
console.log(`captions: ${groups.length} groups, last ends ${groups.at(-1).end}s`);
