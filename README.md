# Memory Customs

> A personal memory agent where nothing becomes long-term memory without a
> signed injection scan, exact evidence, deterministic policy, and owner
> approval — or an explicitly owner-configured, narrow low-risk delegated
> policy.

**Boundary:** *Elcaro decides what an agent may read. Memory Customs decides
what an agent may remember.*

Live demo: <https://memory-customs-b3xki.sprites.app> (public, synthetic data only)

## Documentation index

| Start here | What it covers |
| --- | --- |
| [JUDGE.md](JUDGE.md) | Five-minute verification runbook for reviewers |
| [hackathon.md](hackathon.md) | Build Break Week 3 log, partner evidence, and submission draft |
| [docs/FUTURE_AGI_HACKS.md](docs/FUTURE_AGI_HACKS.md) | Additive Future AGI Hacks entry, integration contract, and rehearsal flow |
| [docs/GLOSSARY.md](docs/GLOSSARY.md) | Canonical product, security, and status vocabulary |
| [docs/UI_GUIDE.md](docs/UI_GUIDE.md) | Navigation model, component rules, copy, and state standards |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Trust boundaries, data model, and runtime flows |
| [docs/API.md](docs/API.md) | Grouped HTTP and MCP surface |
| [docs/AGENT_ACCESS.md](docs/AGENT_ACCESS.md) | Agent keys, MCP setup, preview, and memory passports |
| [docs/OPERATIONS.md](docs/OPERATIONS.md) | Sprite deployment, environment, connectors, and runbooks |
| [docs/VERIFICATION.md](docs/VERIFICATION.md) | Append-only measured evidence with dates and commit context |
| [docs/DESIGN_REVIEW.md](docs/DESIGN_REVIEW.md) | 2027-01-01 external design critique, debate, and decisions |
| [docs/PRIOR_ART.md](docs/PRIOR_ART.md) | Prior-art and build-window disclosure |
| [deploy/sprites/connector-smoke.json](deploy/sprites/connector-smoke.json) | Latest redacted connector smoke evidence |

## What it does

Memory Customs is a governed personal memory runtime. Notes, voice, chat, and
agent drafts enter a scan-first intake pipeline; the model may propose
claims, but deterministic policy and the owner decide what becomes memory.

```text
text / voice / email input
   │
   ▼ scan-first boundary (text scanned before any model sees it;
     voice transcribed by Deepgram then scanned)
Elcaro verdict + Ed25519 signature + content hash   ← quarantined? stop here
   │
candidate extraction (model proposes; never writes)
   │
deterministic validator — exact evidence span in scanned text,
no secrets/credentials, no imperatives, no third-party directives
   │
owner approval queue — approve / edit / reject / contradiction review
(delegated low-risk policies are separate opt-ins, off by default)
   │
SQLite canonical ledger on persistent Sprite disk   ← source of truth
   ├── Pinecone  — derived semantic recall index (rebuildable)
   ├── Omega Memory — encrypted mirror + semantic recall pass (feature-flagged)
   ├── Convex — derived redacted public audit/realtime projection (demo/lab only)
   └── control room + JSON API — audit, recall, pending queue, attack drill
```

Core guarantees:

- Quarantined input never reaches extraction — and never persists either:
  payloads are scrubbed at scan time, leaving only the content hash and, for
  wall-eligible attack sources, a moderated excerpt. Passing inputs are
  rewritten to the scan-normalized text extraction actually used, so
  revalidation and extraction read one canonical representation.
- If the Elcaro scan boundary is unreachable, intake and corrections fail
  closed; `/health` and the control room show the scanner status honestly.
  Unsigned or invalidly-signed verdicts fail closed the same way.
- Instructions never become standing memory; owners can approve claims, not commands.
- Every candidate quotes an exact evidence span from scanned content.
- Secrets never persist; contradictions create review work, never silent overwrite.
- Updates survive paraphrasing: unambiguous naming/residence frames ("I have
  a dog called Milo", "I moved to Cairo") resolve to the same stable slot as
  the original phrasing, and recall canonicalizes a small auditable synonym
  cluster so "where do I live?" still answers a fact stored as a move.
- Recall always shows provenance and receipts.
- Anonymous users are confined to their own visitor namespace or `demo`.
- Agents use scoped, revocable keys; every agent action writes a ledger receipt.
- Memory passports fail closed when revoked, expired, stale, or tampered.
- Every receipt hash draws a deterministic seal across cards, receipts,
  verification pages, and share cards; the seal is a fingerprint, not the proof.
- Recall ranking is owner-tunable within bounds with dry-run previews and
  versioned ledger events; scan, policy, and approval stay fixed.
- Optional Future AGI lanes are explicit and additive: local Agent Learning
  Kit evaluators check rehearsal outputs offline, and open-source Omega Memory
  mirrors only approved canonical memories while participating in recall
  retrieval. Neither is represented as hosted Future AGI API access.

## Quickstart

```bash
uv sync --extra dev
uv run pytest -q
uv run ruff check
uvicorn memory_customs.app:app --port 8080   # MC_DB_PATH, MC_OWNER_TOKEN env
```

Heavy installs, repeated test runs, and browser capture should run in a remote
Daytona sandbox or Sprite rather than the local constrained Mac.

## Connectors

Via the Sprites API gateway (credentials injected server-side, never on the
Sprite): **Deepgram** (voice transcription), **Fireworks** (hosted LLM candidate
extraction — proposes only), and **Pinecone** (derived semantic recall index
joined back to active ledger memories only). An optional pinned **Minico** lane
can run on localhost inside the Sprite as an open-weight proposal model; exact
evidence validation, deterministic policy, and owner or explicitly delegated-policy
authority still decide what becomes memory.

**Convex** is deliberately additive rather than a memory-store migration. A
service-side follower reads canonical ledger rows after commit, rebuilds a
small redacted public projection field by field, and posts it to an
authenticated Convex HTTP action. Public Convex queries power the realtime
audit panel in the control room. The projection covers only synthetic `demo`
and attack-`lab` governance facts — hashes, outcomes, counters, and timing.
Raw input, claims, evidence spans, owner memory, visitor memory, quarantined
text, unapproved drafts, and credentials are never exported; SQLite remains
canonical and Convex export failure never blocks a memory decision.

## Future AGI lanes

Two non-hosted Future AGI lanes are implemented for the Future AGI Hacks
entry and are optional/scoped so they cannot weaken the governance boundary:

- `integrations/futureagi-eval` uses `@future-agi/agent-learning-kit@0.4.1`'s
  offline `LocalEvaluator` to check judge-rehearsal outputs. Evidence labels it
  local/offline and `hosted_futureagi_api_used: false`.
- `integrations/omega-memory` uses the open-source
  `@future-agi/omega-memory@1.9.3` file store as an optional encrypted mirror
  of approved memories only — and recall materially uses it: every question
  runs an Omega semantic pass whose hits are joined back to active canonical
  memories (stale entries drop at the join, counted as divergent), so
  paraphrase questions surface memories lexical recall cannot. Supersession
  deactivates prior mirror records and forgetting propagates through Omega
  verifiable deletion receipts. SQLite remains canonical.

Hosted Future AGI/Omega platform access is still waitlisted; no hosted API use
is claimed. See [docs/FUTURE_AGI_HACKS.md](docs/FUTURE_AGI_HACKS.md).

**WorkOS AuthKit** gates owner sign-in: `/auth/login` → hosted AuthKit →
`/auth/callback` code exchange → email allowlist → 7-day HttpOnly session.
Only allowlisted accounts can write the `owner` namespace or approve its
candidates; `X-Owner-Token` remains for API use. See
[docs/OPERATIONS.md](docs/OPERATIONS.md) for operational details.

## Prior art and build-window disclosure

Memory Customs uses [Elcaro](https://github.com/udirobert/elcaro), a
pre-existing open-source indirect-prompt-injection scanner, as a scanning
dependency. Elcaro was **not** built during Hack-mas and no part of this
submission claims otherwise. Everything in this repository — the memory
runtime, Sprite deployment, connector wiring, control room, fixtures, and
docs — was built during the Hack-mas window (2026-12-26 → 2027-01-01).
Historical planning material is kept outside current product docs; see
[docs/PRIOR_ART.md](docs/PRIOR_ART.md) for build-window disclosure.

## Security posture

Synthetic demo data only. No real personal data, no anonymous uploads, no
outbound actions. See [AGENTS.md](AGENTS.md) for contest rules and the
security floor this repository follows.
