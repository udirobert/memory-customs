# Hackathon log

- **Project:** Memory Customs
- **Event:** Build Break, Week 3
- **What it does:** Gives AI agents a governed long-term memory border: scan-first intake, exact evidence, deterministic policy, explicit owner/delegated-policy approval, receipts, recall provenance, attack drills, and a redacted realtime public audit projection.
- **Live app:** https://memory-customs-b3xki.sprites.app
- **Repo:** https://github.com/udirobert/memory-customs
- **Frontend:** FastAPI/Jinja HTML with vanilla JavaScript progressive enhancement
- **Convex deployment:** https://dynamic-aardvark-310.eu-west-1.convex.cloud
- **Components:** none
- **Partner stack:** convex, workos
- **Convex features:** schema, indexes, realtime queries, internal mutations, HTTP actions, authenticated deployment-env ingestion
- **Auth:** WorkOS AuthKit for owner sign-in; scoped agent keys and memory passports for machine access
- **AI models:** pinned open-weight Minico M2.1 extraction lane inside the hosted Sprite; optional Fireworks DeepSeek proposal lane; deterministic heuristic fallback. Models propose candidates only and never write memory directly.
- **Started:** 2026-12-26T20:31:40Z first repository commit
- **Last updated:** 2026-12-31T21:03:19Z

## Build-window disclosure

Memory Customs was started on 2026-12-26, inside the Build Break eligibility
window. Its first commit message mentions the separate Fly.io Hack-mas window;
that does not predate Build Break. The governed-memory implementation, live
Sprite deployment, partner integrations, tests, UI, attack drills, and the
Week 3 Convex projection were all built after 2026-12-26. Synthetic demo data
only is used in the public deployment.

## Partner evidence

### Convex

Convex is an additive derived projection, not a replacement memory store.
SQLite remains the canonical memory/event ledger. A service-side follower reads
canonical ledger rows after commit, rebuilds a small public projection field by
field, and posts it to an authenticated Convex HTTP action. Public Convex
queries power the control-room realtime audit panel.

The projection is intentionally narrow:

- public scopes: synthetic `demo` and attack-drill `lab` namespaces only;
- exported facts: event/type ids, namespace class, outcome summaries, canonical
  event hashes, previous hashes, safe-payload hashes, counters, risk scores,
  timestamps, and exporter status;
- never exported: raw input, claims, evidence spans, owner memory, visitor
  memory, quarantined text, unapproved drafts, credentials, or caller-controlled
  rejection text;
- failure isolation: Convex export failure never blocks or votes on canonical
  memory decisions;
- idempotence: canonical event ids are unique projection keys; retries are
  duplicates and conflicting retries are counted rather than rewritten.

Production evidence on 2026-12-31:

- production browser URL: `https://dynamic-aardvark-310.eu-west-1.convex.cloud`;
- production HTTP-action base: `https://dynamic-aardvark-310.eu-west-1.convex.site`;
- ingest path: `/memory-customs/projection`;
- unauthenticated ingest returned 401 during deployment verification;
- `/health` reported `convex_projection.enabled: true`, a cursor, last-success
  timestamp, bounded error field, and public scopes without exposing the secret;
- a live canned attack drill returned `status: quarantined` for input
  `inp_79502991d70b41c8` and appeared in Convex as source row 1265,
  `input.quarantined`, summary `input quarantined before model exposure`;
- the same open browser document updated without reload: status `live via
  Convex · ledger row 1265 · 168 events projected`, scoreboard `attacks 89`,
  `quarantined 65`, `persisted without authority 0`, `chain verified`;
- a 100-row projection audit found no raw-content keys, no attack-fixture text
  pattern hits, no strings over 240 characters, and no non-public namespace
  rows.

Relevant implementation: `convex/schema.ts`, `convex/projection.ts`,
`convex/http.ts`, `src/memory_customs/convex_projection.py`,
`src/memory_customs/static/convex_live.js`, and the live-audit section of
`src/memory_customs/templates/control_room.html`.

### WorkOS

WorkOS AuthKit gates owner sign-in. `/auth/login` starts the hosted AuthKit
flow, `/auth/callback` exchanges the code, the owner email allowlist is
enforced server-side, and owner sessions are stored as hashes with expiry.
Public visitors never receive owner authority. `/health` reports WorkOS
configuration/availability as part of the live connector evidence. The live
flow was verified end-to-end on 2026-12-27 and is covered by offline tests in
`tests/test_workos.py`.

WorkOS is not used as a decorative login wall around the whole demo: visitors
can use isolated synthetic visitor/demo lanes without an account, while WorkOS
protects the owner namespace and owner-only controls.

## Log

### 2026-12-26 — canonical governed-memory runtime

Built the first FastAPI runtime inside the eligible window: scan-first intake,
quarantine before model exposure, candidate extraction as proposal-only,
exact-evidence validation, deterministic policy, owner approval, SQLite
canonical ledger, memory receipts, and the first control-room UI.

### 2026-12-27 — live connectors, owner auth, and attack matrix

Verified Pinecone, Deepgram, and Fireworks connector round-trips. Added WorkOS
AuthKit owner sign-in and verify-live evidence. Added the personal-agent chat
surface and live attack matrix showing that scanning is one layer while
governance remains the write boundary.

### 2026-12-28 — control-room product pass

Rebuilt the control room around a progressive-disclosure border-crossing
metaphor: owner queue, receipt ledger, public evaluator evidence, memory
profile, recall, guardrails, and attack lab. Made the demo understandable
without requiring owner credentials.

### 2026-12-29 — public bounty and tamper-evident scoreboard

Added the live attack bounty, lab namespace, hash-chained public scoreboard,
visitor agent/profile behavior, scoped agent access, and memory-passport work.
The important public invariant became explicit: memories persisted outside
approved authority remains zero.

### 2026-12-30 — recall and delegated-policy tightening

Rebuilt the landing around a memory manifest, fixed recall answers, added
narrow delegated visitor rehearsal controls, and preserved the default owner
approval boundary. Delegated lanes are explicit opt-ins and name the policy
actor on receipts.

### 2026-12-31 — additive Future AGI evidence lanes

Added local/offline Agent Learning Kit rehearsal evaluation and an optional
open-source Omega Memory approved-memory mirror. Both are derived lanes;
neither weakens scan, policy, approval, or SQLite canonical authority. Live
artifacts recorded 10/10 rehearsal steps, 7/7 hidden-judge style probes, and
11/11 Omega mirror verification steps.

### 2026-12-31 — Build Break Convex projection

Added the Week 3 Convex integration as a transparency feed rather than a
memory migration. The Convex backend now has authenticated ingestion,
idempotent projection events, public scoreboard/status queries, indexes, and a
small redacted schema. The FastAPI service runs a bounded follower that reads
canonical ledger rows after commit and fails without blocking memory writes.
The control room progressively enhances into a live public audit panel when
`MC_CONVEX_PUBLIC_URL` is configured; without it, the server-rendered ledger
remains the complete fallback.

The same change reduced ambient attack-text exposure in the initial HTML:
hostile drill samples are now fetched only after explicit user action, while
the drill itself still runs through the real scan/policy pipeline.

Production verification captured a live drill projection, realtime browser
update without reload, redaction audit, authenticated ingestion boundary, and
health evidence as described above.

### 2026-12-31 — Build Break short film

Created a 48-second HyperFrames film for the Week 3 demo-video field. The film
uses real product captures rather than mockups and centers on the live attack
drill: hostile input is quarantined, while the already-open browser document
updates through the redacted Convex projection without reload. The film also
states the canonical/derived boundary: SQLite remains authoritative and Convex
receives only redacted public demo/lab governance facts.

Render verification: 1920x1080 H.264 at 30 fps with stereo AAC, exactly 48.0
seconds, measured integrated loudness -21.4 LUFS, true peak -5.1 dB, no
clipping, and no detected silence windows. HyperFrames validation passed with
zero lint, runtime, layout, motion, contrast, craft, and audio findings. The
unlisted YouTube link is `https://www.youtube.com/watch?v=onaZ_FJAThc`.

## Verification commands

```bash
uv run pytest -q          # 184 passed on 2026-12-31
uv run ruff check
npm ci
npm run convex:typecheck
```

Operational verification is documented in `docs/OPERATIONS.md` and live
measurement evidence is in `docs/VERIFICATION.md`. The reviewer runbook is
`JUDGE.md`.

## Submission record

The Week 3 form accepts an 80-character app name, a 280-character one-line
summary, live/repo URLs, one wide image under 5 MB, an optional demo video,
partner checkboxes, optional social links, and an optional teammate.

**Status:** submitted on 2026-12-31; the Build Break form reports `in review`
and “Saved. It shows in the gallery after review.”

| Field | Prepared value |
| --- | --- |
| App name | `Memory Customs` |
| One-line summary | `Memory Customs gives agents memory that asks first: scan-first intake, exact evidence, owner receipts, WorkOS owner auth, and a Convex realtime public audit projection. The live attack bounty still shows zero memory persisted without approved authority.` (253 chars) |
| Live URL | `https://memory-customs-b3xki.sprites.app` |
| Public GitHub repo | `https://github.com/udirobert/memory-customs` |
| App image | `docs/images/buildbreak-week3-submit.jpg` — 1440×900 JPEG, 162 KiB, SHA-256 `e25118b501d19d5ddaab85bdc0e58a1ccd34cac71553b7786a45a5abc3127599`; captures the live attack lab and Convex projection panel. Alternate first-viewport hero: `docs/images/buildbreak-week3-hero.jpg`. |
| Demo video | `https://www.youtube.com/watch?v=onaZ_FJAThc` — 48-second unlisted YouTube film, centered on the real live Convex projection drill. |
| Partner checkboxes | `Convex` (already checked) + `WorkOS` |
| X handle | `trustfallxyz` |
| LinkedIn | blank |
| Teammate | none |

**Demo path:** open `/`, open the Security lab, run the canned attack drill or
live bounty, and watch the Live public audit projection update without reload.
Then approve a synthetic memory and verify its receipt. Owner-only controls are
behind WorkOS; visitors remain in isolated synthetic lanes.

**Convex answer draft:** Convex carries a rebuildable redacted projection of
public demo/lab governance evidence — never canonical memory. It provides
authenticated ingest, idempotent event storage, public scoreboard/status
queries, and realtime browser updates. SQLite remains the source of truth, so
the integration improves public verifiability without weakening the privacy
boundary.
