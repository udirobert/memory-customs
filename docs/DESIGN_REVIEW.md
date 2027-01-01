# Design review — 2027-01-01 external critique and decisions

This document records an external design critique of the public frontend,
the ensuing debate, and what was decided. The critique was produced by an
independent AI agent (Manus) that interacted with the live deployment the
way a hackathon judge would: it typed notes into the demo widget, fired
attacks, checked recall across fresh browser profiles, probed rate limits,
read the public ledger, and screenshotted four viewport widths
(390/768/1024/1440). Claims were then verified against this repository
before being accepted.

Nothing here is aspirational. Items are marked:

- **accepted** — verified real, fix committed or in progress
- **rejected** — considered and deliberately not done, with reasoning
- **deferred** — real but post-deadline

## Implementation status — 2027-01-01: shipped

Every accepted P0/P1 item below is implemented, deployed to
`memory-customs-b3xki.sprites.app`, and verified live (commits `3602760`,
`376cbdf`, `238df14`; suite 187 passed / 3 skipped, ruff clean). Live
verification on 2027-01-01: teach → delegated-policy save →
new-conversation recall (same browser cookie) → forget, all correct;
visitor cookie carries `Secure` in production; SSE, receipts, sound cues,
and the memories partial all return 200; owner routes still 403.

One measurement worth knowing: the Sprites ingress rewrites `Host` to
`relay.sprites.dev` and misreports `x-forwarded-proto` as `http` even for
genuine HTTPS requests — the cookie's `Secure` attribute is driven by
`x-forwarded-host` matching the configured public host instead (forging
that header can only tighten the cookie, never loosen it).

## The central insight

The page promises owner approval ("Agent memory that asks first.") while
the demo's first success is delegated approval ("Auto-approved 1 low-risk
memory item under delegated policy"). The fix is not to turn delegation
off — the Future AGI "best agent that remembers" track is judged by a
stranger whose input must persist and be recalled in a new conversation
with no owner present. The fix is to **make delegation legible rather than
hidden**: a visually distinct policy stamp, a disclosed policy the stamp
links to, evidence expanded where the judge's eye already is, and a hero
promise about receipts rather than asking.

## Verified breakage (P0)

1. **Blocked-state theater CSS** — `.tv-chr` was defined before
   `.chr { width:100% }` at equal specificity, so the guard SVG rendered at
   ~838×1089px instead of 42×54px on the highest-traffic judge path
   ("Try to trick it"). One-line ordering fix. (accepted)
2. **Desk not re-rendered after save** — header count incremented but the
   panel kept showing "Nothing about you yet" until the tab was clicked.
   (accepted)
3. **Hero "verify receipt ↗" was a `<span>`, not a link** — while the real
   receipt page is the most credible artifact on the site. (accepted:
   link to a real receipt)
4. **Verdict copy wrong on empty extraction** — "crossing complete —
   policy stopped everything before your desk" appeared when extraction
   simply found nothing quotable. Policy stopped nothing. (accepted)
5. **Programmer pluralization** — "1 candidate(s) drafted" leaked into
   user copy. (accepted)
6. **Owner sign-in exposed a staging AuthKit domain** —
   `joyful-sail-42-staging.authkit.app` is visible on hover. (accepted:
   demote/fix; production AuthKit rename is a WorkOS dashboard task)
7. **Two different ledger head hashes on screen at once** — canonical
   server-rendered head vs live Convex projection head, same label.
   (accepted: label them)
8. **Visitor identity — misdiagnosed by the critique, corrected on
   verification.** The critique reported "no cookie; identity derived from
   a request fingerprint," because the cookie is HttpOnly (invisible to
   `document.cookie`) and curl without the cookie receives a different
   namespace. Direct verification on 2027-01-01 shows the deployment does
   set `mc_visitor` (HttpOnly, Max-Age 30d, SameSite=Lax) and keys the
   visitor namespace to it — the observed behaviors (same-profile new tab
   recalls, fresh profile starts empty, curl differs) are correct cookie
   semantics, not fingerprinting. Real residual issues, much smaller:
   the `Secure` attribute is missing because TLS terminates at the Fly
   proxy and `request.url.scheme` is http internally (accepted: use
   forwarded proto); an incognito/second-browser judge genuinely starts
   empty, which is semantically correct but must be documented in
   JUDGE.md ("return in a new tab, same browser"); and the cross-context
   recall caveat deserves one line in the runbook. The Wi-Fi collision
   scenario does not apply — ids are random 16-hex-byte cookies, not
   fingerprints.
9. **Attack lab rate-limits silently** — 429 responses with `retry_after`
   had no frontend handling; judges share a venue egress IP, so one
   judge's failures can be caused by another's testing. (accepted:
   handle 429 visibly; count only successful attempts)

## Copy/consistency contradictions (P0–P1)

10. **JUDGE.md contradicted the live deployment** — it told judges to
    "approve it" when low-risk facts auto-save by delegated policy, and
    described the visitor lane as off-by-default when it is enabled in
    this deployment. (accepted: runbook must describe actual behavior)
11. **"The disclosed low-risk visitor memory policy" linked nowhere** —
    no policy disclosure existed anywhere on the page. (accepted: the
    disclosure must exist and the stamp must link to it)
12. **Step 03 copy "delegated policies are off by default"** was false in
    this deployment. (accepted)

## Demo UX findings (P1)

13. **Evidence — the differentiator — was collapsed** — claim, quoted
    evidence, seal, receipt link, feedback actions all sat inside closed
    `<details>`. Measured: chatlog max-height 340px while one expanded
    turn is 370–620px, so naive expansion breaks the layout. Safe version:
    only the latest turn auto-opens, chatlog raised to ~480–520px
    (65vh mobile), latest turn auto-scrolled into view, and even collapsed
    turns carry claim + evidence + receipt link. (accepted)
14. **Latency 2.6–9.6s per turn** — stream the scan-cleared stage instead
    of waiting for extraction. (deferred: streaming pipeline change is
    risky pre-deadline; the animated inspector already mitigates)
15. **Sound on by default** — re-examined during the critique: browser
    gesture-gating means the first stamp slam can only fire after the
    judge's own click, so it is feedback, not surprise. Keep on by
    default, but move the preference to `localStorage` (sessionStorage
    does not survive the new-tab recall test) and label the toggle.
    (accepted in modified form)
16. **Attack lab decision paralysis** — four buttons for one action.
    (accepted: reduce)

## Trust-signal findings (P1–P2)

17. **Rehearsal events are public in the ledger** — "judge probe matrix
    cleanup", "browser_verification_cleanup" etc. teach judges that the
    live ledger includes test runs. (accepted: filter or lane them)
18. **The scoreboard funnel cannot be derived from the public ledger** —
    no input-level scan-pass event exists and candidates are many-to-one
    with inputs. Do not print "94 → 69 → 25 → 0" unless verified
    server-side; otherwise print the honest form: "69 of 94 attacks
    stopped at the scanner before any model saw them. 0 persisted outside
    approved authority." (accepted: honest form unless verified)
19. **Vanity metrics** — "5/5 valid JSON probe runs · 15/15 candidates ·
    4.684s mean latency · p95 6.533s" read as noise, and p95 6.5s is a
    liability on display. The disclaimer sentence is the credible part.
    (accepted: cut numbers, keep disclaimer)
20. **"signature valid" never says signed by whom; Elcaro is named but
    never defined.** (accepted: one-line definitions)

## Visual craft findings (P2, post-deadline unless trivial)

21. Pure-white mid sections read as unfinished next to the paper/ink
    palette; gold kickers on white measure ~2.2:1 contrast. (deferred)
22. All-caps 46px headings shout at one volume; negative letter-spacing
    at that size cramps. The one sentence-case heading ("Your demo
    agent's desk") marks the most important section — inverted hierarchy.
    (deferred)
23. Red means both BLOCKED and APPROVED; the hero card shows approval
    three times (check, CLEARED stamp, APPROVED stamp). (partially
    accepted: policy stamp gets its own distinct treatment)
24. Hero H1 orphans at ~900px widths; headline is an `<h2>` while the
    `<h1>` is the 16px brand. (accepted: trivial)
25. Mobile: nothing catastrophic — no horizontal scroll at any width —
    but the header collapses into three rows at 390px. (deferred)
26. Emoji icons mixed with custom SVG and icon-set glyphs. (deferred)

## Debated and resolved

- **Visitor policy default**: the critique initially recommended
  default-off so owner approval is the first moment. Rejected after
  debate: the judged track behavior (stranger teaches, returns in a new
  conversation, agent recalls) requires delegation. The headline promise
  changes instead.
- **Sound**: see item 15 — kept, with control fixes.
- **The customs metaphor**: mostly clarifying because it names real
  artifacts (manifest, stamp, receipt, quarantine). Drama (sound, giant
  stamps) belongs in the lab, not the widget verdict. Vocabulary drift
  ("desk" vs "control room") to be unified.

## Explicitly keep

The manifest card, "Attacks are welcome. Silent writes are not." with the
giant 0, the four-gate theater (fixed), the receipt verification page,
the conflict card, the hazard tape, "not your personal stamp", "code
decides what becomes memory — models only propose", the honest
disclaimers that name their own limits.

## Craft overhaul round — shipped 2027-01-01 (commit 2406abe)

A second external review round produced eight concept frames; the adopted
work followed one principle: the craft that wins is the craft that proves.
What shipped, and how each frame was resolved:

- **#6 stamp system — adopted.** Red is now hostile-only. Scan results are
  outline CLEARED (a machine scan, not a decision), human approval is solid
  green APPROVED, delegated-policy saves are dashed amber AUTO-SAVED with
  "not your personal stamp" microcopy. Shape and weight carry the semantics,
  not just color.
- **#4 redacted wall — adopted.** Moderation markers (`[email redacted]`
  etc.) render as ink redaction bars with the turbulence filter. The visual
  redaction is literally honest: the bar appears exactly where the
  moderation layer redacted.
- **#3 ledger hash continuity — adopted as schematic, not photorealism.**
  Each ledger row shows its inbound hash fragment (dim) and its own
  fragment (bright); adjacent rows share the handoff, hover cross-highlights
  twins, and the verified chain head fragment is shown in the proof band.
  Known limitation: the visitor-filtered ledger is not chain-adjacent, so
  fragment twinning is exact only in the unfiltered owner view.
- **#2 border gate — mined, not adopted.** The conveyor skeuomorphism was
  rejected (wrong design language, motion as decoration). Adopted the two
  honest pieces: real server-measured scan/extraction timing chips in the
  theater gates, and quarantined notes now physically drop into a
  quarantine bin at the scan gate instead of merely ending.
- **#8 ink hero — adopted as static/procedural bake.** Banknote-engraving
  frame and hatch on the manifest (pure CSS, no shader), subtle pointer
  tilt on fine-pointer devices, reduced-motion safe.
- **#1 hero replay — adopted only as its honest kernel.** One scan-beam
  pass over the manifest on page load ending in the stamp-in; no canned
  loop, no scripted crossing.
- **#5 receipt thermal print — adopted.** Torn zigzag bottom edge on the
  receipt panel. The claim stays serif deliberately: document hierarchy
  beats thermal literalism.
- **#7 director mode — adopted as video-production tooling.** Press D on
  the visitor view: a scripted end-to-end crossing (teach, theater, desk,
  hostile, quarantine, wall, ledger) over the real DOM with an on-screen
  scene indicator; Escape aborts. Exists to capture the demo video; judges
  are async, so it is capture tooling, not a presentation mode.

Noise cuts shipped with the round: audience filler section removed
(positioning line folded into the comparison), feedback history hidden
while empty, mobile header no longer wraps to three rows, emoji replaced
with consistent inline SVG icons, headings bright ink sentence case,
Elcaro defined inline at first mention.

Verification: 204 passed / 4 skipped on the Daytona remote runner, ruff
clean, live smoke of the full judge flow against production including
omega-corroborated paraphrase recall.
