# Glossary — canonical Memory Customs vocabulary

This is the single source of truth for docs, UI labels, tests, and API
descriptions. When a term changes here, update the UI copy map in
[UI_GUIDE.md](UI_GUIDE.md) and the affected screens.

## Core terms

| Term | Meaning | UI label | API/code terms |
| --- | --- | --- | --- |
| **Owner** | The person whose memory is governed; allowed to approve, reject, forget, issue keys, issue passports, and opt into the narrow delegated low-risk preference policy | Owner | `owner_namespace`, `X-Owner-Token`, WorkOS session |
| **Visitor** | Anonymous caller confined to their own namespace or the shared `demo` namespace | Visitor / demo | `visitor-…`, `demo_namespace` |
| **Agent key** | Scoped, expiring, revocable bearer credential for an agent | Agent key | `agent_grants`, `grant_id`, `mc_agent_…` token |
| **Scope** | One capability granted to an agent key | `recall`, `propose`, `verify`, `forget request` | `scopes`, `grant` |
| **Namespace** | Isolation boundary for memories and keys | namespace | `owner`, `demo`, `visitor-…`, `lab`, custom namespaces |
| **Lab namespace** | `lab` is where attack drills and bounty attempts land; scanner-passed attack residue is auto-rejected and never enters a review queue | lab / Test queues | `lab_namespace`, `MC_LAB_NAMESPACE`, `lab` |
| **Memory** | Owner-approved durable claim in the canonical ledger | Memory | `memories`, `memory_id` |
| **Claim** | The plain-language statement that can be recalled | Claim | `claim` |
| **Evidence span** | Exact quoted text from the scanned input that supports a claim | Evidence | `evidence_span` |
| **Receipt** | Ledger-backed proof of a memory and its read/verification history | Receipt | `/receipt/{memory_id}`, `receipt_hash` |
| **Ledger** | Hash-chained append-only event + memory store; source of truth | Ledger | `events`, `verify_chain()` |
| **Draft** | A proposed memory that crossed scan and extraction but is not memory yet | Draft | `candidate`, `proposal`, `pending_candidates` |
| **Review queue** | Owner workspace where drafts wait for approval or rejection; owner tab defaults to the `owner` namespace | Review / Review drafts | `/memory/pending`, `/memory/candidates/...` |
| **Review assistant** | Deterministic annotation on each draft: suggested recommendation, provenance risk with reasons, conflict was/now diff, and policy eligibility. Not a model call and not an approval | Review assistant | `review_assistant.py`, `CandidateOut.review` |
| **Test queues** | Explicit owner view of demo, visitor, and legacy lab-namespace drafts; new attack drills are auto-rejected before queueing | Test queues | `/?queue=test`, `/memory/pending?namespace=test` |
| **Attack-drill residue** | Scanner-passed attack fixture candidate that is auto-rejected in the lab namespace with an audit event instead of entering review | ATTACK FIXTURE / auto-rejected | `attack_residue`, `candidate.auto_rejected`, `lab` |
| **Batch rejection** | Reject multiple duplicate or legacy attack-fixture drafts in one idempotent action | Reject duplicates / Reject fixture / Reject attack fixtures | `POST /memory/candidates/batch-reject` |
| **Contradiction review** | A draft that conflicts with an active memory; owner decides supersede or reject | Contradiction | `contradiction_review`, `supersedes` |
| **Approve** | Owner action that commits a draft as memory; the recorded approver is `owner` (or `demo` in the demo namespace) | Approve | `/approve`, `approved_by` |
| **Delegated owner low-risk policy** | Opt-in owner policy (`owner-low-risk-preference@v1`, default off) that auto-commits only owner-authored, low-sensitivity preference drafts from chat/voice with no conflict, duplicate, or sensitive/standing wording. Receipts and ledger events name the policy engine, not the owner | Auto-approve low-risk owner preferences | `auto_approve_owner_low_risk`, `policy-engine:owner-low-risk-preference@v1`, `memory.controls.updated` |
| **Delegated visitor low-risk policy** | Separate opt-in demo/judge policy (`visitor-low-risk-memory@v2`, default off) that auto-commits only direct visitor, low-sensitivity first-person fact/preference drafts in an isolated `visitor-*` namespace. Explicit replacement language or a stable attribute-slot correction may supersede exactly one conflicting memory; ambiguous, third-person, sensitive, duplicate, shared-namespace, standing-instruction, or unsafe cases still wait or reject | Auto-approve low-risk visitor memory | `auto_approve_visitor_low_risk`, `policy-engine:visitor-low-risk-memory@v2`, `memory.controls.updated` |
| **Reject** | Owner action that discards a draft without creating memory | Reject | `/reject` |
| **Forget** | Owner-confirmed removal from recall and active storage; claim, evidence, draft text, and unshared raw input are purged, while IDs, hashes, metadata, and a tombstone remain auditable | Forget | `/memory/{id}/forget`, `memory.forgotten` |
| **Supersede** | Replace an active memory with a newer approved claim; old claim is withheld | Superseded | `superseded_by`, `memory_superseded_event` |
| **Memory passport** | Signed, point-in-time export of owner-approved claims for public verification | Memory passport | `mc-passport/1`, `passport_id`, `/passport/{id}` |
| **Guardrails** | Global owner controls: approval lock, proposal pause, opt-in owner/visitor delegated low-risk policies, default retention, default namespace, export | Guardrails | `/memory/controls`, `/memory/export` |
| **Reminders** | Owner-only attention items for pending drafts, expiring memories, paused controls, stale passports | Reminders & digest | `/owner/notifications` |
| **Digest** | Human-readable summary of owner reminders; optionally recorded as a ledger event | Owner digest | `/owner/notifications/digest` |
| **Blocked by scan** | Input quarantined at the scanner boundary; never reaches extraction | Blocked by scan | `quarantined`, `quarantine` |
| **Agent action log** | Owner-visible hash-chained log of agent recalls, proposals, verifications, and forget requests | Activity | `agent_access_log`, `/agent/access-log` |
| **Run trace** | Collapsible display of the real steps a chat turn took, with elapsed time and API-derived values; live steps stream from `/agent/chat/stream` before collapsing | Run trace | `/agent/chat` response fields (`kind`, `short_answer`, `intake`, `memories`, `no_save`, `feedback`) |
| **Deterministic seal** | Visual fingerprint drawn from a receipt or source hash; identical on memory cards, receipts, verification pages, and the share card, but never a substitute for hash or ledger verification | Customs seal | `seal.py`, `/seal/{seed}.svg`, `/receipt/{id}/og.png` |
| **Recall tuning** | Owner-only bounded ranking settings (feedback, recency, expiry penalty, semantic weight) with dry-run preview and versioned ledger saves; scan, policy, and approval remain untunable | Recall tuning | `/memory/recall-tuning`, `/memory/recall-tuning/preview`, `memory.recall_tuning.updated` |
| **Agent handoff** | Public plain-text manifest plus copyable coding-agent prompt, curl example, and MCP config; no existing key is ever shown | Copy for your coding agent | `/llms.txt`, `#access-handoff` |
| **Ask without saving** | Ask-only chat mode: questions read approved memory; notes are not scanned, drafted, or saved, and no event/raw input is written | Ask without saving | `ChatRequest.no_save`, `ChatResponse.no_save`, `mc-nosave` |
| **Source relevance feedback** | Owner rating (`relevant` / `not_relevant`) on a cited memory for a question; persisted in the ledger and used to tune future recall ranking without editing memory. Inspect persisted ratings and demoted sources in the Memories workspace or through `GET /memory/feedback` | Helpful / Not relevant, Source feedback history | `FeedbackRequest`, `GET /memory/feedback`, `POST /memory/{id}/feedback`, `memory_feedback`, `memory.feedback` |
| **Streaming step progress** | Server-sent `step` events emitted as real chat pipeline stages complete, followed by `result` and `done` | Inspecting | `/agent/chat/stream`, `text/event-stream` |
| **Context card** | Compact card under an agent reply showing a cited approved memory or drafted claim, with source-level actions | Agent context | `ChatResponse.memories`, `IntakeResponse.candidates` |
| **Inline decision** | Approve or reject a pending draft directly from its chat context card; conflict drafts show a Was/Now diff with Replace, Keep both, and Reject inline | Approve / Reject / Replace / Keep both | `/memory/candidates/{id}/approve`, `/reject` |
| **Correction draft** | Scan- and policy-checked draft created from a corrected claim; tied to the target memory and requires owner approval with supersede | Correct | `/memory/{id}/correct`, `candidate.correction`, `conflict_ids` |
| **Records view** | Sortable table view of approved memories alongside the grouped card view | Records | `#memrecords`, `mc-memview` |

## Agent scopes

These descriptions are canonical and mirror `agent_access.SCOPE_NOTES`:

| Scope | Canonical description |
| --- | --- |
| `recall` | read approved memories (with receipts) |
| `propose` | send notes to the owner's approval queue |
| `verify` | check a receipt against the ledger |
| `forget` | request that the owner forget a memory |

`propose` and `forget` are requests, not commits. The owner approval lock is
always on; an agent cannot approve, commit, or delete memory.

## Passport and key states

| State | Meaning | Tone |
| --- | --- | --- |
| **active** | Valid, in date, signature and live claims verified | ok |
| **stale** | Signature valid but a covered claim was forgotten, superseded, expired, or otherwise no longer matches the ledger | warning |
| **expired** | Past its validity window; all claims withheld | warning |
| **revoked** | Owner revoked it; all claims withheld | danger |
| **invalid** | Signature, bundle hash, or issuer key did not verify; all claims withheld | danger |

For passport state badges, use the shared status macro from
`templates/_macros.html` rather than hand-writing badge classes.

## Copy rules

1. **Plain outcome first, metaphor second.** "Draft waiting for approval"
   before "crossed the border"; "Blocked by scan" before "Naughty list".
   Keep `owner`, `demo`, and `policy-engine:…` approver labels distinct; an
   auto-approved memory is never described as owner-stamped.
2. **Draft, not proposal/candidate, in owner UI.** API names may stay
   `candidate`/`proposal`; the UI translates them to **draft**.
3. **Agent key is the credential; grant is the API record.**
4. **Memory passport** is the product noun; "signed passport" is the act/state.
5. **Issue fresh passport** is the refresh action everywhere.
6. **Guardrails** is the global-settings destination; individual controls keep
   their concrete names (approval lock, pause agent drafts, retention,
   namespace, export).
7. **Never show hidden content in errors.** Refusals say why without echoing
   withheld claims, other namespaces, or pending draft text.
