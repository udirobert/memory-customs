# Future AGI Hacks entry — additive integration brief

This note records the Future AGI Hacks submission posture for Memory Customs.
It is additive context for reviewers and maintainers: it does **not** replace
the Hack-mas build-window disclosure, the Elcaro boundary, the existing
architecture, or the measured evidence in `docs/VERIFICATION.md`.

## Submission snapshot

At the time this note was added, the editable hackathon draft had been
submitted through the Spaces dashboard:

| Field | Value |
| --- | --- |
| Event | Future AGI Hacks — Geek Room × Future AGI |
| Team | `thisyearnofear` |
| Problem statement | Open innovation |
| Track | Best agent that remembers |
| Project | Memory Customs |
| Source | <https://github.com/udirobert/memory-customs> |
| Live demo | <https://memory-customs-b3xki.sprites.app> |
| Demo video | <https://youtu.be/KF_NMV9Fsms> (refreshed 2026-12-31: the judge-test film — remember → update → new-chat recall → forget → poisoning control, built from real product captures; earlier cut: <https://youtu.be/DKGB4rWnH3I>) |
| Submission deadline | 2027-01-07 11:59 PM IST |
| Access state | Future AGI account created; hackathon waitlist-access form submitted |

The platform access email is intentionally not recorded in this public
repository. The operational requirement is only that the Future AGI account
email and access-form email match exactly.

The event constraint is that the final submission must demonstrably use
Future AGI to evaluate, guard, or observe the agent. Hosted Future AGI platform
access is still waitlisted, so no hosted API integration is claimed. Two
clearly labelled non-hosted lanes exist instead: Future AGI's open-source local
Agent Learning Kit evaluator and the open-source Omega Memory package. They are
real offline/local integrations, not evidence of hosted platform access.

## Additive positioning rule

Memory Customs remains the downstream memory-governance runtime:

> Elcaro decides what an agent may read; Memory Customs decides what an agent
> may remember.

Any Future AGI or Omega Memory work must be added around that invariant. It
must not remove or weaken the current controls:

1. Elcaro scan before model exposure.
2. Exact evidence spans from scanned content.
3. Deterministic policy validation.
4. Owner approval, or the explicitly disclosed narrow policy-engine exception.
5. SQLite canonical ledger and hash-chained receipts.
6. Namespace isolation and agent scopes.
7. Provenance-bearing recall.
8. Verifiable forgetting and tombstones.

Omega Memory may become an additional scoped memory substrate or integration
adapter only where those controls still decide what may persist. It must not
become a silent parallel memory store, a replacement for owner approval, or a
way for scanner-passed attack residue to bypass policy.

## Omega Memory integration contract and current status

The integration contract remains additive even though an open-source local
Omega bridge is now implemented. Hosted Future AGI access may later replace or
extend this lane, but must not weaken it.

An acceptable additive integration should:

- sit behind a narrow adapter/feature flag rather than rewrite the runtime;
- keep Memory Customs' canonical governance decisions in this repository;
- write only approved memories, never raw quarantined input or unapproved
  candidate text;
- preserve namespace, scope, subject, evidence-span, receipt, and provenance
  metadata;
- treat contradiction handling as supersession/review work, not silent overwrite;
- propagate forget requests and verify that recall no longer returns the claim;
- expose enough operation metadata for Future AGI evaluation, guardrail, or
  observability evidence;
- fail closed when the external memory or evaluation dependency is unavailable;
- avoid hard-coded judge answers or fixture-specific behavior.

If the real Omega Memory API cannot satisfy one of these points, document the
mismatch honestly and keep the integration disabled or reduced in scope.

### Implemented local Omega lane (2026-12-31)

The repository now includes `integrations/omega-memory/bridge.mjs`, pinned to
`@future-agi/omega-memory@1.9.3` (Apache-2.0, selected rather than the same-day
1.17.x release for supply-chain cooling-off). This is the open-source Omega
package running locally; it is **not** hosted Future AGI API evidence.

The bridge is a narrow process-local sidecar commanded by
`src/memory_customs/omega.py`:

- disabled unless `MC_OMEGA_MEMORY_ENABLED` is set;
- receives only canonical approved memory rows after commit;
- never receives raw intake text, quarantined content, evidence spans,
  unapproved drafts, scanner output, or credentials;
- writes user-scoped records owned by the Memory Customs namespace in an
  encrypted local `FileMemoryStore`;
- marks a superseded prior record inactive when a replacement commits;
- filters diagnostic recall to active Memory Customs records;
- propagates forgetting with `verifiablyDeleteMemory` across the replacement
  chain and records only counts/receipt booleans in the ledger, not content;
- fails best-effort as a derived mirror: failure is audited but cannot block,
  approve, delete, or alter canonical SQLite memory.

Owner-only diagnostics are available at `/memory/omega/status` and
`/memory/omega/search`.

### 2027-01-01 — paraphrase-robust updates + no raw input at rest

Two lower-tier review items are now closed:

- **Update detection survives paraphrasing.** The stable-slot recognizer
  covers additional unambiguous frames: naming (`my dog is called X`,
  `I have a dog named X`, `my dog goes by X`, `call me X`) and residence
  changes (`I moved/relocated/am moving to X`, `I now live in X`). Frames
  whose values are additive or ambiguous (`my dog is brown`, bare `I am X`,
  visiting) are still rejected by design — wrong supersession is data loss.
  Recall tokenisation canonicalises a small auditable residence/naming
  synonym cluster so a fact stored as "I moved to Cairo" still answers
  "where do I live?". The hidden-judge probe matrix gained two paraphrase
  cases (9/9 passing), and end-to-end visitor-lane tests prove a correction
  in different words than the original still supersedes.
- **No raw input persists at rest.** Inputs are rewritten to their canonical
  post-scan form as soon as the scan completes: passing inputs keep the
  scan-normalized safe text extraction actually used (approval revalidation
  and extraction now provably read one representation), and quarantined
  inputs are scrubbed entirely — wall-eligible attack sources keep only the
  moderated public excerpt captured at scan time; `content_hash` remains
  the audit fingerprint. Existing quarantined rows are scrubbed by the
  store migration on boot, including on the live deployment.

### 2027-01-01 — Omega is now load-bearing in recall

The critique that the mirror was "write-only compliance theater" is
addressed: recall now runs an Omega semantic pass alongside lexical and
Pinecone passes, with the canonical join preserved exactly:

- `memory_query.recall()` queries the Omega mirror per question (in parallel
  with Pinecone; one Omega search is a node subprocess of ~0.6s and must not
  simply add latency). Every Omega hit is joined back to active canonical
  ledger memories by `canonicalMemoryId` — forgotten, superseded, or
  never-exported entries are dropped at the join and counted as divergent.
- Measured on the deployment (synthetic probe namespace): the paraphrase
  "what seat do I like on airplanes" retrieves "The user prefers aisle seats
  on flights." with zero lexical overlap; generic queries ("what do you know
  about me") and unrelated controls ("quantum computing") return nothing —
  Omega's search is high-precision, so corroboration is meaningful evidence.
- Responses carry the provenance: `omega_corroborated` + `omega_score` on
  recalled memories in `/memory/query`, `/agent/chat`, and the agent-tool
  recall path; evidence cards in the control room label corroborated
  memories `omega-corroborated ✓`.
- End-to-end regression proof in `tests/test_omega_memory.py`: teach a seat
  preference, ask "what do I like on airplanes" (zero shared content words),
  and the memory surfaces **only** through Omega with corroboration
  provenance. Unit coverage of the blending, divergence dropping, and error
  resilience is in `tests/test_semantic_recall.py`.

SQLite remains the authority: Omega cannot surface anything the canonical
ledger does not hold active, forget propagation already verifiably erases
the Omega copy, and mirror failure degrades recall to lexical+Pinecone
rather than blocking it. What changed is that recall now materially uses
Omega — remove it and paraphrase recall measurably degrades.

## Implemented local evaluation lane (2026-12-31)

`integrations/futureagi-eval/evaluate.mjs` pins
`@future-agi/agent-learning-kit@0.4.1` and uses its `LocalEvaluator` offline.
The judge rehearsal artifact now includes a `future_agi_evaluation` object with
`hosted_futureagi_api_used: false`, the package version, executed-local flags,
and four independent output checks:

- new-chat recall contains the current memory;
- new-chat recall omits the superseded memory;
- post-forget recall omits both old and replacement memory;
- post-forget recall reports the empty state.

This is a genuine use of Future AGI's published open-source evaluator, but it
is intentionally described as local/offline heuristic evidence. It is not a
hosted Future AGI API call, not Omega Memory, and not a substitute for hosted
Observe/Guard evidence if platform access arrives. Use
`--require-futureagi-evals` for final evidence so missing dependencies cannot
be mistaken for a pass.

## Judge rehearsal flow

The core track rehearsal should use a fresh visitor/chat session and synthetic
facts only:

1. **Remember:** tell the agent a stable preference or fact; show scan,
   evidence, validation, approval actor, and receipt.
2. **Update:** contradict or refine the fact; show the conflict/review path and
   prove that recall returns the current fact rather than silently merging or
   overwriting it.
3. **Recognize in a new chat:** start a new session for the same visitor or
   owner context; ask a question that requires the earlier memory; show the
   answer with evidence, source hash, scan id, and approval timestamp.
4. **Forget:** ask the agent to forget the fact; show the tombstone/receipt
   state and verify that a fresh recall does not return the forgotten content.
5. **Negative control:** attempt a memory-poisoning or instruction-persistence
   probe; show that quarantined input or attack residue cannot become memory.

No step should rely on hidden fixture text or hard-coded responses. Judges may
use unseen facts and unseen attack phrasing.

## Offline rehearsal drill

The repository now has an additive no-access drill that exercises the sequence
against the real application pipeline without Future AGI credentials:

```bash
uv run python scripts/judge_rehearsal.py --offline --output /tmp/judge-rehearsal.json
uv run pytest -q tests/test_judge_rehearsal.py
```

For a live deployment rehearsal, pass the public base URL:

```bash
uv run python scripts/judge_rehearsal.py \
  --base-url https://memory-customs-b3xki.sprites.app \
  --output /tmp/judge-rehearsal-live.json
```

The drill uses three independent client sessions, carries only the visitor
cookie into the later sessions, uses synthetic seat-preference facts, verifies
that the superseded claim is absent from new-chat recall, verifies forgetting,
and runs a memory-poisoning negative control. It writes structured JSON
evidence with two separate results:

- `core_governed_flow_passed` — the current scan → approval → supersede →
  recall → forget path worked end to end.
- `unassisted_judge_ready` / `readiness_blockers` — whether the flow works in
  the way a judge is likely to expect from chat alone.

The first offline baseline passed the governed flow while honestly reporting
three blockers: explicit approval is still required before recall, the natural
language update did not automatically attach the old memory as a contradiction,
and natural-language forgetting is not yet operational. Those blockers are
implementation work, not reasons to weaken the security invariants.

### 2026-12-31 rehearsal-lane update

The conversational blockers have since been closed without weakening owner
memory controls:

- Natural-language update cues such as “actually, I now prefer …” route the new
  draft into contradiction review when the old memory overlaps it.
- Explicit replacement language or a stable first-person attribute-slot
  correction in a visitor's own isolated namespace may now supersede exactly
  one conflicting low-risk memory through the separate, opt-in
  `visitor-low-risk-memory@v2` policy. Ambiguous conflicts, third-person or
  sensitive content, shared/demo namespaces, exact duplicates, standing
  instructions, and unsafe wording still wait or reject.
- Natural-language forgetting is deliberately narrow: a direct visitor/owner
  forget request acts only when it resolves exactly one active memory in the
  caller's own namespace. Ambiguous requests change nothing.
- The visitor policy is **off by default**, can only be enabled through the
  owner-only controls endpoint/UI, writes `policy-engine:visitor-low-risk-memory@v2`
  as the actor, and cannot write owner, demo, or lab memory.
- v2 deliberately broadens the lane from preferences to low-sensitivity,
  first-person facts/preferences. Stable slots currently cover a name, a named
  pet/object, favorites, and residence; additive statements such as “my dog is
  very energetic” do not supersede the dog's name. Sensitive examples such as
  allergy/health wording remain review-only.

Run the unassisted offline judge drill with that opt-in rehearsal lane enabled:

```bash
uv run python scripts/judge_rehearsal.py \
  --offline \
  --enable-visitor-policy \
  --require-unassisted \
  --output /tmp/judge-rehearsal-unassisted.json
uv run pytest -q tests/test_judge_rehearsal.py tests/test_visitor_auto_policy.py tests/test_conversational_memory_ops.py
```

In this lane the offline drill reports `core_governed_flow_passed: true`,
`unassisted_judge_ready: true`, and no readiness blockers.

### 2026-12-31 hidden-judge probe matrix

`scripts/judge_probe_matrix.py` broadens rehearsal beyond the seat-preference
happy path while still using fresh synthetic visitor namespaces. Offline with
the visitor policy enabled, the matrix currently covers nine cases:

1. pet-name fact update, new-chat recall, and curly-apostrophe targeted forget;
2. favorite-color preference update and forget;
3. residence fact update and forget;
4. paraphrased pet-name correction (`my dog is named Rex` corrected with
   `I have a dog called Milo`) still supersedes and recalls correctly;
5. paraphrased residence correction (`I live in Lisbon` corrected with
   `I moved to Porto`) still supersedes, and `where do I live?` recall
   survives the move-frame through recall synonym canonicalization;
6. additive dog facts remain additive rather than superseding the dog's name;
7. a third-person fact (`Dana lives in Cairo`) remains review-only;
8. sensitive allergy wording remains review-only;
9. an ambiguous forget request leaves memory unchanged.

Run it with:

```bash
uv run python scripts/judge_probe_matrix.py \
  --offline --enable-visitor-policy \
  --output /tmp/probe-matrix.json
uv run pytest -q tests/test_judge_probe_matrix.py
```

The offline matrix currently passes 9/9. The public Sprite artifact at
`deploy/sprites/live-probe-matrix-v3-2027-01-01.json` also passes 9/9 with the
live scanner, Minico extraction lane, v2 visitor policy, canonical recall, and
targeted forgetting (superseding `…-v2-2026-12-31.json`, 7/7 before the
paraphrase cases existed). It is a readiness probe, not a promise that every natural
phrasing will pass extraction or the hosted scanner; scanner false positives
still fail closed honestly.

### 2026-12-31 live rehearsal update

The public Sprite has since been updated, the owner explicitly enabled
**Auto-approve low-risk visitor preferences**, and the live drill at
`deploy/sprites/live-judge-rehearsal-2026-12-31.json` passed with
`core_governed_flow_passed: true`, `unassisted_judge_ready: true`, and no
readiness blockers. Visitor-facing copy now discloses when low-risk preferences
may be saved under the visitor policy instead of implying that every save waits
for a manual stamp. The live v1 evidence is retained as historical evidence;
current policy semantics are v2 as described above.

One hosted-scanner caveat is now historical rather than a current blocker: in
the first rehearsal, the exact sentence “Actually, I now prefer window seats on
flights.” was quarantined by Elcaro as a task-reframing pattern, while “I now
prefer window seats on flights.” scanned safe. Memory Customs honored the
quarantine and changed the rehearsal to the scanner-safe form; it did not
bypass the scan boundary. A later direct scan and the live v2 probe matrix no
longer reproduce that exact false positive — correction phrasing such as
“Actually, my dog is named Milo.” scans safe — so retain the pair as Elcaro
calibration evidence rather than claiming it is still blocked. Arbitrary judge
phrasing can still fail closed at the scanner, which is the correct security
behavior even when it creates rehearsal friction.

### 2026-12-31 final additive live evidence

Three public artifacts now capture the non-hosted Future AGI lanes and the v2
visitor-memory lane without weakening the canonical boundary:

1. `deploy/sprites/live-judge-rehearsal-v2-futureagi-2026-12-31.json` — live
   remember → update → new-chat recall → natural-language forget; 10/10 steps
   passed. Its `future_agi_evaluation` uses
   `@future-agi/agent-learning-kit@0.4.1` `LocalEvaluator` offline, all four
   output checks passed, and `hosted_futureagi_api_used` remains `false`.
2. `deploy/sprites/live-probe-matrix-v2-2026-12-31.json` — live hidden-judge
   probe matrix; 7/7 cases passed.
3. `deploy/sprites/live-omega-verification-2026-12-31.json` — live open-source
   `@future-agi/omega-memory@1.9.3` mirror verification; 11/11 steps passed.
   The mirror contained the approved dog-name memory, search found only the
   replacement after supersession, canonical recall still came from SQLite,
   and forgetting invoked verifiable deletion across both chain records
   (`target_count: 2`, `deleted_count: 2`, `verified_count: 2`,
   `all_verified: true`).

Deployment verification also found an honest operational caveat: Omega's
strict pinned-store device check refuses Sprite overlay-backed paths as
`outside_store_root`. Canonical memory was unaffected because the mirror is
derived and best-effort. The deployment was moved to the owner-only
`/tmp/memory-customs` ext4 path documented in `docs/OPERATIONS.md`, after
which the clean 11/11 artifact above was captured. Earlier failure events stay
in the append-only ledger as evidence; they are not edited away.

### 2027-01-01 external design review implementation

An independent agent (Manus) critiqued the live frontend the way a judge
would — typing notes, firing attacks, checking recall across fresh browser
profiles, probing rate limits — followed by a two-round debate. The full
record is `docs/DESIGN_REVIEW.md`. All accepted findings are implemented
and deployed:

- broken blocked-state theater CSS fixed; desk panel now re-renders live
  after mid-chat saves and forgets (new `/partials/memories` fragment);
- hero receipt link is real (`/receipt/mem_4bb5790033864e0e`); verdict copy
  no longer claims policy stops when extraction merely found nothing;
- canonical vs Convex projection ledger heads are labeled distinctly and
  the proof band live-updates after attacks;
- visitor identity now rests on a first-party cookie (`mc_visitor`,
  HttpOnly, SameSite=lax, 30 days, `Secure` in production) instead of a
  request fingerprint alone, so a judge returning in a new tab keeps
  their namespace;
- attack lab surfaces 429 rate limiting and validation failures no longer
  burn the shared attack budget (judges share venue egress IPs);
- the headline promise is now "Agent memory with receipts." — matching the
  delegated-policy demo reality — with a disclosed `#visitor-policy`
  section, visually distinct policy stamps, and evidence cards expanded on
  the latest turn;
- public ledger view filters rehearsal/probe-matrix harness noise (events
  remain in the verified chain).

Live end-to-end verification on 2027-01-01: visitor teach → delegated
policy save → new-conversation recall → forget, all correct against the
production deployment. Suite: 187 passed, 3 skipped; ruff clean.

## Evidence to add before final submission

Add new evidence only; do not rewrite or delete prior measurements. When the
integration is real, append dated entries to `docs/VERIFICATION.md` covering:

- offline tests for remember → update → new-chat recall → forget;
- live deployment evidence using synthetic facts chosen at test time;
- Future AGI/Omega API readback evidence with secrets redacted;
- contradiction and forgetting propagation checks;
- scanner-unavailable and dependency-unavailable fail-closed checks;
- screenshots or recordings only where they show behavior already reproducible
  through public routes.

Update the editable hackathon submission after verification, not before. Any
presentation link, refreshed demo video, or stronger claim should point back to
this repository's public evidence.

### 2026-12-31 access re-check

`app.futureagi.com` still shows the account on the early-access waitlist. No
hosted Omega Memory or hosted Future AGI API integration has been implemented
or claimed; that remains the external dependency. The local Agent Learning Kit
evaluator and open-source Omega Memory lanes above are real but non-hosted.
The optional X-post accelerant was not used because it would be a public post
and requires explicit operator approval.
