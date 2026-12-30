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
  recommendations/risk/conflict diffs, committed memories, audit events.
- "Run attack drill" (or `POST /demo/attack`) — hostile invoice fixture →
  Elcaro signed scan → `quarantined` or auto-rejected in the `lab`
  namespace; zero candidates reach any review queue.
- `POST /intake/text` with any note → Deepgram-free text path: signed scan →
  Fireworks LLM extraction → deterministic policy → pending candidates.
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
  ledger head. Persisted without owner approval so far: **0**.
- Your visit starts with your own empty agent (per-visitor namespace) —
  tell it one true thing about your Christmas (type it, or 🎤 push-to-talk),
  approve it, ask it back. Then look at **“What I know about you”** on the
  page and reload: the agent welcomes you back with what it kept.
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

## 4. Connector evidence

`GET /health` reports live connector status: `pinecone`, `deepgram`,
`fireworks`, `workos`, `sprite`, plus `scanner_online` for the Elcaro scan
boundary. When Elcaro is unreachable, health reports `status: degraded`, the
control room's status rail says so, and intake/corrections fail closed rather
than skipping the scan. `deploy/sprites/connector-smoke.json` records the
verified active-connector round-trips (Pinecone upsert/query/delete, Deepgram
transcription, Fireworks chat, WorkOS configuration) with tokens redacted. The
smoke script deliberately probes only the connectors this app uses.

## 5. What to look for

- Quarantined input never reaches extraction (`candidates: []` on attack).
- The LLM proposes; deterministic policy decides; the owner approves.
  Nothing becomes recallable memory without all three.
- Superseded/expired memories are filtered from recall even if their
  Pinecone index entries still exist — the ledger is the source of truth.
- Anonymous users are confined to the `demo` namespace or their own
  visitor namespace; anonymous `GET /memory` cannot enumerate owner or other
  visitors' memories, and owner endpoints require `X-Owner-Token`.
- Quarantined wall rows redact links/emails/numbers or withhold abusive text,
  and public attack endpoints enforce a separate per-IP rate limit.
