# REVIEW — memory-customs (draft 1)

**Status:** check passed (0 errors) · snapshots generated · awaiting human eyeball via Studio preview.
**Runtime:** 99.0s · 1920×1080 · 30fps · 6 scenes + captions + VO + BGM + 5 SFX hits.

## Verification performed

- `hyperframes check` — **0 lint errors, 0 layout errors, 0 motion errors, 0 audio errors.**
- Beat-sheet snapshots: all 12 beats non-black (dark scenes mean luma 16–26, paper scene 228–244 — expected palette split).
- Layout errors found and fixed in pass 1: stamp occluding scan-card header (moved to bottom-right free zone), arrow label occluded by candidate panel (labels shortened, `signature_valid` moved into intake card as a kv row), gate-2 desc overlapping `.who` (desc tightened to 20px/2 lines), digest `pre` overflowing card (16.5px/1.65).
- Contrast fixes on paper scene: struck line .38→.52 alpha, note .5→.62, ↓ arrow #DC2626→#B91C1C.
- Audio slot durations set to measured mp3 lengths; remaining `clip_media_fit` warnings are sub-0.1s SFX trims (harmless).

## Honest limitations

- **I could not visually inspect frames** — this session's model does not render images. All visual QA is numeric (check/layout/contrast/luma). The user must eyeball `review-beats.jpg` / Studio preview before render.
- `text_below_floor` warnings (14) are dense data-UI text (15–24px) inside evidence cards — intentional "real product" texture, same tradeoff as prior films' terminal/JSON cards. Not raised to 28px because it would break the control-room density the film is imitating.
- `line_unread` on the digest card (115 words / 16s) — it's a data artifact, not prose; the VO does not read it. Accepted.
- BGM is the nemesis bed looped to 99s at volume 0.12 — mood-appropriate (dark editorial) but not purpose-composed; ElevenLabs music quota is exhausted.
- VO is edge-tts `en-US-ChristopherNeural` +2% — free, consistent, but not the River voice used in arc-submission. Swap path: `ELEVENLABS_API_KEY` top-up → `scripts/elevenlabs-tts.mjs` + `audio_meta.json` regen.

## Claims ledger

See STORYBOARD.md — every verdict, hash, count, and quote traces to `assets/evidence/*.json` or the live Sprite (verified 2026-12-27).

## Weakest shot / what I'd change

- Frame 3 packs five candidate cards + three columns + ledger strip — busiest frame; if it reads crowded at phone width, drop c4/c5 to a "+2 more" row.
- Frame 4 gate highlights are color-only state changes; a check-mark draw-in on each `.num` would be the signature move if time permits.
- The duplicate "Dana prefers concise Friday updates" appears twice in the digest (real state — two approvals of the same claim). Honest, slightly awkward; could supersede one before final capture if desired.
