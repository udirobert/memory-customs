# Omega Memory bridge

This directory contains the narrow local bridge between Memory Customs and the
open-source Future AGI Omega Memory package. It is additive and disabled by
default.

## Boundary

Memory Customs' SQLite ledger remains canonical. The bridge receives only rows
that have already been approved/committed there. It never receives raw intake
text, quarantined content, evidence spans, pending/rejected drafts, scanner
output, or credentials. Bridge failure cannot approve, block, delete, or alter
canonical memory; it is audited as a derived-export failure.

The bridge uses `FileMemoryStore` from `@future-agi/omega-memory` pinned to
`1.9.3` in `package-lock.json`. Version 1.9.3 was selected instead of the
same-day 1.17.x release for supply-chain cooling-off. Node.js 22.18+ is
required.

## Commands

Input is one JSON object on stdin; output is one JSON object on stdout.

- `upsert` — create/update the Omega record for one canonical approved memory;
  optionally mark one superseded canonical predecessor inactive.
- `erase` — verifiably erase the target canonical memory and any superseded
  chain pointing to it.
- `search` — owner-only diagnostic recall over active Memory Customs records.
- `status` — owner-only diagnostic active/inactive counts.

Omega records are user-scoped with `ownerId` set to the Memory Customs
namespace. Metadata carries canonical IDs, approval actor/time, original kind,
and optional stable memory-slot keys. It does not carry evidence spans or raw
input.

## Local setup and verification

```bash
cd integrations/omega-memory
npm ci --no-audit --no-fund
cd ../..
uv run pytest -q tests/test_omega_memory.py
```

The test is skipped in a Python-only clone when Node or `node_modules` is not
installed. The production deployment runbook is in `docs/OPERATIONS.md`.
