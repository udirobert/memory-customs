# Operations guide

## Live service

- Sprite: `memory-customs` (org `papa-jams`)
- URL: <https://memory-customs-b3xki.sprites.app> (public; synthetic data only)
- Service: `web` — `/home/sprite/app/.venv/bin/uvicorn memory_customs.app:app --host 0.0.0.0 --port 8080`
- Working dir: `/home/sprite/app`
- Persistent DB: `/home/sprite/data/memory.db`
- Issuer key: `/home/sprite/data/passport_ed25519.pem` (mode `0600`, beside DB)

## Environment

- `MC_DB_PATH` — persistent ledger path.
- `MC_OWNER_TOKEN` — owner API token (value held outside the repository).
- `WORKOS_CLIENT_ID`, `WORKOS_API_KEY`, `MC_OWNER_EMAIL` — WorkOS AuthKit owner
  sign-in and email allowlist. `WORKOS_API_KEY` stays in service env because
  WorkOS needs it in the authenticate request body; gateway connectors cannot
  inject it.
- `MC_PUBLIC_URL` — canonical public base URL for receipts/passports.
- `MC_CONVEX_INGEST_URL` — full Convex HTTP-action URL for the redacted audit
  projection (normally `https://<deployment>.convex.site/memory-customs/projection`).
- `MC_CONVEX_EXPORT_SECRET` — shared bearer secret for that ingestion endpoint;
  value held outside the repository and in the Convex deployment environment.
- `MC_CONVEX_PUBLIC_URL` — non-secret Convex cloud URL used by browsers for
  public realtime queries.
- `MC_CONVEX_EXPORT_INTERVAL_S`, `MC_CONVEX_EXPORT_TIMEOUT_S` — bounded follower
  controls (defaults 2 and 4 seconds).
- `MC_ATTACK_RATE_LIMIT_PER_MIN` (default 6) — separate anonymous attack limit.
- `MC_AI_RATE_LIMIT_PER_MIN` (default 12) — per-IP bucket for public AI routes
  (`/intake/text`, `/agent/chat`, `/agent/chat/stream`, `/agent/propose`).
- `MC_AUDIO_RATE_LIMIT_PER_MIN` (default 3) — stricter per-IP bucket for
  `/intake/audio` (Deepgram transcription).
- `MC_LLM_MODEL` — optional Fireworks model override.
- `MC_EXTRACTOR_PROVIDER` — `auto` (default; Fireworks first, Minico fallback),
  `fireworks`, `minico`, or `heuristic`. Every model lane falls back to the
  deterministic heuristic extractor on transport or parse failure.
- `MC_MINICO_BASE_URL` — OpenAI-compatible Minico server, normally
  `http://127.0.0.1:8082/v1` on the same Sprite.
- `MC_MINICO_MODEL` — pinned model identifier recorded in extraction events;
  current deployment uses `Mincofficial/Minico-M2.1-1.7B-GGUF:Q4_K_M`.
- `MC_MINICO_TIMEOUT_S`, `MC_MINICO_MAX_TOKENS`, `MC_MINICO_TEMPERATURE`,
  `MC_MINICO_REASONING_EFFORT` — bounded inference controls. The Sprite service
  is launched with `--reasoning-budget 0` so extraction does not spend seconds
  on hidden reasoning before the final JSON answer.
- `MC_MINICO_API_KEY` — optional bearer token for a remote compatible server;
  empty for the normal localhost deployment.
- `MC_OMEGA_MEMORY_ENABLED` — opt-in derived Omega Memory mirror (`1`/`true`).
- `MC_OMEGA_MEMORY_FILE` — encrypted local Omega file-store path; production
  uses `/tmp/memory-customs/omega-memory.json` because Omega's pinned-store
  device check refuses Sprite overlay-backed paths such as `/home/sprite/data`.
  The mirror is derived rather than canonical, so this platform-specific path
  does not affect the SQLite source of truth.
- `MC_OMEGA_MEMORY_BRIDGE` — optional bridge path override; default is the
  repository's `integrations/omega-memory/bridge.mjs`.
- `MC_OMEGA_MEMORY_TIMEOUT_S` — subprocess timeout for one mirror operation
  (default 5 seconds).

## Deployment (manual)

Git push does not deploy the Sprite. Push changed files and restart the service:

```bash
sprite file push -s memory-customs src/memory_customs/<file> \
  /home/sprite/app/src/memory_customs/<file>
sprite exec -s memory-customs --no-stdin -- sh -c \
  'sprite-env services restart web'
```

After deploying, verify:

- `GET /health` → `status: ok`, `scanner_online: true`, expected connectors true.
  If Elcaro is down, health returns `status: degraded` / `scanner_online: false`
  and the control room status rail shows the scan border offline; intake and
  corrections fail closed until it returns.
- Changed file checksums match local copies.
- Owner-only routes return `403 owner token required` without auth.
- `GET /demo/scoreboard` has the expected chain and invariance counts.
- `GET /memory/feedback` (owner) lists persisted ratings and demoted sources
  with no raw question text.
- `POST /agent/chat/stream` emits `step`, `result`, and `done` SSE events for a
  simple question.
- `GET /llms.txt` returns `text/plain` with the agent handoff manifest;
  `GET /seal/<receipt-hash>.svg` returns `image/svg+xml`; a receipt's
  `/receipt/<id>/og.png` returns PNG bytes starting with the PNG signature.
- Static sound cues (`/static/stamp.wav`, `paper.wav`, `tear.wav`, `tick.wav`)
  return 200 with `audio/*`.
- `GET /memory/recall-tuning` and `POST /memory/recall-tuning/preview` return
  `403` without owner auth; a preview writes no ledger event.

## Verification

Run heavy installs/tests in a remote Daytona sandbox or Sprite:

```bash
uv sync --extra dev
uv run pytest -q
uv run ruff check src tests
git diff --check
```

See [VERIFICATION.md](VERIFICATION.md) for dated measured evidence and
`deploy/sprites/connector-smoke.json` for the latest redacted connector probes.

## Connectors

All third-party calls go through `https://api.sprites.dev/v1/gateway/<provider>`
discovered via `/v1/gateway/list`; provider credentials are injected server-side.

Active gateway connectors:

- **Pinecone** — semantic recall index; derived and rebuildable.
- **Deepgram** — voice-note transcription before scanning.
- **Fireworks** — hosted LLM candidate extraction (proposes only; heuristic fallback).
- **WorkOS AuthKit** — owner sign-in (direct credential exception documented in
  `workos.py`).

Keep smoke probes focused on active connectors. Provider credentials belong in
Sprites connectors, never committed.

## Convex projection

Convex is a derived public-audit/realtime projection, not a memory store. The
TypeScript backend lives in `convex/`; JavaScript dependencies are pinned in
`package.json`/`package-lock.json`.

Useful commands:

```bash
npm ci
npm run convex:typecheck
npx convex dev --once --typecheck enable       # dev deployment
npx convex deploy --typecheck enable           # production deployment
npx convex env set --prod MEMORY_CUSTOMS_EXPORT_SECRET
```

Production deployment created for the Build Break projection:

- cloud/browser URL: `https://dynamic-aardvark-310.eu-west-1.convex.cloud`
- HTTP-action base: `https://dynamic-aardvark-310.eu-west-1.convex.site`
- ingest path: `/memory-customs/projection`

The deployment secret is set with `npx convex env set --prod` and copied into
`MC_CONVEX_EXPORT_SECRET` on the Sprite service without printing either the
secret or the rest of the service env. The follower is enabled only when both
`MC_CONVEX_INGEST_URL` and `MC_CONVEX_EXPORT_SECRET` are present. Browser
progressive enhancement is enabled separately by `MC_CONVEX_PUBLIC_URL`; if it
is absent the server-rendered scoreboard and ledger remain the complete static
fallback.

Verification boundary:

- unauthenticated `POST /memory-customs/projection` must return 401;
- an authenticated empty batch returns `inserted: 0` and updates exporter
  status;
- a repeated canonical event returns as a duplicate, never a rewrite;
- `GET /health` reports `convex_projection.enabled`, cursor, last success, and
  a bounded error class but never the secret;
- projected `demo`/`lab` events must not contain raw input, claims, evidence,
  quarantined text, owner memory, visitor memory, or credentials.

## Future AGI local evaluator

The rehearsal evaluator is local development tooling, not a Sprite service.
Install its pinned dependency only where rehearsal evidence is generated:

```bash
cd integrations/futureagi-eval
npm ci --no-audit --no-fund
```

Then run the rehearsal with `--require-futureagi-evals`. The evaluator bridge
uses `@future-agi/agent-learning-kit@0.4.1`'s offline `LocalEvaluator`; it
reads no hosted API key and evidence must keep the
`hosted_futureagi_api_used` field `false` unless hosted access is separately
verified.

## Omega Memory sidecar

The optional Omega lane is a derived local mirror, not a connector and not the
canonical memory store. It uses the open-source `@future-agi/omega-memory`
package pinned in `integrations/omega-memory/package-lock.json` and requires
Node.js 22.18 or newer on the Sprite.

Deployment setup:

```bash
sprite file push -p -s memory-customs integrations/omega-memory/package.json \
  /home/sprite/app/integrations/omega-memory/package.json
sprite file push -p -s memory-customs integrations/omega-memory/package-lock.json \
  /home/sprite/app/integrations/omega-memory/package-lock.json
sprite file push -p -s memory-customs integrations/omega-memory/bridge.mjs \
  /home/sprite/app/integrations/omega-memory/bridge.mjs
sprite exec -s memory-customs --no-stdin -- sh -c \
  'cd /home/sprite/app/integrations/omega-memory && npm ci --no-audit --no-fund'
```

Create the directory as owner-only before enabling the mirror:

```bash
sprite exec -s memory-customs --no-stdin -- sh -c   'mkdir -p /tmp/memory-customs && chmod 700 /tmp/memory-customs'
```

Set `MC_OMEGA_MEMORY_ENABLED=1` and
`MC_OMEGA_MEMORY_FILE=/tmp/memory-customs/omega-memory.json` in the web service
environment, then restart `web`. `node_modules` is installed on the Sprite and
is not committed. The `/tmp` location is deliberate on the current Sprite:
`/tmp` is an ext4 mount whose file/device identity satisfies Omega's strict
pinned-root check, while `/home/sprite` and `/home/sprite/data` are overlay
paths that Omega refuses as `outside_store_root`. This is a deployment-platform
quirk, not a scan/policy bypass; if the mirror file is lost, canonical SQLite
memory is unaffected.

Sprite service-definition caveat verified on 2026-12-31: the internal
`PUT /v1/services/{name}` endpoint does not replace an existing service
definition even when the process is stopped; it returns the idempotent
"already running with that command" response and leaves `env` unchanged. To
change service env, first capture the current definition without printing
secrets, delete/recreate the same service name with the complete payload, then
verify the keys and remove the temporary backup. Checkpoint the Sprite first.
Do not paste service env values into chat or the repository.

Boundary and operations rules:

- Only rows already committed to canonical memory are mirrored.
- Raw input, scan content, evidence spans, quarantined text, unapproved drafts,
  and credentials never cross the bridge.
- Supersession deactivates the prior Omega record; forgetting invokes Omega
  `verifiablyDeleteMemory` across the replacement chain.
- Mirror failure is recorded as `memory.omega_export_failed` or
  `memory.omega_forget_failed` and does not change the canonical decision.
- `GET /health` reports only enabled/availability/package metadata. Owner-only
  `/memory/omega/status` and `/memory/omega/search` are diagnostics, not the
  public recall path.
- The Omega file is encrypted by default; its key is adjacent to the file.
  Treat both as sensitive runtime state. Because the mirror is derived, loss of
  the file degrades Omega evidence but never canonical memory.

## Minico extraction sidecar

The optional Minico lane is not a gateway connector. It runs as
`llama-server` on localhost inside the same Sprite, using a pinned GGUF and a
pinned llama.cpp build. It only proposes candidates: invalid JSON falls back,
hallucinated evidence is auto-rejected, and owner/policy approval remains the
commit boundary. The public status rail reads `/health`; it does not expose the
model server's internal port.

Operational notes:

- Binary/model live under `/home/sprite/minico/` on the Sprite, outside the
  application repository. Current pins: llama.cpp `b13735` Ubuntu x64 and
  `Minico-M2.1-1.7B-Q4_K_M.gguf` SHA-256
  `0e6f36d8107d553932ed56c4b5f8d045e5b0981dfc3f20b07569d136f04240db`.
- `deploy/sprites/minico-server.sh` is the service command wrapper;
  `deploy/sprites/minico_benchmark.py` is the synthetic-fixture measurement probe.
- The service binds `127.0.0.1:8082` only and does not need the public HTTP
  proxy port.
- Verify with `GET /health`: `extractor.minico.available` should be true when
  the sidecar is running.
- Extraction responses, candidate rows, and events record `engine`, `model`,
  selected provider, lane failures, latency, whitespace alignment, and
  validation/auto-rejection counts. Legacy candidate rows migrate to empty
  extraction metadata rather than failing or inventing provenance.

## Digest schedule

`.github/workflows/digest-cron.yml` runs daily. Without a GitHub secret
`MC_OWNER_TOKEN`, it posts `/automation/digest` for the public demo namespace.
If `MC_OWNER_TOKEN` is configured as a GitHub secret, it posts
`/owner/notifications/digest` with that token for owner pending-draft,
expiring-memory, paused-control, and stale-passport reminders.

Sprites have no cron while suspended; use GitHub Actions or an external
scheduler to wake the agent.

## Privacy and request hardening

- Account emails are excluded from new `auth.login` / `auth.denied` ledger
  events and redacted from legacy ledger/event responses.
- New `memory.committed` events store claim/evidence hashes, not plaintext.
  Forgetting a memory purges its claim/evidence, candidate text, and raw input
  when no other live draft or memory uses that input; a tombstone and hashes
  remain. Legacy pre-change event rows may retain content in SQLite; scrubbing
  those requires a chain re-anchor and is not automatic.
- Expired WorkOS sessions are deleted on store startup, login, and lazy expiry
  checks; session tokens remain hashed in SQLite.
- Session-cookie writes reject cross-site origins, and responses carry
  nosniff, no-referrer, frame-ancestors, Permissions-Policy, and HSTS headers.

## Sprite operational notes

- Services do not keep a Sprite awake; rely on HTTP auto-start or
  `sprite-env keep-awake --for ...` for long jobs.
- Checkpoint before risky changes:
  `sprite checkpoint create -s memory-customs`.
- Persistent memory survives sleep/wake; verify readback after wake.

## Judging-window configuration (Future AGI, Jan 9–16)

Judges may share one venue egress IP, and the demo rate limits are per-IP.
Before the judging window, raise the limits via environment (no code change
needed) and plan to restore them after:

- `MC_RATE_LIMIT_PER_MIN` (default 30) — generic POST budget; consider 60.
- `MC_ATTACK_RATE_LIMIT_PER_MIN` (default 6) — bounty/attack-matrix budget;
  consider 20 for a venue full of judges firing attacks at once.
- `MC_AI_RATE_LIMIT_PER_MIN` (default 12) — chat/intake budget; consider 24.

Applied on the live sprite 2027-01-01: `MC_RATE_LIMIT_PER_MIN=60`,
`MC_ATTACK_RATE_LIMIT_PER_MIN=15`, `MC_AI_RATE_LIMIT_PER_MIN=24`. The attack
budget was raised less than the maximum considered — it prices scan-API cost
an abusive script can burn, and 15/min already covers several concurrent
judges. Restore defaults after the judging window by recreating the service
without these three keys.

Validation failures (422) no longer consume these buckets — only attempts
that actually reach the scanner do — but the limits are still per-IP.
The attack lab renders 429s honestly ("The border is busy — try again in
Ns") rather than failing silently.

Pre-submission AuthKit task (manual, WorkOS dashboard, verified against
WorkOS docs 2027-01-01): the hosted sign-in page domain reads
`joyful-sail-42-staging.authkit.app` because the deployment uses the WorkOS
**staging environment** (`sk_test_…` API key). The domain cannot be renamed —
staging environments always use WorkOS-hosted domains. The fix is migrating
to the production environment:

1. Add billing information in the WorkOS dashboard (required to unlock
   production; AuthKit itself is free under 1M MAU, no custom domain or
   other paid add-on is needed — production default domains drop the
   "-staging" marker).
2. In the production environment, configure AuthKit redirect URIs for the
   sprite's public callbacks and copy the production `WORKOS_CLIENT_ID` /
   `WORKOS_API_KEY` into the `web` service environment (same
   delete/recreate procedure used for the rate limits).
3. Users do not carry over between environments: the first owner sign-in
   against production creates a fresh WorkOS user. The app keys owner
   identity off the email allowlist, so sign-in with the same email is
   sufficient — verify end-to-end afterwards.

An ego-browser attempt on 2027-01-01 stopped at the WorkOS sign-in wall;
the dashboard steps need the owner's authenticated session and a billing
decision, so they remain manual.
