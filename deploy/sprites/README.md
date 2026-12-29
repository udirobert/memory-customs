# Sprite deployment — Memory Customs

## Live service

- Sprite: `memory-customs` (org `papa-jams`)
- URL: https://memory-customs-b3xki.sprites.app (auth: **public**)
- Service: `web` — `/home/sprite/app/.venv/bin/uvicorn memory_customs.app:app --host 0.0.0.0 --port 8080`
- Working dir: `/home/sprite/app` · DB: `/home/sprite/data/memory.db` (persistent disk)
- Env: `MC_DB_PATH`, `MC_OWNER_TOKEN` (owner approvals; value held locally, never committed),
  `WORKOS_CLIENT_ID` + `WORKOS_API_KEY` + `MC_OWNER_EMAIL` (AuthKit owner sign-in;
  key required in authenticate body so it lives in service env, never committed)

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
  (pinecone, deepgram, fireworks, …) is `available` but not
  connected. Connector probes degrade gracefully (`/health` reports false).

## Verified 2026-12-27 (in-window) — two live connectors, strengthened

- **Deepgram** (connected via dashboard API key): voice pipeline verified
  end-to-end — `POST /intake/audio` (WAV) → gateway `/v1/listen` with
  `smart_format`, `detect_entities`, `utterances`, `paragraphs`, `numerals`
  → live Elcaro scan (`signature_valid: true`) → candidate with evidence
  span. `transcribe_detailed` returns confidence/duration/entities/utterances;
  `/intake/audio` records an `intake.transcribed` ledger event with that
  metadata. Smoke: `conf=1.0 dur=3.54s entities=1 utterances=1`.
- **Pinecone** (connected via dashboard API key): upgraded to a **legacy
  integrated index** `memory-customs-semantic` (multilingual-e5-large hosted
  embeddings, 1024-dim, created via `POST /indexes/create-for-model` through
  the gateway). Records API upsert/search by plain text — no embedding
  provider needed. Verified: paraphrase query "what update style does Dana
  want on Fridays?" → score 0.83; public `/memory/query` surfaces semantic-only
  hits tagged `(semantic match)`. Gateway notes: upstream resolution is
  intermittently 502 (client retries); `records/.../delete` and index delete
  are blocked (403) — `vectors/delete` with `namespace` in body works and is
  used for supersede cleanup. The old dim-64 `memory-customs` index is inert.
- Recall blends lexical overlap + Pinecone semantic score; hits join back to
  **active ledger memories only**, so stale/superseded index entries can never
  surface. Pinecone outage degrades to pure lexical recall.
- Gateway base URLs are per-connection secrets-free prefixes under
  `https://api.sprites.dev/v1/gateway/<provider>/<token>` — discovered at
  runtime via `/v1/gateway/list`, never committed.
- **Fireworks** (connected via dashboard API key → dedicated `memory-customs-sprite`
  service account, Inference-user role): `POST /inference/v1/chat/completions`
  through the gateway. Powers `LLMExtractor` — model
  `accounts/fireworks/models/deepseek-v4p1-flash-1214` (env `MC_LLM_MODEL`).
  Verified live: 5-candidate extraction with verbatim evidence spans,
  `extraction.completed {"engine":"llm"}` ledger event; heuristic fallback on
  any connector/model/parse failure. Smoke: `fireworks:chat` → `ok`.
- Gateway flakiness applies to all providers: client retries on 502.
- **WorkOS AuthKit** (verified live 2026-12-27): `/auth/login` →
  `joyful-sail-42-staging.authkit.app` → `/auth/callback` →
  `user_management/authenticate` → email allowlist (`MC_OWNER_EMAIL`) →
  hashed session cookie. `auth.login` event confirmed in ledger.
  Non-connector credential exception documented in `workos.py`.
- Active connectors only: Deepgram, Fireworks, Pinecone (gateway) and WorkOS
  AuthKit (owner sign-in). Other catalog providers are intentionally not
  connected and are not probed by the smoke script.

## Verified 2026-12-29 (in-window) — active connectors re-smoked

- `scripts/smoke_connectors.py` now targets only the active gateway connectors
  (Pinecone, Deepgram, Fireworks) plus WorkOS configuration and Sprite gateway
  discovery. Latest evidence: `deploy/sprites/connector-smoke.json`.
- Public wall hardening and `GET /receipt/{memory_id}` deployed; anonymous
  `GET /memory` listings are scoped to the caller's visitor namespace or
  `demo`, while non-public namespaces require owner auth.

## Memory Passport + scoped agent access (2026-12-29)

- New SQLite tables (`agent_grants`, `passports`) are created by `Store` schema
  on startup; existing ledger data is untouched.
- Ed25519 issuer key is generated once at `/home/sprite/data/passport_ed25519.pem`
  (mode 0600, persistent disk beside the ledger). Public key: `GET /passport/pubkey`.
- Owner-only: `POST/GET /agent/grants`, `POST /agent/grants/{id}/revoke`,
  `GET /agent/access-log`, `POST /passport`, `GET /passports`,
  `POST /passports/{id}/revoke`, `GET /events`. Agent keys are hashed at rest
  and scoped (`recall`, `propose`, `verify`, `forget`).
- Agent surfaces: REST `/agent/recall`, `/agent/propose`, `/agent/verify/{id}`,
  `/agent/forget/{id}` (Bearer `mc_agent_...`) and MCP at `POST /mcp`, plus the
  stdio bridge `scripts/mcp_server.py` (client setup in `docs/MCP.md`).
- Public passport verification: `GET /passport/{id}` (JSON or HTML), fail-closed
  for revoked, expired, stale, or tampered passports.

## Connector notes

- All third-party calls must go through `https://api.sprites.dev/v1/gateway/<provider>`
  discovered via `/v1/gateway/list` — never hold provider keys on the sprite.
- `scripts/smoke_connectors.py` records the real path/method/response for the
  active gateway connectors into `connector-smoke.json`.
- Keep smoke probes focused on the app's active connectors (Pinecone, Deepgram,
  Fireworks, WorkOS, Sprite gateway); unused catalog providers are out of scope.
- Known path risks to verify on first live connector: Pinecone index host
  resolution through the gateway base URL, Deepgram `/v1/listen` params.

## Sprite 2 operational notes

- Services do not keep a sprite awake; use `sprite-env keep-awake --for ...`
  for long jobs or rely on the service's HTTP auto-start on request.
- Digest schedule: `.github/workflows/digest-cron.yml` POSTs
  `/automation/digest` daily (unattended wake; demo namespace is read-only
  and safe to trigger publicly). If a GitHub secret `MC_OWNER_TOKEN` is set,
  the workflow instead posts `/owner/notifications/digest` with that token for
  owner pending-proposal, expiring-memory, and stale-passport reminders.
  Sprites have no cron — an in-sprite sleep loop would not run while the
  Sprite is suspended.
- Checkpoint before risky changes: `sprite checkpoint create -s memory-customs`.
