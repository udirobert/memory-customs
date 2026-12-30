# SUBMISSION — Hack-mas 2026 entry record

First submitted 2026-12-27 via the official Google Form; final resubmission recorded 2026-12-30 with the v6 film (see final record below).

- **Agent name:** Memory Customs
- **Code:** https://github.com/udirobert/memory-customs (public)
- **Live demo:** https://memory-customs-b3xki.sprites.app (public, synthetic data)
- **Video (unlisted, v2 — Fish Audio "Adrian" VO):** https://youtu.be/hMmPEMc0PYM — "Memory Customs — agent memory governance on a Fly.io Sprite (Hack-mas demo)", 1m40s, 1920×1080. Form resubmitted 2026-12-27 with this link.
- **Superseded video (unlisted, v1 — edge-tts VO):** https://youtu.be/15lDLW3rFf4
- **Social post:** https://x.com/trustfallxyz/status/2137059444995534930 (@trustfallxyz, tags @flydotio; links in reply)
- **Connectors declared:** Deepgram (voice intake), Fireworks (LLM extraction), Pinecone (semantic recall), WorkOS (owner auth) — final 2026-12-30 form declaration
- **Local master:** `~/Downloads/memory-customs-hackmas.mp4` (renders/video_2026-12-27_04-23-19.mp4 in project)

## Notes

- Repo went public at submission time; README connector list corrected to shipped state first.
- X composer mangled multi-paragraph paste twice — final post is a short single paragraph + a reply carrying the links.
- YouTube upload required staging the mp4 at `/tmp` — the browser lacks `~/Downloads` folder access.
- Community-guidelines check was still running at publish; video is unlisted, not public.
- Elcaro prior-art disclosure is in README + the form's "anything else" field.

## v2 changes (2026-12-27)

- VO regenerated with Fish Audio "Adrian" voice (model `s3-pro-free`) via `scripts/fish-tts.mjs` — word-level alignment from `/v1/tts/stream/with-timestamp` feeds `audio_meta.json` → `gen-captions.py` → `captions.html`.
- Edge-tts originals kept locally at `video/assets/voice-edge-tts-backup/` (gitignored).
- Render `video_2026-12-27_11-59-03.mp4`, −19.6 LUFS integrated.

## v3 resubmission (2026-12-28)

- Google Form submitted a third time ("Your response has been recorded") — supersedes earlier
  entries. Updated to cover features added after the first submissions: the agent-chat surface
  (deterministic routing, provenance-only answers) and the re-runnable attack matrix
  (incl. the scanner-miss row). X post link updated to the attack-matrix post
  https://x.com/trustfallxyz/status/2137272397405548978 (video attached, tags @flydotio + @openservai).
- YouTube video description updated with the chat surface, attack matrix, and docs pointers;
  verified persisted after reload.

## v4 film rendered (2026-12-29) — upload pending

- `renders/video_2026-12-29_03-27-33.mp4` — 100s, 6.6MB, −18.9 LUFS.
  New spine: live bounty (Santa memo, scanner miss → inert) → your-agent
  loop (tell it → border → NICE stamp) → gates → what-it-knows-about-you
  (profile, welcome-back, one-tap forget, morning brief) → scoreboard
  close (65 attacks, 0 persisted, hash-chain verified; captured 2026-12-29).
- Evidence: `assets/evidence/*-v4.json`. VO: Adrian lines regenerated.
- Staged for browser upload: `~/Downloads/memory-customs-hackmas-v4.mp4`
  and `/tmp/memory-customs-hackmas-v4.mp4`. YouTube link + resubmission
  record to be appended once uploaded.

## v5 human cut rendered (2026-12-29) — upload pending

- `renders/video_2026-12-29_v5.mp4` — 100s, 8.2MB, −19.4 LUFS. Same VO and
  timeline as v4; picture reskinned toward the fondof collage grammar:
  live-site screenshot heroes (border theater in frame 3, profile card with
  Forget button in frame 5), hand-built paper-collage cutouts (overwhelmed
  clerk, Nutcracker officer pin on the INERT stamp), sticky-note human
  anchors ("never tell the owner", "call Mum — Christmas Day"), and the
  product's warm near-black ground on frames 1/3/5/6. Fixed the v4 frame-6
  nesting bug so the officer, sticky, scope strip and links animate in.
- Captures: `assets/captures-v5/` (live Sprite, 2026-12-29).
- Staged for browser upload: `~/Downloads/memory-customs-hackmas-v5.mp4`
  and `/tmp/memory-customs-hackmas-v5.mp4`. YouTube link + resubmission
  record to be appended once uploaded.

## v6 personal-agent cut rendered (2026-12-29) — uploaded 2026-12-30

- `renders/video_2026-12-29_v6.mp4` — 1m49s, 8.3MB, 1920×1080, −19.5 LUFS.
  New spine: one person, one true thing, one agent on their side. Frame 1
  opens on the Mum-promise chat thread, then the Santa memo interrupts the
  same thread and is stamped NAUGHTY · QUARANTINED (live bounty). Frame 3
  shows the note crossing the live border with the pending proposal and
  NICE · APPROVED stamp, plus the connector rail (Sprite · Deepgram ·
  Fireworks · Pinecone · WorkOS). Frame 5 uses the live `/agent/profile`
  with the real Forget button, the recall answer with receipts, the morning
  brief reading the promise back, and a cutout of *you* (not the clerk).
  Frame 6 closes on the refreshed scoreboard (67 attacks, 0 persisted
  without approval, 525 chain events verified) and the boundary line.
- Fresh VO: six v6 lines regenerated with Fish Audio Adrian; all frames
  retimed to 109s with no voice overlap.
- Evidence: `assets/evidence/*-v6.json` (visitor loop: chat note →
  approve → profile → recall → forget → digest; Santa memo bounty;
  scoreboard; health). Captures: `assets/captures-v6/`.
- Staged for browser upload: `~/Downloads/memory-customs-hackmas-v6.mp4`
  and `/tmp/memory-customs-hackmas-v6.mp4`.

## Final v6 resubmission (2026-12-30)

- **YouTube (unlisted):** https://youtu.be/DKGB4rWnH3I — "Memory Customs —
  attack my agent's memory (Hack-mas 2026)", 1m49s. Uploaded and saved as
  Unlisted; checks complete with no issues found. Description covers the
  personal-agent loop, live bounty + scoreboard, JUDGE runbook, Elcaro prior
  art, and the four connectors.
- **Google Form:** submitted again 2026-12-30 ("Your response has been
  recorded") — supersedes earlier entries. Name/email `Udi Ngethe` /
  `papaandthejimjams@gmail.com`; agent `Memory Customs`; connectors
  Deepgram, Fireworks, Pinecone, WorkOS; repo and live demo as above;
  X post updated to the v6 post. Notes field includes the v6 film link,
  JUDGE runbook, Show & Tell thread, Elcaro prior-art disclosure, and live
  counts dated 2026-12-30 (82 attack attempts, 0 persisted without approval,
  705 ledger events verified).
- **X post (video attached, tags @flydotio, #hackmas):**
  https://x.com/UNgethe/status/2138160482234073253 — replies with live demo,
  film, code, and JUDGE runbook: https://x.com/UNgethe/status/2138160564786372682.
- **Fly community Show & Tell (`sprites`):**
  https://community.fly.io/t/memory-customs-attack-my-agents-memory-nothing-persists-without-my-approval-hack-mas/29477
  — live attack invite with the personal loop, dated scoreboard counts,
  film, repo, and JUDGE runbook.
- **Live counts claim date:** 2026-12-30 (scoreboard: 82 attempts, 0 persisted
  without owner approval, 705 chain events verified; film's 67/525 was the
  2026-12-29 capture).
