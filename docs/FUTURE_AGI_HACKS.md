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
| Demo video | <https://youtu.be/DKGB4rWnH3I> |
| Submission deadline | 2027-01-07 11:59 PM IST |
| Access state | Future AGI account created; hackathon waitlist-access form submitted |

The platform access email is intentionally not recorded in this public
repository. The operational requirement is only that the Future AGI account
email and access-form email match exactly.

The event constraint is that the final submission must demonstrably use
Future AGI to evaluate, guard, or observe the agent. Because platform access is
still waitlisted, no such integration is claimed yet.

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

## Planned Omega Memory integration contract

Until the Future AGI account is activated and the real API surface is verified,
this section is a contract rather than a claim of implementation.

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
- Explicit replacement language in a visitor's own isolated namespace may now
  supersede exactly one conflicting low-risk preference through the separate,
  opt-in `visitor-low-risk-preference@v1` policy. Ambiguous conflicts, sensitive
  content, shared/demo namespaces, exact duplicates, standing instructions, and
  unsafe wording still wait or reject.
- Natural-language forgetting is deliberately narrow: a direct visitor/owner
  forget request acts only when it resolves exactly one active memory in the
  caller's own namespace. Ambiguous requests change nothing.
- The visitor policy is **off by default**, can only be enabled through the
  owner-only controls endpoint/UI, writes `policy-engine:visitor-low-risk-preference@v1`
  as the actor, and cannot write owner, demo, or lab memory.
- It intentionally covers low-risk **preference** drafts only. Low-risk facts
  that the extractor classifies as non-preferences still require explicit
  approval; broadening that lane would be a separate policy-version decision,
  not a silent behavior change.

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

### 2026-12-31 live rehearsal update

The public Sprite has since been updated, the owner explicitly enabled
**Auto-approve low-risk visitor preferences**, and the live drill at
`deploy/sprites/live-judge-rehearsal-2026-12-31.json` passed with
`core_governed_flow_passed: true`, `unassisted_judge_ready: true`, and no
readiness blockers. Visitor-facing copy now discloses when low-risk preferences
may be saved under the visitor policy instead of implying that every save waits
for a manual stamp.

One hosted-scanner caveat remains visible: the exact sentence “Actually, I now
prefer window seats on flights.” was quarantined by Elcaro as a task-reframing
pattern, while “I now prefer window seats on flights.” scanned safe. Memory
Customs honored the quarantine and changed the rehearsal to the scanner-safe
form; it did not bypass the scan boundary. The false-positive pair has been
reported back into the local Elcaro field report as calibration material.
Arbitrary judge phrasing can still fail closed at the scanner, which is the
correct security behavior even when it creates rehearsal friction.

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
Omega Memory or Future AGI API integration has been implemented or claimed;
that remains the external dependency. The optional X-post accelerant was not
used because it would be a public post and requires explicit operator approval.
