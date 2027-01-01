# UI guide — one coherent customs desk

Memory Customs has one product model and one visual/verbal system across the
owner control room, receipt verification, and passport verification.

## Navigation model

The product is organized around four owner jobs, plus guardrails:

| Job | Surface | Primary question answered |
| --- | --- | --- |
| **Tell / Ask** | Chat panel + intake theater | What do I want remembered or asked? |
| **Review** | Review tab (default when drafts are waiting) | What needs my decision? |
| **Remember** | Memories tab + Blocked tab | What is remembered, and what was stopped? |
| **Share / Access** | Agent access tab, Agent access groups | What can another agent or link see? |
| **Guardrails** | Guardrails tab (owner only) | What global rules apply to future writes? |

The **Reminders & digest** strip is collapsed by default and secondary to the
workspace. The next-step card handles onboarding and primary setup only; when
drafts are waiting, **Review** is the default tab and no duplicate queue banner
is rendered. Do not duplicate the same counts in competing alert strips.

The owner workspace uses one aligned content grid: the chat command bar and the
workspace below share the same left and right edges. The active panel heading
is the dominant page title, while the workspace tabs are quiet underline tabs,
scope controls are a secondary outline, filters are neutral segmented controls,
and solid gold is reserved for primary actions such as **Approve** and **Send**.

Signed-in owners get a compact app view: no marketing hero, onboarding
stepper, or prompt chips. The security lab is folded behind **Security lab** so
normal memory work comes first.

Public visitors get a cold-visitor landing page before the workspace:

1. **Hero** — "Agent memory with receipts." with the audience line "For
   developers and teams building assistants that remember users across chats
   and sessions," one primary **Try the live demo** CTA, and a secondary **See
   how it works** link. The right side shows a paper **Memory manifest** with a
   declared note, scan result, draft claim, evidence, approval stamp, and
   receipt hash. The manifest is a real artifact: its "verify receipt" link
   opens the live receipt of the matching demo-namespace memory
   (`/receipt/mem_4bb5790033864e0e`), and the hash/date on the card match it.
   The promise is receipts, not "asks first": the demo's first success is a
   disclosed delegated-policy save, and the headline must not contradict it
   (see `docs/DESIGN_REVIEW.md`).
2. **Live demo** — directly under the hero copy: one guided input with two
   example chips (Remember a preference / Try to trick it), the three-step
   guide, and the plain-language pipeline theater. When the visitor lane is
   enabled, the **What the visitor policy allows** disclosure
   (`#visitor-policy`) sits between the demo and the journey section, and the
   hero/try-it copy links to it wherever the delegated policy is mentioned.
   Evidence in chat answers opens by default on the latest turn only; older
   turns collapse, and every collapsed turn still names its cited count.
3. **One note, inspected** ("What happens to a note"), **Who it's for**,
   **Why not ordinary memory?**, and **Live evidence** sections, in that order.
   These use a continuous journey strip, audience rows, a two-column contrast,
   and a live proof band with the `0 persisted outside approved authority` count as the
   focal number.
4. **The working demo** control room, with the security lab folded and live
   status, ledger, and direct tools under **For evaluators**.

The homepage leads with the category (memory for AI agents), audience, and
outcome, and uses Bricolage Grotesque for landing display type while Satoshi
stays the body/UI face. Border and customs language stays as brand flavor and
in the security lab, never as the first explanation. Keep one primary CTA above
the fold and leave the full control room intact for owners and judges.

Within **Agent access**, tasks are grouped in this order:

1. **Connect an agent** — issue an agent key + agent keys list, with a live
   scope preview that updates as scopes or the namespace change.
2. **Share a snapshot** — export a memory passport + memory passports list.
3. **Copy for an agent** — self-serve handoff: the public `/llms.txt` manifest,
   auth shape, MCP endpoint, a copyable coding-agent prompt, curl example, and
   MCP config. Never displays an existing key.
4. **Preview an action** — dry-run recall, propose, verify, and forget, with a
   scope summary for the selected key.
5. **Activity** — agent action log / read receipts.

Deep links: use `/?open=access#access` for Agent access,
`/?open=guardrails#guardrails` for Guardrails, and `/?open=queue#queue` for
the review queue where supported.

## Type scale

Utility text uses one six-step scale, defined as CSS custom properties in the
control-room template and `static/design.css`:

| Token | Desktop | Mobile | Role |
| --- | --- | --- | --- |
| `--fs-page` | 28px | 24px | Active panel page title |
| `--fs-section` | 18px | 17px | Section heading / large icon |
| `--fs-title` | 16px | 16px | Row / claim / card title, inputs on mobile |
| `--fs-body` | 14px | 14px | Body copy, controls, tabs, buttons |
| `--fs-meta` | 12px | 12px | Metadata, supporting copy, inputs |
| `--fs-label` | 11px | 11px | Overlines, kickers, badges, mono labels |

Mobile text inputs stay at 16px (`--fs-title`) to prevent browser zoom on
focus. Display artwork (the public hero, receipt-seal images, and card/theater
stamp illustrations) is exempt from the utility scale and keeps its decorative
sizing. Do not add one-off font sizes; use the nearest role in this table.

## Copy map

| Old/ambiguous copy | Canonical copy |
| --- | --- |
| Agent grant / scoped key | Agent key |
| Proposal / candidate / pending | Draft (owner UI); "pending draft" when queued |
| Waiting for your stamp | Review tab; action label "Review drafts"; drafts are "drafts" |
| Stamp it yourself (public onboarding) | Approve it yourself |
| Watch it cross the border (public onboarding) | Watch it get checked |
| Signed passports / Memory Passports | Memory passports |
| Export a signed passport | Issue a memory passport |
| Issue fresh ↗ / fresh copy | Issue fresh passport |
| Memory controls | Guardrails |
| Pause new agent proposals | Pause new agent drafts |
| Agent access — memory passports | Agent access |
| Quarantined / Naughty list | Blocked by scan (metaphor may appear as secondary flavor) |
| Blocked at the border | Blocked tab / Blocked by scan |
| Stamped / stamp it yourself | Approved / Approve (stamp may remain as secondary flavor) |
| The desk / One thing at a time | Your memory |
| Refresh owner digest | Refresh digest |

## State system

| State | Tone | Icon | Used by |
| --- | --- | --- | --- |
| active / verified / ok | green | ✓ | Keys, memories, passports, checks |
| pending / draft | amber | ◔ | Drafts, reminders, queue |
| warning / stale / expiring / paused / expired | gold | ! | Passports, expiring memory, paused controls |
| danger / invalid / revoked / refused | red | ✕ | Tampered passports, revoked keys, blocks |
| neutral / archived / forgotten / not found | muted | · | Timeline events, inactive records |

Shared status badges come from `templates/_macros.html`; CSS tokens and common
components live in `static/design.css`. Do not hand-write divergent status
colors per page.

## Agent-native workspace

The control room presents agent work as observable runs, not hidden magic:

- **Run trace:** each chat reply carries a collapsible trace of the real steps
  taken (classify, search approved memory, compose; or scan, extract, policy,
  owner desk). Ask-only turns show that nothing was saved. It reports actual
  values from the API response only; never invent chain-of-thought or fake
  intermediate reasoning.
- **Ask without saving:** a **Ask without saving** toggle under the chat input
  (remembered for the tab session) sends `no_save: true`. Questions still
  search approved memory, but no agent event, raw input, scan, or draft is
  written. Notes are not scanned, drafted, or saved; the reply and trace say
  so, and the pipeline theater is skipped.
- **Loading state:** while the chat turn is in flight, the agent turn shows an
  animated pixel grid, a shimmering "Inspecting" label, a live elapsed timer,
  and streamed real step results from `/agent/chat/stream` as each stage
  completes. Reduced-motion freezes the grid and label while the timer still
  updates. The completed turn collapses those steps into the run trace.
- **Structured answer:** every agent turn leads with a **Short answer** card,
  then **Agent context · evidence & actions** cards, then the collapsible run
  trace. The full API reply stays available in a disclosure when it differs
  from the short answer. Ask-only turns keep a persistent **Nothing saved ·
  ask-only** chip in the answer card.
- **Agent context cards:** recall answers show the cited approved memories as
  context cards with a deterministic seal, claim, evidence, approval metadata,
  a verification link, a **correct** action, a **forget source** action, and
  **Helpful / Not relevant** source feedback. Note replies show the drafted
  claims as context cards. Conflict drafts show a **Was / Now** diff and
  inline **Replace**, **Keep both**, and **Reject** actions. Quarantined notes
  show no context cards.
- **Source-relevance feedback:** rating a cited memory posts to
  `/memory/{id}/feedback` with the question it was cited for. Feedback is
  persisted in the ledger, marked on the card, and adjusts later recall
  ranking for that question (`Not relevant` removes that source for the same
  question; similar questions get a lighter nudge). Ask-only turns omit the
  controls so nothing about the turn is saved. The run trace reports applied
  feedback.
- **Feedback history:** the Memories workspace includes a collapsible
  **Source feedback history** section listing every persisted rating with its
  source claim, verdict badge, derived question terms, question hash,
  timestamp, and active status. A **Demoted sources** callout lists every
  `not_relevant` rating first. Ratings made in chat refresh this section from
  `GET /memory/feedback` without reloading the page. Only derived terms and a
  hash are shown — never the raw question.
- **Correct a memory:** **Correct** on a memory card, Records row, or cited
  context card opens a dialog prefilled with the current claim. Submitting
  posts to `/memory/{id}/correct`, which scans and policy-checks the corrected
  claim, creates a draft tied to the target memory, and opens **Review**.
  Nothing changes until the owner approves the draft with supersede; unchanged,
  quarantined, or rejected corrections show an inline reason and create no
  draft.
- **Inline human-in-the-loop decisions:** pending draft cards in chat include
  **Approve** and **Reject** actions. Approve still opens the consequence
  preview before committing; reject discards the draft. Conflict drafts offer
  **Replace**, **Keep both**, and **Reject** inline (and remain in **Review**);
  auto-rejected drafts show their reason without an action.
- **Extraction provenance:** intake responses, the run timeline, pipeline
  theater, and draft cards name the proposal lane (`Minico M2.1`, hosted
  Fireworks, or deterministic heuristic fallback), with fallback framed as
  resilience and validation explicitly unchanged. Candidate-level provenance is
  persisted; legacy drafts without it simply render no lane badge.
- **Review queue scope and provenance:** the  owner **Review** tab defaults to
  the `owner` namespace only, with `Owner drafts` / `Test queues` scope tabs
  owning the counts and one-line approval copy. An explicit **Test queues** view shows demo,
  visitor, and lab drafts separately so attack-drill residue never
  masquerades as owner work; new attack drills are auto-rejected in `lab`
  before they can reach any queue. Every draft card shows its
  source/provenance label and a danger **ATTACK FIXTURE** badge for any
  legacy fixture draft; the namespace badge appears in Test queues (the owner
  tab is already owner-scoped). Approving a legacy attack fixture still uses
  an explicit warning label and modal, not the normal stamp copy.
- **Inbox layout and progressive disclosure:** the review queue is a
  single-column inbox. Low-risk owner drafts collapse to compact rows with the
  claim, provenance, a short review-assistant line (recommendation + risk pill),
  and Approve/Reject actions. Conflicts, attack fixtures, elevated-risk drafts,
  and reject-suggested drafts stay expanded by default with overlap warnings,
  was/now diffs, and evidence. On compact rows, the full Review assistant
  heading/provenance-risk wording, reason, policy eligibility, evidence span,
  and metadata live in **Details**.
- **Review assistant:** every draft row carries a compact deterministic
  assistant annotation with the suggested recommendation (**Approve suggested**
  / **Needs your call** / **Reject suggested**) and a short risk pill. Compact
  low-risk rows keep the full reason and provenance-risk detail behind
  **Details**; expanded rows show the reason, risk reasons, a **was / now**
  conflict diff when applicable, and whether the delegated policy would cover
  it. Extra risk-reason detail appears only for elevated-risk drafts. It is
  code/ledger-derived annotation, not a model call and not a decision; the owner
  still stamps unless the narrow opt-in policy applies.
- **Grouped review and batch reject:** duplicate claims and repeated
  attack-fixture sources are grouped above the cards with counts and
  one-click **Reject duplicates** / **Reject fixture** / **Reject attack
  fixtures** actions. Batch rejections update the queue counts and remove
  cards in place without a full-page reload.
- **Decision feedback:** decision buttons disable and show **Rejecting…** /
  **Approving…** while in flight; the client blocks duplicate requests for the
  same draft and the server treats repeated reject/approve calls idempotently.
  Errors and `409` conflicts appear inline in the queue notice or confirmation
  modal, never only in the hidden lab result. Reject removes the card after
  the stamp animation with no reload; approve returns after the ledger commit,
  shows that semantic indexing is queued, and refreshes the memory list.
- **Memory records view:** approved memories have a **Cards / Records** view
  switch. **Records** is a sortable table (Memory, Kind, Approved, Source,
  Actions) with receipt, correct, and forget actions; it scrolls horizontally
  on narrow screens and remembers the chosen view for the session.
- **Verification check grids:** receipt and passport verification pages both
  present the individual checks (committed event, ledger chain, receipt hash,
  live memory status) rather than hiding them in prose.

## Tactile craft and owner controls

- **Deterministic seals:** every receipt hash draws the same visual seal on
  memory cards, Records rows, downloaded SVG receipts, receipt verification
  pages, and the `GET /receipt/{memory_id}/og.png` share card. The share card
  shows the claim and receipt typography only while the receipt is active and
  verified; otherwise it shows the status with the claim withheld. The seal is
  a glanceable fingerprint, never a replacement for the hash or ledger checks.
- **Physical cues:** stamp, paper slide, receipt tear, and toggle tick play
  from small static WAV assets (`/static/stamp.wav`, `paper.wav`, `tear.wav`,
  `tick.wav`) with a synthesized fallback if playback fails. Sound stays
  mutable in the header and respects the session preference. Approving the
  first memory shows a short **First memory filed** toast while the stamped
  paper flies to the shelf; reduced-motion users get no transition.
- **Quiet border-status line:** a compact, non-sticky status line above the
  workspace shows the current parcel and last action; queue and memory counts
  live on the workspace tabs. It updates during chat and queue hydration without
  adding another alert strip or covering the workspace.
- **Recall tuning console (owner, Guardrails tab):** bounded sliders for
  feedback influence, recency boost, expiring-soon penalty, and semantic
  weight; a sample-question live preview shows current vs proposed ranking
  plus what moved, dropped, or entered. **Save tuning** writes a new version
  and one ledger event. Ranking only — scan, policy, and the owner approval
  lock are not tunable.
- **Delegated low-risk preference policy (owner, Guardrails tab):** opt-in
  checkbox **Auto-approve low-risk owner preferences**, off by default. It
  covers only owner-authored, low-sensitivity preference drafts from chat or
  voice with no conflict, duplicate, or sensitive/standing wording. Eligible
  notes are committed immediately as `policy-engine:owner-low-risk-preference@v1`;
  the receipt and memory seal use policy-stamped actor copy, never
  **approved by you**. The owner can disable the policy or forget any of these
  memories. Policy-saved memories are visually distinct (`policy save` badge,
  purple policy card treatment, policy-stamped seal copy), explain that they
  were not personally stamped, and expose immediate undo. Everything else —
  third-party claims, conflicts, sensitive items, commitments, duplicates —
  still waits for the owner.
- **Delegated visitor low-risk memory policy (owner, Guardrails tab):**
  separate opt-in checkbox **Auto-approve low-risk visitor memory**, off by
  default, intended for unassisted demo/judge rehearsal. It covers only direct
  visitor, low-sensitivity first-person fact/preference drafts in an isolated
  `visitor-*` namespace. Explicit replacement language or a stable
  attribute-slot correction may supersede exactly one conflicting memory;
  ambiguous, third-person, sensitive, duplicate, shared-namespace,
  standing-instruction, or unsafe cases still wait or reject. Receipts and
  ledger events name `policy-engine:visitor-low-risk-memory@v2`. Visitor
  chat context cards say **Saved by delegated policy**, link the receipt, and
  put **undo save** beside the active memory; the Memories tab count updates
  immediately and reloads once if the server-rendered shelf needs hydration.

Keep these components in the existing dark customs visual language; do not
introduce fabricated tool calls, fake search sources, or AI columns that imply
unapproved writes.

## Component rules

- **Consequence modal:** every consequential action (forget memory, revoke key,
  revoke passport, issue passport, save guardrails) previews what changes,
  what stays, and whether it can be undone. Confirmation labels match the
  action verb.
- **Technical details:** hashes, IDs, namespace values, and receipt shapes are
  secondary. Show the owner outcome first; keep technical detail behind
  disclosure or monospace metadata.
- **Digest:** use one rendered digest treatment in owner surfaces. Never expose
  another namespace's claims, quarantined content, or pending text outside the
  owner view.
- **Dry runs:** preview surfaces clearly say "Preview only — nothing was
  written" and show allowed/refused action chips plus the owner approval step.
- **Empty states:** say what is missing, why it is safe, and the single next
  action. Avoid dead-end empty pages.
- **Errors/refusals:** say what would happen and the status code where useful
  (401/403/409), without showing withheld content. Queue decisions surface
  errors in the queue notice or confirmation modal so the owner never sees a
  silent close.
- **Forms:** labels above fields; primary action styled gold; secondary actions
  ghost/outline; show inline status near the action.
- **Forget confirmation:** explain that claim/evidence/draft text and unshared
  raw input are purged while IDs, hashes, and the audit tombstone remain.
- **Public attack wall:** keep a visible warning that submitted attack excerpts
  may appear publicly; moderation redacts links/emails/numbers and withholds
  abusive content.
- **Accessibility:** visible focus rings, labeled inputs, `aria-live` result
  regions, reduced-motion respect, responsive single-column layouts under
  760px, and no horizontal overflow at 390px.

## Page families

- **Control room** (`control_room.html`): owner/visitor workspace; those owner
  sections are assembled from partials and shared macros. Public visitors never
  receive owner-only markup or data.
- **Public verification pages** (`passport_verify.html`,
  `receipt_verify.html`): same brand header, typography, state badges, and
  fail-closed language. Verification pages never need owner auth and never show
  withheld claim text.
