# REVIEW — memory-customs (draft 2)

**Status:** check passed (0 errors, 13 warnings) · snapshots generated · awaiting human eyeball via Studio preview.
**Runtime:** 99.0s · 1920×1080 · 30fps · 6 scenes + word-level captions + VO + BGM + 8 SFX hits.

## Revision 2 changes (user feedback round)

- **Music:** replaced the nemesis bed with `assets/bgm/underscore.mp3` — trimmed from the jejak judges-cut bed (`products/jejak/video/jejak-vid/assets/music-bed-23.mp3`, the dark editorial underscore scored for the sister Elcaro film), seconds 4.6–103.6, loudnorm to −17 LUFS / −7.7 dBTP, 1.2s fade-in, 5s fade-out. Played at `data-volume="0.18"` under VO. Chosen from the local library per request; HeyGen catalog (signed in) is the fallback if this doesn't land.
- **Captions:** word-level caption track rebuilt from measured edge-tts timings (`audio_meta.json` → `caption_groups.json` → `compositions/captions.html`), styled JetBrains Mono on a dark `#0D1117` chip with `#D4A24E` border, dim-gray → white word highlight, `bottom:56px`. Fixed a real bug: empty `.cap` shells were never populated — words now inject by script. Digest card marked `data-track-kind="captions"` (it functions as the closing text track) which cleared `line_unread`.
- **On-beat image arrivals (fondof-style):** three polaroid plates with `back.out` pop-ins + whoosh SFX — pending-queue capture in scene 03 at local 10.4s, audit-events capture in scene 05 at ~12.8s local, committed-memory capture in scene 06 at 5.9s local. Sources are fresh post-seed captures of the live control room (`video/capture/` → `assets/img/`). Polaroid captions marked `data-layout-ignore` (plate labels, texture).
- **Layout fixes:** scene-06 polaroid stack re-spaced (single committed-memory plate), `#links` lifted to `bottom:126px` to clear the caption pill, all caption/polaroid overlap errors resolved — 0 errors.

## Verification performed

- `hyperframes check` — **0 errors, 13 warnings** (all `text_below_floor` on dense data-UI texture, accepted per draft-1 rationale).
- Pixel-scanned snapshots at 12/41/77/80/85/89/90/92/96/98.75s: all three polaroids confirmed rendering (bright plate regions at expected coordinates), caption pill confirmed active through 95s, links row clear of caption zone.
- Audio: underscore.mp3 measured 99.03s, −17.0 LUFS integrated, −7.7 dBFS peak — sits under VO at 0.18.

## Honest limitations

- **I still cannot see the frames** — visual QA remains numeric + your eyeball. The polaroid timing/positions are verified by pixel scans, not by taste.
- Music choice is reasoned, not auditioned: `music-bed-23` is the same-family bed from the jejak judges cut, but I can't hear it. If it reads too ambient, alternates in the library: `products/vertiqal/demo-video/music-bed.mp3` (115s, −15.8 LUFS, cinematic documentary pulse) or `products/lenitnes/x402-hedera-demo/assets/bgm.mp3` (135s, −13.5 LUFS).
- VO remains edge-tts ChristopherNeural — swap path unchanged if ElevenLabs is topped up.
- `text_below_floor` warnings (13 groups) unchanged — intentional control-room density.

## Claims ledger

See STORYBOARD.md — every verdict, hash, count, and quote traces to `assets/evidence/*.json` or the live Sprite (verified 2026-12-27).

## Weakest shot / what I'd change

- Frame 3 remains the busiest frame (5 candidate cards + 3 columns + ledger strip + polaroid).
- Scene-05 polaroid lands at ~12.8s local with only ~3.7s on screen — a quick button before the cut; if it feels rushed, move it to ~10s.
- The duplicate "Dana prefers concise Friday updates" in the digest is real state (two approvals of the same claim) — honest, slightly awkward.
