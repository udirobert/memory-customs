# SPEC — memory-customs

## Format

1920×1080 · 30fps · ~82s · 6 scenes · one paused GSAP timeline per composition registered on `window.__timelines`.

## Palette (from the live control room — `capture/extracted/tokens.json`)

| Token | Value | Use |
|---|---|---|
| ground | `#0D1117` | page/scene ground |
| surface | `#161B22` | cards, panels |
| ink | `#E6EDF3` | primary text |
| dim | `#8B949E` | secondary text, labels |
| line | `#30363D` | borders, rules |
| accent | `#D4A24E` | brand gold — kickers, primary actions, the scan mark |
| pending | `#D29922` | pending/amber states |
| approved | `#3FB950` | approved/safe states |
| danger | `#F85149` | quarantine, hostile content, stamps |

Paper scenes (frame 2) invert: `#F3F4F6` ground, `#111` ink — ledger/ink warmth, same as arc-submission's paper plates.

## Type

- Display: heavy sans, tight tracking (~−0.03em), sizes 64–150px for hero lines.
- Data/mono: `Menlo, "SF Mono", monospace` for JSON, hashes, endpoint paths, kickers. Uppercase kickers ~20–26px, letter-spacing .14–.2em.
- Body/labels: 26–38px, weight 400–600.

## Motion grammar

- Entrances: `power3.out`, 0.4–0.8s, translateY 20–40px or autoAlpha — never scale-from-zero on text.
- The stamp (frame 1) and gate locks (frame 4) are the only `back.out`/impact moves: scale 1.6→1 in ~0.38s with a 2px danger border, slight rotation (−6°/+4° alternating).
- Evidence highlights: background wash `rgba(212,162,78,.14)` wiping left→right over the quoted span, ~0.5s.
- Cuts between scenes: hard cut on VO phrase boundary; optional 3-frame dip to ground. No wipes, no fancy transitions.
- End card holds ≥2.5s before video end.

## Banned

Glow/bloom/neon · glassmorphism · floating particles · perpetual drift · fake UI that isn't the real control room · any number not traceable to `assets/evidence/` · avatars/robots/mascots · background music that competes with VO (bed ≤ −18dB under voice).

## Audio

- VO: River, per SCRIPT.md delivery notes. Captions locked to measured transcript (word-level), not estimates.
- BGM: ElevenLabs music bed, ~90s, restrained editorial pulse, ends on a soft resolved chord — same brief family as arc-submission.
- SFX (minimal): stamp thud on QUARANTINED; soft key tick on candidate rows; low ping on `receipts: [pinecone]`; single impact on end card.
