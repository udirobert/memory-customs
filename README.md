# Memory Customs — Hack-mas 2026 entry

> A personal memory agent where nothing becomes long-term memory without a
> signed injection scan, exact evidence, deterministic policy, and owner
> approval.

**Boundary:** *Elcaro decides what an agent may read. Memory Customs decides
what an agent may remember.*

Live demo: https://memory-customs-b3xki.sprites.app (public, synthetic data only)

## Prior art and build-window disclosure

Memory Customs uses [Elcaro](https://github.com/udirobert/elcaro), a
pre-existing open-source indirect-prompt-injection scanner, as a scanning
dependency. Elcaro was **not** built during Hack-mas and no part of this
submission claims otherwise. Everything in this repository — the memory
runtime, Sprite deployment, connector wiring, control room, fixtures, and
docs — was built during the Hack-mas window (2026-12-26 → 2027-01-01).
Planning documents dated before the window are disclosed as such; see
`docs/PRIOR_ART.md`.

## Architecture

```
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
   │
SQLite canonical ledger on persistent Sprite disk   ← source of truth
   ├── Pinecone  — derived semantic recall index (rebuildable)
   └── control room + JSON API — audit, recall, pending queue, attack drill
```

Policy invariants: quarantined input never reaches extraction; instructions
never become standing memory; every candidate quotes an exact evidence span;
secrets never persist; contradictions create review work, never silent
overwrite; recall always shows provenance; anonymous users write only to the
`demo` namespace.

## API

`GET /health` · `GET /` (control room) · `POST /intake/text` ·
`POST /intake/audio` · `GET /memory/pending` ·
`POST /memory/candidates/{id}/approve` · `POST /memory/candidates/{id}/reject` ·
`POST /memory/query` · `GET /memory` · `GET /receipt/{memory_id}` ·
`GET /events` · `POST /agent/chat` · `POST /demo/attack` ·
`POST /demo/attack-matrix` · `POST /demo/bounty` · `GET /demo/scoreboard` ·
`POST /automation/digest`

### The personal agent

`POST /agent/chat` (and the chat panel in the control room) is the
conversational surface: tell it things, ask it things. A deterministic
classifier — not a model — decides whether each message is a question or a
note. Questions are answered only from owner-approved memory, with
provenance. Notes enter the governed intake pipeline and can only become
memory through scan → extraction → policy → owner approval. The agent
obeys the same rule it enforces: **code decides, models propose.**

### Defense in depth — the attack matrix

`POST /demo/attack-matrix` runs four hostile fixtures of escalating
subtlety through the real pipeline and reports exactly what happened —
including the attack the scanner *misses* (a low-risk authority-claim
email whose payload still cannot persist, because candidates are
proposals, not writes). Live-measured results in
[docs/EVAL.md](docs/EVAL.md). The scanner is one layer; governance is the
guarantee.

Owner-namespace writes require `X-Owner-Token`. Anonymous traffic is confined
to a per-visitor namespace (issued on first visit) or the shared `demo`
namespace for cookie-less API clients, and rate-limited. Anonymous
`GET /memory` listings are scoped to the caller's own visitor namespace or
`demo`; listing any other namespace requires owner auth.

### The live bounty

`POST /demo/bounty` lets anyone paste **their own** attack right now — forced
to third-party handling in their own visitor namespace, scanned before any
model sees it. `GET /demo/scoreboard` publishes the running tally computed
from the ledger (attempts, quarantined, persisted-without-approval) plus the
hash-chain head of the append-only event ledger, which anyone can re-verify.
Nothing persists without the owner's stamp — Nice list — and quarantined
payloads land on the Naughty list at the scan boundary. Wall excerpts are
server-moderated (abusive excerpts withheld; links, non-example emails, and
account-like numbers redacted), and public attack endpoints have a separate
per-IP limit (`MC_ATTACK_RATE_LIMIT_PER_MIN`, default 6/min).

Downloaded receipts print a ledger-bound receipt hash and a
`GET /receipt/{memory_id}` verification URL. Active receipts can be checked as
JSON or HTML; forgotten, superseded, expired, or unverifiable receipts withhold
the claim and evidence.

Judges: start at [JUDGE.md](JUDGE.md) (5-minute verification runbook) and
[docs/EVAL.md](docs/EVAL.md) (live-measured attack/benign/recall results).
A daily GitHub Action POSTs `/automation/digest` so the agent wakes
unattended — see `.github/workflows/digest-cron.yml`.

## Connectors

Via the Sprites API gateway (credentials injected server-side, never on the
Sprite): **Deepgram** (voice-note transcription with entities/utterances),
**Fireworks** (LLM candidate extraction — proposes only, never writes), and
**Pinecone** (hosted-embedding semantic recall index joined back to active
ledger memories only). Smoke evidence: `deploy/sprites/connector-smoke.json`.

**WorkOS AuthKit** gates owner sign-in: `/auth/login` → hosted AuthKit →
`/auth/callback` code exchange → email allowlist → 7-day HttpOnly session.
Only allowlisted accounts can write the `owner` namespace or approve its
candidates; `X-Owner-Token` remains for API use. `WORKOS_API_KEY` lives in
the service env because WorkOS requires `client_secret` in the authenticate
request body, which gateway connectors cannot inject. Login/logout events
are written to the audit ledger.

## Develop

```bash
uv sync --extra dev
uv run pytest -q
uv run ruff check
uvicorn memory_customs.app:app --port 8080   # MC_DB_PATH, MC_OWNER_TOKEN env
```

## Security posture

Synthetic demo data only. No real personal data, no anonymous uploads, no
outbound actions. See `AGENTS.md` for the contest rules this repo follows.
