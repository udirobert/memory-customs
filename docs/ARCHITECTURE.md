# Architecture

Memory Customs is a FastAPI + SQLite personal memory runtime with a
server-rendered control room and a small set of derived integrations. The
canonical ledger is the source of truth; models and search indexes are
proposal/derived layers only.

## Trust boundary and invariants

1. **Scan before model exposure.** Text is scanned before extraction; voice is
   transcribed first, then scanned. Scan verdicts are trusted only when their
   Ed25519 signature verifies against the scanner's published key — an
   unsigned or invalidly-signed verdict is an integrity failure and the
   pipeline fails closed exactly as if the scanner were unavailable (the
   unsigned-by-construction test double used in offline tests is exempt and
   never wired into production).
2. **Quarantine stops the line.** Quarantined input never reaches extraction or
   memory; it produces incident metadata and a blocked wall entry only. The raw
   payload is scrubbed at scan time — at rest, a quarantined input keeps only
   its content hash and, for wall-eligible attack sources, the moderated public
   excerpt captured at scan time. Non-quarantined inputs are rewritten to the
   scan-normalized safe text extraction actually used, so approval revalidation
   and extraction always read one canonical representation.
3. **Model proposes; policy and owner decide.** The LLM never writes memory.
4. **Exact evidence is mandatory.** Every draft quotes an evidence span from
   scanned text.
5. **No command persistence.** Imperatives, third-party directives, secrets,
   and credentials are rejected or normalized for owner review. Credential
   detection covers modern provider shapes (OpenAI/Anthropic project keys,
   GitHub tokens and fine-grained PATs, AWS access key ids, Slack tokens,
   Google API keys, Stripe live keys, npm/Hugging Face tokens, JWT shapes,
   SendGrid keys) alongside legacy forms, in both claims and evidence spans.
6. **Contradictions are review work.** A conflicting draft routes to
   contention review; the owner chooses supersede or reject. The separate
   disclosed visitor rehearsal lane may auto-supersede only when explicit
   replacement language or a stable first-person attribute-slot correction
   resolves exactly one low-risk conflicting memory in that visitor's own
   isolated namespace; ambiguous conflicts remain review work.
7. **Recall shows provenance.** Answers/candidates carry evidence, receipt
   hashes, source hashes, scan IDs, and approval time where applicable.
8. **Owner approval lock is always on.** Agents can request; they cannot
   approve, commit, or delete. Two separate, narrow, owner-configured opt-in
   policies are the only disclosed exceptions. `owner-low-risk-preference@v1`
   may auto-commit owner-authored, low-sensitivity preferences (source
   `agent-chat` or `voice-note`, no conflict, duplicate, or sensitive/standing
   wording). `visitor-low-risk-memory@v2` may auto-commit only direct
   visitor, low-sensitivity first-person fact/preference drafts in an isolated
   `visitor-*` namespace, and may supersede exactly one conflict only with
   explicit replacement language or a stable attribute-slot correction.
   Receipts and ledger events name the relevant
   `policy-engine:…` actor, never the owner, visitor, or an agent; both
   policies are off by default, owner-controlled, and any committed memory can
   still be forgotten.
9. **Fail closed on verification.** Revoked, expired, stale, or tampered
   passports/receipts withhold claims and evidence.
10. **Namespace isolation.** Anonymous traffic writes only to its visitor
    namespace or `demo`; owner data and other visitor namespaces require owner
    auth. Attack drills are forced to `lab` and scanner-passed residue is
    auto-rejected before any review queue.
11. **Forget removes content.** Forgetting purges the memory claim, evidence,
    candidate text, and any raw input no other live draft/memory depends on.
    IDs, hashes, approval metadata, and a tombstone stay auditable. New memory
    commit events record content hashes, not plaintext claims/evidence.
12. **Least-exposure operations.** Account emails stay out of auth events and
    ledger views; session-cookie writes reject cross-site origins; public AI
    routes have tighter per-route limits; responses carry browser security
    headers.
13. **Feedback tunes ranking only.** Owner source-relevance ratings are stored
    with a question hash and derived terms (never the raw question), append a
    `memory.feedback` ledger event, and only adjust future recall ordering.
    Feedback never edits or deletes memory; forgetting a memory removes its
    feedback rows.

## Core flow

```text
input (text / voice) or agent draft
  → scan (Elcaro, signed verdict + content hash)
  → extraction (configurable proposal lane: Fireworks, localhost Minico,
    or deterministic heuristic fallback) [safe/caution only]
  → deterministic policy validation (evidence span, no commands/secrets)
  → attack source? force lab namespace + auto-reject residue (never queued)
  → draft candidate in SQLite + deterministic review-assistant annotation
    (recommendation, provenance risk, conflict diff; no model call)
  → owner approval queue (approve / reject / supersede)
    — or an explicitly enabled narrow delegated policy commits as policy-engine@vN
  → canonical ledger memory + hash-chained events (approval returns here)
  → Pinecone derived semantic index, optional Omega Memory mirror, and the
    redacted Convex public-audit projection as best-effort follower exports
    (derived, non-authoritative; never block the approval response)
  → recall / receipts / passports / reminders
```

## Components

- **Application** (`src/memory_customs/app.py`): FastAPI routes for intake,
  chat, review, recall, agent access, passports, notifications, demo drills,
  and WorkOS auth callbacks.
- **Store** (`store.py`): SQLite ledger, hash-chained events, memories,
  candidates, inputs, grants, sessions, passports, settings, source feedback.
- **Scanner** (`scanner.py`): Elcaro HTTP scanner with signed verdict checks;
  static scanner for offline tests.
- **Extraction** (`extraction.py`): configurable proposal lanes for the
  connector-backed hosted model or a pinned open-weight Minico model served on
  localhost, with deterministic heuristic fallback; proposals only. A narrow
  deterministic whitespace-alignment step can repair newline copying drift,
  but punctuation/case/word order must match uniquely and policy still requires
  the final span to be an exact substring. Extraction engine, model, latency,
  fallback state, and whitespace-alignment provenance are returned with intake
  and persisted on each candidate so review cards and audit events can show
  which lane proposed a draft.
- **Policy** (`policy.py`): deterministic validation, contradiction subject
  keys, sensitivity and imperative checks.
- **Review assistant / delegated policies** (`review_assistant.py`): deterministic
  queue annotations (recommendation, provenance risk, conflict diff) plus the
  narrow opt-in `owner-low-risk-preference@v1` and
  `visitor-low-risk-memory@v2` eligibility rules. No model calls; never
  changes the owner approval lock or grants write access outside each policy's
  disclosed lane.
- **Recall** (`memory_query.py`): lexical + optional Pinecone semantic recall
  joined to active ledger memories only.
- **Deterministic seals** (`seal.py`): hex-derived visual fingerprint rendered
  as SVG for memory cards, downloaded receipts, and verification pages, and as
  a dependency-free 1200×630 PNG share card for receipt link previews. The
  seal never participates in verification; the receipt hash and ledger do.
- **Recall tuning** (`recall_tuning.py`): owner-only, bounded ranking settings
  (`feedback_weight`, `recency_weight`, `expiry_penalty`, `semantic_weight`)
  stored in settings with a version and one `memory.recall_tuning.updated`
  ledger event per changed save. Preview is always a dry run. Scan, policy,
  and the approval lock remain outside this module.
- **Receipts** (`receipts.py`): proof generation and verification for memories
  and ledger state; verifies the recorded approver (`owner`, `demo`, or
  `policy-engine:…`) against the committed event and shows it on the receipt.
- **Passports** (`passport.py`): Ed25519 issuance, verification, state checks,
  timeline, and owner-list status.
- **Agent access** (`agent_access.py`): scopes, token hashing, MCP tool schema.
- **Notifications** (`notifications.py`): owner reminders and digest from
  pending drafts, expiring memories, paused controls, and stale passports.
- **Automation** (`automation.py`): digest events for scheduled/unattended
  wakeups.
- **Gateway connectors** (`gateway.py`, `deepgram.py`, `fireworks.py`,
  `pinecone_index.py`): credentials injected by the Sprites gateway.
- **Omega Memory mirror** (`omega.py`, `integrations/omega-memory/bridge.mjs`):
  optional, operator-enabled local sidecar using the open-source
  `@future-agi/omega-memory` file store. It receives only approved memory rows
  after canonical commit, marks superseded versions inactive, and propagates
  forgetting through Omega's verifiable deletion receipts. It is derived and
  encrypted at rest; SQLite remains canonical and bridge failure never changes
  a memory decision.
- **Convex public-audit projection** (`convex_projection.py`, `convex/`):
  optional derived realtime transparency feed. The service follower reads
  canonical ledger rows in row order, keeps a local cursor, rebuilds each
  exportable event field by field, and posts bounded batches to an
  authenticated Convex HTTP action. Convex stores only synthetic `demo` and
  attack-`lab` outcomes, hashes, counters, timing, and exporter status; public
  queries power the control-room live panel. Raw input, claims, evidence,
  owner/visitor memory, quarantined text, unapproved drafts, credentials, and
  caller-controlled rejection text are not projected. Export failure is
  recorded in health/status and never changes a canonical memory decision;
  duplicate retries are idempotent by canonical event id.
- **Minico client** (`minico.py`): localhost OpenAI-compatible inference client
  for the optional open-weight extraction lane. It carries no provider credential
  by default and returns failure rather than bypassing deterministic validation.
- **WorkOS** (`workos.py`): owner sign-in allowlist and session bootstrap.

## Canonical vs derived state

| Data | Authority | Rebuildable? |
| --- | --- | --- |
| Memories, inputs, drafts, events | SQLite ledger | No — canonical |
| Source relevance feedback | SQLite ledger (`memory_feedback` + events) | No — canonical |
| Receipts | Ledger proof computed from memory/events | Recomputable |
| Memory passports | Stored signed bundle + live ledger check | Bundle stored; status live |
| Agent keys | Token hash + metadata in ledger | Raw token never stored |
| Pinecone vectors | Derived semantic recall index | Yes |
| Omega Memory file | Derived approved-memory mirror | Yes as runtime state; active rows can be rebuilt from canonical memory if needed, but no automatic replay tool is claimed |
| Convex projection rows | Derived redacted public audit/realtime feed for demo/lab facts | Yes — can be cleared and replayed from canonical ledger rows |
| Reminders/digest | Derived from ledger state | Yes |
| Owner digest events | Ledger event with counts/chars only | Append-only evidence |

## Passport states

`active` (verified), `stale` (signature valid, a claim no longer matches live
ledger), `expired` (past window), `revoked` (owner revoked), `invalid`
(signature/bundle/issuer mismatch). All non-active states withhold claims.
Owner lists use the same computation as public verification.

## Agent access and preview

Agent keys carry scopes (`recall`, `propose`, `verify`, `forget`). Direct REST
and MCP calls write hash-chained access events. The owner-only
`POST /agent/preview` dry-runs each action without calling the scanner, writing
an access event, queueing a draft, changing memory, or writing a receipt. It
reports allowed/refused reasons and the exact owner approval step.

## Security posture

- Synthetic data only; no anonymous uploads or outbound actions.
- Owner routes require WorkOS session or `X-Owner-Token`.
- Anonymous traffic is namespace-confined and rate-limited; public attacks,
  AI intake/chat, and audio uploads use separate tighter per-IP buckets. The
  in-memory limiter is pruned so stale client keys do not grow without bound.
- Quarantined wall entries initially publish scan metadata only. Moderated
  attack excerpts require an explicit inspect action, and the lab warns that
  submitted attack excerpts may appear publicly.
- The Convex projection is a one-way redaction boundary: only rebuilt demo/lab
  governance facts leave the canonical service. Owner and visitor namespaces
  are excluded even when their events are hash-chained in SQLite.
- Session tokens are stored only as hashes; expired sessions are pruned on
  startup and login. Session-cookie writes with cross-site `Origin`/`Referer`
  or `Sec-Fetch-Site: cross-site` are refused.
- Responses set `X-Content-Type-Options`, `Referrer-Policy`, frame-ancestors,
  `Permissions-Policy`, and HSTS headers. Public verification routes fail closed.
- Passport issuer key lives beside the ledger on the persistent Sprite disk
  and never leaves the server.
- **Legacy privacy note:** `memory.committed` events written before the slim
  payload change may still contain claim/evidence in the raw append-only event
  row. They are hidden from ledger UI/API responses and receipts keep verifying;
  byte-level erasure of those legacy rows requires an explicit chain re-anchor.
