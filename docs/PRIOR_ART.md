# Prior-art and build-window disclosure

Draft disclosure for the public submission README.

Memory Customs uses [Elcaro](https://github.com/udirobert/elcaro) as a
pre-existing open-source indirect-prompt-injection scanner. Elcaro was not
built during Hack-mas and no part of this submission claims otherwise.

The intended new Hack-mas work is the downstream personal-memory runtime:

- memory-candidate extraction and deterministic validation;
- owner approval, rejection, contradiction, expiry, and recall workflows;
- canonical memory ledger and audit events;
- Sprites deployment, persistence, automation, and isolation architecture;
- Pinecone, Box, Deepgram, model-provider, and optional AgentMail connector
  wiring;
- public control room, synthetic demo fixtures, documentation, and video.

Planning documents and this non-functional workspace were prepared before the
window. Functional implementation is intentionally deferred until the allowed
Hack-mas build window. If Fly clarifies a different interpretation of the
rules, this disclosure should be updated to match that clarification.

Internal planning and competitive-research documents from before and during
the window are retained privately (not published in this repository) and are
available to Fly/the judges on request. Nothing in them changes the claims
above: Elcaro is prior art (disclosed), everything functional was built
in-window (commit history), and no post-window follow-on plan is part of
this submission's implementation claim.

Recommended question to Fly before or at the start of the event:

> Can a Hack-mas entry use a pre-existing open-source library or public API as
> a component if the submitted agent, memory layer, Sprite integration,
> connector workflow, and demo are built during December 26–January 1 and
> prior work is clearly disclosed?

## Related prior art to acknowledge where relevant

- **Elcaro** — scanner, signed verdicts, canaries, quarantine taxonomy,
  injection specimens.
- **Airlock** — Hacksgiving winner demonstrating multi-Sprite isolation,
  checkpoint restoration, deterministic document policy, and a public red-team
  drill. Memory Customs must not present isolation alone as novel.
- **Hearth** — Hacksgiving community entry demonstrating Pinecone memory, Box
  files, voice input, recurring tasks, and human approval. Memory Customs must
  not present connector breadth alone as novel.
- **Uncle Vern** — Hacksgiving community entry demonstrating AgentMail wake-up,
  Pinecone memory, and Deepgram voice. Memory Customs should cite the broader
  personal-agent pattern if comparisons are made.

The differentiation to make explicit is governed memory provenance: signed
injection scanning, exact evidence, deterministic write policy, owner approval,
contradiction review, recall receipts, and Sprite-native persistence/isolation.
