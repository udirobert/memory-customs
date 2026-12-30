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
- `MC_ATTACK_RATE_LIMIT_PER_MIN` (default 6) — separate anonymous attack limit.
- `MC_AI_RATE_LIMIT_PER_MIN` (default 12) — per-IP bucket for public AI routes
  (`/intake/text`, `/agent/chat`, `/agent/chat/stream`, `/agent/propose`).
- `MC_AUDIO_RATE_LIMIT_PER_MIN` (default 3) — stricter per-IP bucket for
  `/intake/audio` (Deepgram transcription).
- `MC_LLM_MODEL` — optional Fireworks model override.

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
- **Fireworks** — LLM candidate extraction (proposes only; heuristic fallback).
- **WorkOS AuthKit** — owner sign-in (direct credential exception documented in
  `workos.py`).

Keep smoke probes focused on active connectors. Provider credentials belong in
Sprites connectors, never committed.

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
