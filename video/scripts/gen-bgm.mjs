#!/usr/bin/env node
/**
 * ElevenLabs music_v2 — the Caribbean-submission bed.
 * Warm editorial pulse under narration; soft swell at the match; single
 * bell-chord sting on the end card. Loads ELEVENLABS_API_KEY from env or
 * the diversifi repo .env.local. Output: assets/bgm/track.mp3 (+ track.json).
 */
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { existsSync } from "node:fs";
import { join } from "node:path";

const ROOT = new URL("..", import.meta.url).pathname;
const REPO = "/Users/udingethe/Dev/products/diversifi";

const PROMPT = [
  "Restrained, warm editorial instrumental with a quiet narrative arc. Opens on a muted",
  "ticking pulse — soft mallet percussion and brushed texture, distant steel-pan warmth",
  "held far back, never caricature. Under it, warm felt piano and muted plucked strings",
  "build a gentle swell through the middle as the system clicks into place — coordination",
  "becoming groove. Ends settling on one soft bright bell chord, clean and resolved.",
  "Tactile, editorial, ledger-and-ink warmth. No vocals, no EDM synths, no big drums,",
  "nothing that competes with spoken narration. 92 bpm.",
].join(" ");

async function loadKey() {
  if (process.env.ELEVENLABS_API_KEY) return process.env.ELEVENLABS_API_KEY;
  for (const p of [join(REPO, ".env.local"), join(REPO, ".env"), join(ROOT, ".env")]) {
    if (!existsSync(p)) continue;
    const raw = await readFile(p, "utf8");
    for (const line of raw.split("\n")) {
      const t = line.trim();
      if (!t.startsWith("ELEVENLABS_API_KEY=")) continue;
      let v = t.slice("ELEVENLABS_API_KEY=".length).trim();
      if ((v.startsWith('"') && v.endsWith('"')) || (v.startsWith("'") && v.endsWith("'")))
        v = v.slice(1, -1);
      return v;
    }
  }
  return null;
}

const key = await loadKey();
if (!key) { console.error("ELEVENLABS_API_KEY missing"); process.exit(1); }

const res = await fetch("https://api.elevenlabs.io/v1/music", {
  method: "POST",
  headers: { "xi-api-key": key, "Content-Type": "application/json", Accept: "audio/mpeg" },
  body: JSON.stringify({
    prompt: PROMPT,
    music_length_ms: 90000,
    model_id: "music_v2",
    force_instrumental: true,
  }),
});
if (!res.ok) {
  console.error(`music ${res.status}: ${(await res.text()).slice(0, 600)}`);
  process.exit(1);
}
const dir = join(ROOT, "assets", "bgm");
await mkdir(dir, { recursive: true });
const buf = Buffer.from(await res.arrayBuffer());
await writeFile(join(dir, "track.mp3"), buf);
await writeFile(
  join(dir, "track.json"),
  JSON.stringify(
    {
      provider: "elevenlabs-music",
      model: "music_v2",
      duration_ms: 90000,
      force_instrumental: true,
      prompt: PROMPT,
      bytes: buf.length,
      created_at: new Date().toISOString(),
    },
    null,
    2,
  ),
);
console.log(`bgm → assets/bgm/track.mp3 (${(buf.length / 1024).toFixed(0)} KB)`);
