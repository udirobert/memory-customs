#!/usr/bin/env node
// Fish Audio (Adrian voice) narration for memory-customs — parses SCRIPT.md frames,
// writes assets/voice/NN.mp3 + assets/voice/NN.timing.json per frame.
// Key is read from FISH_AUDIO_API_KEY env or ../ligis env file; never printed.
import fs from 'node:fs';
import path from 'node:path';

const ROOT = path.resolve(import.meta.dirname, '..');
const ADRIAN = 'bf322df2096a46f18c579d0baa36f41d';
const ENV_FILE = '/Users/udingethe/Dev/products/ligis/.env.d/fish-audio.env';

function loadEnv(file) {
  if (!fs.existsSync(file)) return;
  for (const line of fs.readFileSync(file, 'utf8').split(/\r?\n/)) {
    const m = line.match(/^([A-Z0-9_]+)=(.*)$/);
    if (m && process.env[m[1]] === undefined) process.env[m[1]] = m[2];
  }
}
loadEnv(ENV_FILE);
const apiKey = process.env.FISH_AUDIO_API_KEY;
if (!apiKey) { console.error('FISH_AUDIO_API_KEY missing'); process.exit(2); }

// parse SCRIPT.md frames (same rules as scripts/edge-tts.py)
const script = fs.readFileSync(path.join(ROOT, 'SCRIPT.md'), 'utf8');
const frames = [];
let cur = null;
for (const line of script.split('\n')) {
  const m = line.match(/^#{2,3}\s+.*?\(frame\s+(\d+)\)/i);
  if (m) { cur = { frame: parseInt(m[1], 10), text: '' }; frames.push(cur); continue; }
  if (cur && /^\s{4,}/.test(line) && !line.trimStart().startsWith('*')) {
    cur.text += (cur.text ? ' ' : '') + line.trim();
  }
}

async function tts(text, outBase) {
  const res = await fetch('https://api.fish.audio/v1/tts/stream/with-timestamp', {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${apiKey}`,
      'Content-Type': 'application/json',
      model: process.env.FISH_AUDIO_MODEL || 's3-pro-free',
    },
    body: JSON.stringify({ text, reference_id: ADRIAN, format: 'mp3', latency: 'balanced' }),
  });
  if (!res.ok) throw new Error(`TTS ${res.status}: ${(await res.text()).slice(0, 200)}`);
  const audioChunks = [];
  const align = new Map();
  const dec = new TextDecoder();
  let buf = '';
  const handle = (ev) => {
    if (ev.audio_base64) audioChunks.push(Buffer.from(ev.audio_base64, 'base64'));
    if (ev.alignment) align.set(ev.chunk_seq, { offset: ev.chunk_audio_offset_sec, alignment: ev.alignment });
  };
  for await (const chunk of res.body) {
    buf += dec.decode(chunk, { stream: true });
    const evs = buf.split('\n\n');
    buf = evs.pop() ?? '';
    for (const e of evs) {
      const dl = e.split('\n').find(l => l.startsWith('data: '));
      if (dl) { try { handle(JSON.parse(dl.slice(6))); } catch {} }
    }
  }
  if (buf.trim()) {
    const dl = buf.split('\n').find(l => l.startsWith('data: '));
    if (dl) { try { handle(JSON.parse(dl.slice(6))); } catch {} }
  }
  fs.writeFileSync(outBase + '.mp3', Buffer.concat(audioChunks));
  const words = [];
  for (const [, item] of [...align.entries()].sort((a, b) => a[0] - b[0])) {
    for (const seg of item.alignment.segments) {
      words.push({ text: seg.text, start: seg.start + item.offset, end: seg.end + item.offset });
    }
  }
  fs.writeFileSync(outBase + '.timing.json', JSON.stringify({ words }, null, 1));
  return words.length;
}

const outDir = path.join(ROOT, 'assets', 'voice');
fs.mkdirSync(outDir, { recursive: true });
for (const f of frames) {
  if (!f.text.trim()) continue;
  const base = path.join(outDir, String(f.frame).padStart(2, '0'));
  const n = await tts(f.text, base);
  console.log(`${path.basename(base)}.mp3  ${f.text.length} chars  ${n} segments`);
  await new Promise(r => setTimeout(r, 800));
}
