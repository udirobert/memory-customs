# Agent access and memory passports

Memory Customs exposes approved memory to other agents through **scoped,
revocable agent keys**. Nothing becomes memory outside owner approval or an
explicitly enabled narrow delegated-policy lane, and every agent action writes
a hash-chained access receipt.

## 1. Issue an agent key (owner)

In the control room, open **Agent access → Connect an agent → Issue an agent
key**. Choose the agent name, purpose, namespace (default `owner`), expiry, and
scopes:

| Scope | Allows |
| --- | --- |
| `recall` | read approved memories (with receipts) |
| `propose` | send notes to the owner's approval queue |
| `verify` | check a receipt against the ledger |
| `forget` | request that the owner forget a memory |

`propose` and `forget` are requests, not commits. The raw key (`mc_agent_…`) is
shown **once**; only its SHA-256 hash is stored.

API equivalent (owner auth via WorkOS session cookie or `X-Owner-Token`):

```bash
curl -X POST https://memory-customs-b3xki.sprites.app/agent/grants \
  -H "X-Owner-Token: $MC_OWNER_TOKEN" -H 'Content-Type: application/json' \
  -d '{"name":"Claude Desktop","purpose":"personal assistant","scopes":["recall","propose"]}'
```

## 2. Preview a key (owner dry run)

**Agent access → Preview an action** (or `POST /agent/preview`) dry-runs
`recall`, `propose`, `verify`, or `forget` for a key. It returns allowed/refused
reasons, scope gaps, pause state, the exact owner approval step, and the receipt
or request shape that would be written.

Preview is a pure dry run: no scanner call, no agent access event, no draft, no
memory change, and no receipt. Revoked or expired keys and missing scopes fail
closed just like live calls.

## 3. Guardrails and owner reminders

Global owner controls live in **Guardrails** (or `/memory/controls`):

- Owner approval lock — always on.
- Pause new agent drafts — existing memory stays recallable; proposals are
  refused with `409`.
- Default retention for future approvals with no explicit expiry.
- Default agent namespace for new keys.
- Export approved owner memory (`GET /memory/export`).

**Reminders & digest** (`GET /owner/notifications`,
`POST /owner/notifications/digest`) surfaces owner-only pending drafts,
expiring memories, paused controls, and stale passports. Digest events record
counts only and never claim text.

## 4. Connect an MCP client (stdio bridge)

Use `scripts/mcp_server.py` from any MCP client that launches local stdio
servers (Claude Desktop, Cursor, etc.). It only needs the base URL and the
scoped token:

```json
{
  "mcpServers": {
    "memory-customs": {
      "command": "python",
      "args": ["/path/to/memory-customs/scripts/mcp_server.py"],
      "env": {
        "MC_AGENT_URL": "https://memory-customs-b3xki.sprites.app",
        "MC_AGENT_TOKEN": "mc_agent_..."
      }
    }
  }
}
```

Tools exposed:

- `recall_memory(question, limit?)` → memories + provenance + read receipt
- `propose_memory(content)` → scanned draft in the owner queue, never memory
- `verify_receipt(memory_id)` → ledger verification JSON
- `request_forget(memory_id)` → logged forget request (owner confirms)

Remote/HTTP MCP is also available at `POST /mcp` using JSON-RPC 2.0
(`initialize`, `tools/list`, `tools/call`) with the same Bearer token.

## 5. Direct HTTP agent calls

```bash
curl -X POST https://memory-customs-b3xki.sprites.app/agent/recall \
  -H "Authorization: Bearer $MC_AGENT_TOKEN" -H 'Content-Type: application/json' \
  -d '{"question":"what does Dana prefer?"}'
```

## 6. Memory passport export and verification

The owner issues a memory passport from **Agent access → Share a snapshot**
(`POST /passport`, purpose + expiry). The signed bundle includes claims,
evidence, receipt hashes, an Ed25519 signature, and the issuer public key.

- Verify a bundle signature offline-style: `POST /passport/verify` or use
  `GET /passport/pubkey` and `passport.verify_bundle_signature(bundle, public_key)`.
- Authoritative live status (revocation, expiry, claim state, timeline):
  `GET /passport/{passport_id}` (JSON) or the same URL with `Accept: text/html`.
- Re-download the signed bundle later from the control room or
  `GET /passports/{id}/bundle` (owner auth).
- Revoke from the control room or `POST /passports/{id}/revoke` (owner auth).
- Fail closed: revoked, expired, stale (forgotten/superseded/expired claim), or
  tampered/invalid passports withhold all claims.
- The owner passport list uses the same live status as public verification and
  offers **Issue fresh passport** for non-active passports.

The Ed25519 issuer key is generated once on the Sprite's persistent disk
(`passport_ed25519.pem` beside the SQLite ledger, mode `0600`) and never leaves
the server.

## 7. Activity

**Agent access → Activity** (or `GET /agent/access-log`) shows hash-chained
recall, propose, verify, and forget-request receipts. `GET /events` is
owner-only for full ledger events; public responses are filtered and redacted.
