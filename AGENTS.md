# Memory Customs — agent instructions

## Contest boundary

This is a Fly.io Hack-mas project. The public rule says the project must be
built during Hack-mas. Until the build window opens, do not add functional
application code, dependency lockfiles, implementation-specific package
scaffolding, project Sprites, connector wiring, API implementations, tests, or
UI implementation.

Treat **2026-12-26 08:00 UTC** as the conservative start time unless Fly
clarifies the opening timezone. The first commit should be made inside the
allowed window and should honestly describe what was pre-planned versus built
in-window.

## Product boundary

Elcaro is a pre-existing scanning dependency. Do not copy large parts of
Elcaro into this repository and do not modify Elcaro core as part of the
contest implementation. Memory Customs is the downstream memory-governance
runtime:

> Elcaro decides what an agent may read; Memory Customs decides what an agent
> may remember.

## Security floor

- Use synthetic data only during the hackathon.
- Never commit API keys, Sprite tokens, connector ids tied to private account
  details, or real personal communications.
- Do not paste full Sprites tokens into chat or logs.
- Provider credentials belong in Sprites connectors, not in environment files
  on the Sprite.
- Anonymous public users must not be able to write owner memory, trigger
  unbounded model usage, upload arbitrary files, send email, post content, or
  spend money.
- Quarantined input must never reach memory extraction.

## Resource constraints

The local Mac is space- and CPU-constrained. Use a Daytona sandbox or remote
Sprites for dependency installation, repeated tests, browser capture, video
rendering, or other heavy work. Local orchestration and small file edits are
fine.

## Expected verification once implementation exists

```bash
uv run pytest -q
uv run ruff check
```

Also verify connector readback, persistent memory across Sprite sleep/wake,
and the attack drill before submission. Do not claim connectors work from
configuration alone; verify a real write/query/upload/readback path.
