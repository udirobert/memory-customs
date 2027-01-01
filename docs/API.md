# API reference

The live service is <https://memory-customs-b3xki.sprites.app>. Responses are
JSON unless noted. Owner routes require either a WorkOS owner session cookie or
`X-Owner-Token`; agent routes require `Authorization: Bearer mc_agent_…`.
Public verification routes fail closed and withhold claim text when invalid.

## Health and pages

- `GET /health` — service and connector availability, including a live
  `scanner_online` probe of Elcaro (`status` is `degraded` when it is down;
  intake and corrections fail closed rather than skipping the scan). Also
  reports whether the derived Convex projection is configured plus cursor,
  last-success, and bounded error metadata; never returns the export secret.
- `GET /` — control room (HTML; visitor/owner data scoped by auth).
- `GET /favicon.svg`, `GET /og.png`, `GET /static/{name}` — static assets.
- `GET /llms.txt` — plain-text handoff for a coding agent (base URL, auth,
  scopes, endpoints, and the owner-approval rules).
- `GET /seal/{seed}.svg` — deterministic visual seal derived from a receipt or
  source hash; the same seed always draws the same mark.
- `GET /receipt/{memory_id}` — public receipt verification (JSON by default,
  HTML with `Accept: text/html`). Includes `approved_by` (`owner`, `demo`, or
  `policy-engine:owner-low-risk-preference@v1`, or
  `policy-engine:visitor-low-risk-memory@v2`) and the matching HTML copy.
- `GET /receipt/{memory_id}/og.png` — deterministic 1200×630 share card with
  the receipt's seal; the claim is shown only while the receipt is active and
  verified, and is withheld for forgotten, superseded, expired, or unverified
  receipts.
- `GET /passport/pubkey` — current Ed25519 issuer key metadata.
- `POST /passport/verify` — offline-style bundle signature check.
- `GET /passport/{passport_id}` — authoritative live passport verification
  (JSON or HTML; `?format=json`).
- `POST /passport` — issue a memory passport (owner).
- `GET /passports` — owner passport list with live status (owner).
- `GET /passports/{passport_id}/bundle` — re-download signed bundle (owner).
- `POST /passports/{passport_id}/revoke` — revoke passport (owner).

## Intake, chat, and review

- `POST /intake/text` — scan, extract, and draft candidates. At rest the
  input never keeps raw bytes beyond the scan: passing inputs are rewritten
  to the scan-normalized text extraction used; quarantined inputs are
  scrubbed (wall-eligible attack sources keep only a moderated excerpt).
  Any attack source label (`attack-matrix:*`, `bounty-live-attack`,
  `canned-attack-fixture`) is forced into the `lab` namespace and its
  scanner-passed candidates are auto-rejected as attack-drill residue;
  nothing reaches a review queue.
- `POST /intake/audio` — transcribe, scan, extract, and draft candidates.
- `POST /agent/chat` — deterministic classify/answer; notes enter intake.
  With `no_save: true` (ask-only), questions answer from approved memory and
  notes are returned without scanning, drafting, or saving; nothing is logged
  to the ledger or stored as raw input. Question responses include `feedback`
  with any persisted source-relevance verdicts applied to cited memories.
  Every response includes `short_answer` for the structured answer card;
  drafted conflict candidates include `conflict_ids` and `conflicts` so the
  UI can show a was/now diff with inline Replace, Keep both, and Reject.
  Candidates also carry `review` annotations and `auto_approved: true` when
  committed under an explicitly enabled delegated low-risk policy; the chat
  reply names the policy actor instead of claiming an owner stamp.
- `POST /agent/chat/stream` — server-sent events for the same chat request:
  `step` events as real pipeline stages complete, one `result` event with the
  `ChatResponse` shape, then `done`; failures emit `error` then `done`.
- `POST /memory/{memory_id}/feedback` — owner/namespace-authorized rating
  (`relevant` or `not_relevant`) for a cited active memory, with optional
  `question`. Stores only a question hash and derived terms plus a
  `memory.feedback` ledger event; adjusts later recall ranking for the same or
  similar questions and never edits or deletes the memory.
- `GET /memory/feedback` — inspect persisted source-relevance feedback.
  Owner callers may pass `namespace` (or omit it for all namespaces);
  anonymous callers are confined to their own visitor namespace or the shared
  demo namespace. Optional `verdict` filters `history`; `demoted` lists every
  `not_relevant` rating with the source claim, derived question terms, question
  hash, timestamp, and active status. Never returns raw question text.
- `GET /agent/profile` — memory profile summary for caller namespace.
- `GET /partials/memories` — HTML fragment re-render of the "What I know
  about you" desk panel for the caller's namespace, used by the control room
  to refresh the desk live after a policy save lands mid-chat. Scoped exactly
  like `/agent/profile`: anonymous callers see only their own visitor
  namespace or the shared demo namespace.
- `GET /memory` — active memories for caller scope.
- `POST /memory/query` — recall with provenance (lexical + Pinecone semantic
  + Omega Memory semantic passes, all joined back to active canonical
  memories). When the Omega mirror is enabled, memories it independently
  retrieved for the question carry `omega_corroborated: true` and
  `omega_score`; stale Omega entries are dropped at the canonical join.
- `GET /memory/pending` — pending drafts in caller scope. Owner callers
  default to their `owner` namespace; pass `namespace=test` for the demo,
  visitor, and lab test queues, or an explicit namespace. Each draft includes
  `namespace`, `source_label`, `author_type`, `attack_fixture`, `provenance`,
  `duplicate_count`, and `review` — a deterministic review-assistant annotation
  with `recommendation` (`approve` / `review` / `reject`), `label`, `reason`,
  `provenance_risk` (`low` / `medium` / `high`), `risk_reasons`,
  `conflict_diff` (`was` / `now` per conflicting memory), and `policy`
  eligibility metadata. `queue_groups` groups duplicate claims and any legacy
  attack fixtures for batch review. New attack drills are auto-rejected before
  this endpoint.
- `POST /memory/candidates/batch-reject` — reject up to 200 drafts in one
  call (`candidate_ids`). Returns `rejected_ids`, `already_rejected`, and
  `skipped` entries; unauthorized or missing drafts are reported as
  `unavailable` without revealing cross-namespace data. Repeating a decision
  is idempotent and appends no duplicate ledger event.
- `POST /memory/candidates/{candidate_id}/approve` — approve a draft. The
  response returns as soon as the memory and receipt events commit to the
  ledger: `{memory_id, receipts: [], indexing: "queued"}`. Semantic index
  export runs as a best-effort background task; repeating approval returns
  the existing memory with `already: true`. The committed memory records
  `approved_by` (`owner` or `demo`), and the ledger event carries the same
  actor.
- `POST /memory/candidates/{candidate_id}/reject` — reject a draft. Repeating
  rejection returns `already: true` with no duplicate ledger event; an
  approved draft cannot be rejected (`409`).
- `POST /memory/{memory_id}/forget` — owner forgets a memory: purges claim,
  evidence, draft text, and unshared raw input; keeps IDs, hashes, approval
  metadata, the frozen receipt hash, and an audit tombstone. Derived-index
  deletion runs in the background. When the optional Omega mirror is enabled,
  verifiable Omega erasure of the active memory and its superseded chain also
  runs as a derived best-effort background task.
- `POST /memory/{memory_id}/correct` — owner creates a correction draft for an
  active memory. The corrected claim crosses scan and policy, is forced into
  `contradiction_review` with the target memory in `conflict_ids`, and changes
  nothing until approved with `supersede={memory_id}`. Rejects unchanged or
  empty claims, inactive memories, and quarantined/policy-rejected text.
- `GET /events` — ledger events (owner); public visitors receive only
  attack/quarantine events. Account emails and committed claim/evidence content
  are redacted from the response.

## Guardrails and owner reminders

- `GET /memory/controls` — read owner guardrails + stats (owner). Controls
  include `pause_agent_proposals`, `auto_approve_owner_low_risk` (default off),
  `auto_approve_visitor_low_risk` (default off), `default_retention_days`,
  `default_agent_namespace`, and `approval_required`.
  Stats include `owner_approved_count`, `owner_stamped_count`, and
  `policy_approved_count`.
- `POST /memory/controls` — update approval lock/pause/retention/namespace
  and the opt-in delegated low-risk policies (owner). When the owner policy
  is enabled, only owner-authored, low-sensitivity preference drafts from
  `agent-chat` or `voice-note`, with no conflict, duplicate, or
  sensitive/standing wording, are auto-committed by
  `policy-engine:owner-low-risk-preference@v1`. When the separate visitor
  rehearsal policy is enabled, only direct visitor, low-sensitivity
  first-person fact/preference drafts in an isolated `visitor-*` namespace are
  auto-committed by `policy-engine:visitor-low-risk-memory@v2`; explicit
  replacement language or a stable attribute-slot correction may supersede
  exactly one conflicting memory, while ambiguous conflicts, third-person or
  sensitive content, shared/demo namespaces, duplicates, standing instructions,
  and unsafe wording still wait or reject. The ledger records the policy actor
  and version; the owner can disable either policy or forget any committed
  memory.
- `GET /memory/recall-tuning` — read bounded recall ranking controls, defaults,
  bounds, current version, and ledger history (owner).
- `POST /memory/recall-tuning` — save a complete bounded tuning version. Only
  `feedback_weight` (0–1.5), `recency_weight` (0–0.5), `expiry_penalty`
  (0–0.3), and `semantic_weight` (0–0.6) are accepted; out-of-range values are
  rejected with 422. A changed save appends one
  `memory.recall_tuning.updated` ledger event; scan, policy, and the owner
  approval lock are never tunable (owner).
- `POST /memory/recall-tuning/preview` — dry-run the current and proposed
  ranking for a sample question. Returns `current`, `tuned`, and what moved,
  dropped, or entered; writes no memory, event, or policy (owner).
- `GET /memory/export` — export active approved owner memories (owner).
- `GET /owner/notifications` — owner reminders: pending drafts, expiring
  memories, paused controls, stale passports, and digest (owner).
- `POST /owner/notifications/digest` — refresh digest and append an
  `owner.notifications.digest` event containing counts only (owner).

## Agent keys and MCP

- `POST /agent/grants` — issue a scoped, expiring key; raw token shown once (owner).
- `GET /agent/grants` — list key metadata (owner).
- `POST /agent/grants/{grant_id}/revoke` — revoke a key (owner).
- `GET /agent/access-log` — recent agent read/action receipts (owner).
- `GET /memory/omega/status` — owner-only diagnostic counts for the optional
  Omega Memory mirror (`namespace` query parameter). Returns no memory content.
- `GET /memory/omega/search` — owner-only diagnostic search of active Omega
  mirror records (`namespace` and `text` query parameters). This is
  evidence/operations tooling only; canonical user-facing recall still reads
  the SQLite ledger.
- `POST /agent/preview` — dry-run recall, propose, verify, or forget for a key;
  never writes memory, access events, or receipts (owner).
- `POST /agent/recall` — recall approved memories with receipt.
- `POST /agent/propose` — propose a note through scan/extraction into drafts.
- `GET /agent/verify/{memory_id}` — verify a receipt in the key namespace.
- `POST /agent/forget/{memory_id}` — log a forget request; owner confirms.
- `POST /mcp` — MCP Streamable HTTP JSON-RPC 2.0 endpoint (`recall_memory`,
  `propose_memory`, `verify_receipt`, `request_forget`).

## Request hardening and limits

- `POST` requests are rate-limited per IP. Public attack endpoints use a
  separate stricter bucket (default 6/min); AI intake/chat/propose and audio use
  their own buckets (defaults 12/min and 3/min).
- Cookie-authenticated unsafe requests with a cross-site `Origin`/`Referer` or
  `Sec-Fetch-Site: cross-site` are rejected with `403`.
- Responses include nosniff, no-referrer, frame-ancestors `'none'`, restricted
  camera/geolocation permissions, and HSTS headers.

## Demo, automation, and auth

- `POST /demo/attack` — canned hostile fixture through the real pipeline;
  always lands in `lab`, and scanner-passed candidates are auto-rejected as
  attack-drill residue (never queued).
- `POST /demo/attack-matrix` — five-fixture defense-in-depth drill in `lab`.
  Rows report `namespace`, `candidates_drafted`,
  `candidates_auto_rejected_as_attack_residue`,
  `candidates_auto_rejected_by_policy`, and
  `candidates_reaching_owner_queue` (always `0` for new drills).
- `POST /demo/bounty` — public user-supplied attack in the `lab` namespace;
  scanner-passed residue is auto-rejected and never queued. Quarantined
  excerpts may be inspected publicly after moderation/redaction.
- `GET /demo/attack-sample` — explicitly requested synthetic hostile sample for
  the drill textarea. The initial control-room HTML does not embed the attack
  text; fetching this endpoint is a deliberate user action.
- `POST /demo/wall-excerpt/{input_id}` — explicitly inspect one moderated
  public-wall excerpt. Initial wall rows carry scan metadata only, so browsing
  agents do not receive ambient attacker-controlled instructions in the first
  HTML response.
- `GET /demo/scoreboard` — ledger-computed public scoreboard + chain head;
  includes `policy_approved_count` so policy-engine commits are countable.
- `POST /automation/digest` — digest for caller namespace; records digest event.
- `GET /auth/login`, `GET /auth/callback`, `GET /auth/logout` — WorkOS AuthKit
  owner sign-in flow. Auth ledger events record stable non-email identifiers;
  legacy email entities are redacted from API/UI responses.

## Error behavior

- `401` missing/invalid/revoked/expired agent key.
- `403` owner token required, missing scope, or out-of-scope namespace.
- `404` target not found in the caller/key namespace (never reveals cross-namespace data).
- `409` paused drafts or unavailable bundle/content.
- `422` validation errors.
- Verification failures fail closed: claims/evidence are withheld rather than
  partially trusted.
