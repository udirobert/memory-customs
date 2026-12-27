# Sprite deployment — Memory Customs

## Live service

- Sprite: `memory-customs` (org `papa-jams`)
- URL: https://memory-customs-b3xki.sprites.app (auth: **public**)
- Service: `web` — `/home/sprite/app/.venv/bin/uvicorn memory_customs.app:app --host 0.0.0.0 --port 8080`
- Working dir: `/home/sprite/app` · DB: `/home/sprite/data/memory.db` (persistent disk)
- Env: `MC_DB_PATH`, `MC_OWNER_TOKEN` (owner approvals; value held locally, never committed)

## Verified 2026-12-26 (in-window)

- `GET /health` → ok, `sprite: true`
- `POST /intake/text` → live Elcaro scan at `https://api.elcaro.trustfall.xyz/scan`,
  Ed25519 verdict verified against `/pubkey` (`signature_valid: true`),
  2 pending candidates with exact evidence spans.
- `POST /demo/attack` → canned hostile fixture path.
- `POST /automation/digest` → digest event in ledger.
- Connector gateway discovery from inside the sprite works:
  `GET https://api.sprites.dev/v1/gateway/list` returns the full provider
  catalog; **zero live connections** at deploy time — every provider
  (pinecone, box, deepgram, fireworks, openai, …) is `available` but not
  connected. Connector probes degrade gracefully (`/health` reports false).

## Verified 2026-12-27 (in-window) — two live connectors

- **Deepgram** (connected via dashboard OAuth-less API key): voice pipeline
  verified end-to-end — `POST /intake/audio` (WAV) → gateway `/v1/listen`
  transcription → live Elcaro scan (`signature_valid: true`) → candidate
  created with evidence span. Smoke: `deepgram:transcribe` →
  "Please remember that Dana prefers concise Friday updates."
- **Pinecone** (connected via dashboard API key): index `memory-customs`
  created via gateway (`serverless`, `us-east-1`, dim 64, cosine, status
  Ready). Real round-trip verified — `upsert` + `query` return matches with
  `memory_id`/`claim`/`namespace` metadata. `/health` now reports
  `pinecone: true, deepgram: true`.
- Gateway base URLs are per-connection secrets-free prefixes under
  `https://api.sprites.dev/v1/gateway/<provider>/<token>` — discovered at
  runtime via `/v1/gateway/list`, never committed.
- Still `available` but not connected: box (OAuth), fireworks/openai/
  anthropic/gemini (model providers — LLM extraction pending).

## Connector notes

- All third-party calls must go through `https://api.sprites.dev/v1/gateway/<provider>`
  discovered via `/v1/gateway/list` — never hold provider keys on the sprite.
- `scripts/smoke_connectors.py` records the real path/method/response per
  connector into `connector-smoke.json`.
- Known path risks to verify on first live connector: Box upload shape
  (`/2.0/files/content` vs upload-session flow), Pinecone index host
  resolution through the gateway base URL, Deepgram `/v1/listen` params.

## Sprite 2 operational notes

- Services do not keep a sprite awake; use `sprite-env keep-awake --for ...`
  for long jobs or rely on the service's HTTP auto-start on request.
- Native automation for the daily digest: `sprite-env` automation runs a
  command — point it at `scripts/` digest or `curl -X POST localhost:8080/automation/digest`.
- Checkpoint before risky changes: `sprite checkpoint create -s memory-customs`.
