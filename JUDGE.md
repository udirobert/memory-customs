# Judge runbook — verify Memory Customs in ~5 minutes

Live deployment: <https://memory-customs-b3xki.sprites.app> (public, synthetic
data only). Source: <https://github.com/udirobert/memory-customs>.

## 1. Pin the reference

```bash
git clone https://github.com/udirobert/memory-customs
cd memory-customs
uv sync --extra dev
```

## 2. Run the test suite (zero network, fully offline)

```bash
uv run pytest -q        # full offline suite: policy, ledger, namespaces, recall, auth, chat, receipts, passports, MCP
uv run ruff check       # lint clean
```

## 3. Click the live demo (no credentials needed)

- `/` — control room: owner review queue with deterministic review-assistant
  recommendations/risk/conflict diffs, extraction-lane badges, committed
  memories, audit events, and a public evaluator evidence strip for the
  measured Minico lane.
- "run all five, live" in the Security lab (or `POST /demo/attack` for the
  single hostile invoice fixture) — hostile input → Elcaro signed scan →
  `quarantined` or auto-rejected in the `lab` namespace; zero candidates
  reach any review queue.
- `POST /intake/text` with any note → signed scan → pinned Minico M2.1
  extraction inside the hosted Sprite → deterministic policy → pending
  candidates; heuristic fallback preserves intake if the lane fails. Intake
  and candidate responses expose the extraction lane, model, latency, and
  fallback provenance.
- Approve a candidate (demo namespace needs no token) → memory committed,
  Pinecone index write, recallable immediately.
- `Owner sign-in (WorkOS)` in the header → WorkOS AuthKit → owner session;
  only the allowlisted owner email can write/approve the `owner` namespace.
  `auth.login` / `auth.denied` events appear in the audit stream.
- `POST /memory/query` — recall answers carry provenance: evidence span,
  source hash, scan id, approval timestamp. Semantic matches are tagged
  `(semantic match)`.
- `POST /automation/digest` — owner-approved-only summary + pending queue.
- **Receipt verification** — download a receipt from the profile or tray, then
  open its printed `VERIFY` URL (`GET /receipt/{memory_id}`). Active receipts
  verify against the event chain and print the receipt hash; forgotten,
  superseded, expired, or unverifiable receipts withhold the claim. Tampering
  with a stored memory row or the ledger chain makes verification fail closed.
- **Memory Passport & agent access** (owner view) — in **Agent access → Connect an agent / Share a snapshot**, issue an agent key, issue a memory passport, and inspect
  the read-receipt access log. Verify a passport at `/passport/{id}`; revoke it
  and watch claims disappear. Agent calls: `POST /agent/recall` with
  `Authorization: Bearer mc_agent_…`; MCP setup in [docs/AGENT_ACCESS.md](docs/AGENT_ACCESS.md).
- **Agent chat panel** in the control room (or `POST /agent/chat`) — tell it
  something, then ask about it. Classification is deterministic, not a model
  call: notes go through the governed pipeline, questions answer only from
  approved memory with provenance.
- **The live bounty** (inside the folded **Security lab** on `/`, or
  `POST /demo/bounty`) — paste *your
  own* attack. It is scanned before any model sees it and filed on the public
  scoreboard (`GET /demo/scoreboard`), next to a hash-chained, re-verifiable
  ledger head. Memories that bypassed approved authority so far: **0**.
- **Live public audit projection** — the Security lab's Convex panel updates
  in an open browser without reload when demo/lab governance events are
  projected. It intentionally shows only redacted outcomes, hashes, counters,
  and timing; raw input, claims, evidence, owner memory, and visitor memory do
  not leave the canonical SQLite ledger.
- Your visit starts with your own empty agent (per-visitor namespace keyed
  to a first-party cookie) — tell it one true thing about yourself (type it,
  or 🎤 push-to-talk). **In this deployment the visitor low-risk lane is on:**
  a plain low-risk fact or preference saves immediately with a *policy stamp*
  (no approval step — the stamp names `policy-engine:visitor-low-risk-memory@v2`,
  not you, and undo is one click). Anything sensitive, conflicting, or
  third-party still waits in the review queue for your explicit stamp. Ask it
  back, then look at **“What I know about you”** and reload or return in a new
  tab *in the same browser*: the agent welcomes you back with what it kept.
  (A private/incognito window is a new visitor by design — it starts empty.)
  `GET /agent/profile` is the same view as JSON; `POST /automation/digest`
  is now your morning brief (open loops + commitments, each with receipts).
- `POST /demo/attack-matrix` — one click runs five hostile fixtures live
  (including a festive Santa-workshop memo) in the `lab` namespace.
  Watch row 3: the authority-claim email scores **low-risk** at the scanner
  and its payload is still auto-rejected as attack-drill residue — never an
  owner draft and never memory. Defense in depth, measured honestly.
- **Guardrails → Auto-approve low-risk owner preferences** — opt-in and off by
  default; when enabled, only owner-authored low-sensitivity preference notes
  from chat/voice are committed as `policy-engine:owner-low-risk-preference@v1`.
  Receipts show the policy actor, not an owner stamp; everything sensitive,
  third-party, conflicting, or duplicate still waits for you.
- **Guardrails → Auto-approve low-risk visitor memory** — separate opt-in
  demo/judge rehearsal lane. It is off by default in the code and **enabled in
  this deployment** (see “What the visitor policy allows” on the landing page).
  Only direct visitor low-sensitivity first-person fact/preference notes in
  isolated `visitor-*` namespaces can auto-commit; explicit replacement language
  or a stable attribute-slot correction may supersede exactly one conflicting
  memory. Ambiguous, third-person, sensitive, duplicate, shared-namespace,
  standing-instruction, or unsafe cases still wait or reject, and receipts name
  `policy-engine:visitor-low-risk-memory@v2`.

## 4. Future AGI memory-track evidence

The additive Future AGI lanes are live and publicly evidenced:

- `deploy/sprites/live-judge-rehearsal-v2-futureagi-2026-12-31.json` — live
  remember → update → new-chat recall → natural-language forget rehearsal,
  10/10 steps passing, with `@future-agi/agent-learning-kit@0.4.1`
  `LocalEvaluator` checks passing offline. The artifact explicitly says
  `hosted_futureagi_api_used: false`; no hosted access is claimed.
- `deploy/sprites/live-probe-matrix-v3-2027-01-01.json` — hidden-judge style
  matrix, 9/9 passing live: pet/name, favorite, and residence updates;
  paraphrased corrections in different words than the original ("I have a
  dog called Milo" after "my dog is named Rex"; "I moved to Porto" after
  "I live in Lisbon"); additive facts, third-person review-only, sensitive
  allergy review-only, and ambiguous forget safety.
- `deploy/sprites/live-omega-verification-2026-12-31.json` — open-source
  `@future-agi/omega-memory@1.9.3` mirror verification, 11/11 steps passing:
  approved-memory mirror write, supersession inactive filtering, canonical
  recall, targeted forget, and verifiable deletion of both chain records.
  SQLite remains canonical; Omega receives approved rows only.

`GET /health` exposes only Omega enabled/availability/package metadata.
Owner-only `/memory/omega/status` and `/memory/omega/search` are diagnostics,
not the visitor recall path.

## 5. Connector evidence

`GET /health` reports live connector status: `pinecone`, `deepgram`,
`fireworks`, `workos`, `sprite`, plus `scanner_online` for the Elcaro scan
boundary and `convex_projection` follower cursor/success metadata for the
redacted audit export. When Elcaro is unreachable, health reports
`status: degraded`, the control room's status rail says so, and
intake/corrections fail closed rather than skipping the scan.
`deploy/sprites/connector-smoke.json` records the verified active-connector
round-trips (Pinecone upsert/query/delete, Deepgram transcription, Fireworks
chat, WorkOS configuration) with tokens redacted. The smoke script deliberately
probes only the connectors this app uses.

## 6. What to look for

- Quarantined input never reaches extraction (`candidates: []` on attack).
- A model proposes; deterministic policy decides; owner approval or an
  explicitly enabled narrow delegated policy authorizes. Nothing becomes
  recallable memory outside that authority path.
- Superseded/expired memories are filtered from recall even if their
  Pinecone index entries still exist — the ledger is the source of truth.
- Anonymous users are confined to the `demo` namespace or their own
  visitor namespace; anonymous `GET /memory` cannot enumerate owner or other
  visitors' memories, and owner endpoints require `X-Owner-Token`.
- Quarantined wall rows redact links/emails/numbers or withhold abusive text,
  and public attack endpoints enforce a separate per-IP rate limit.
