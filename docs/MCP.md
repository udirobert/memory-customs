# Memory Passport — MCP & agent access

Memory Customs exposes owner-approved memory to other agents through
**scoped, revocable keys**. Nothing becomes memory without the owner's stamp,
and every agent action writes a hash-chained read receipt.

## 1. Issue a key (owner)

In the control room, open **Agent access — memory passports** → **Issue an
agent key**. Choose the agent name, purpose, namespace (default `owner`),
expiry, and scopes:

| scope | allows |
| --- | --- |
| `recall` | read approved memories with provenance + receipts |
| `propose` | send notes through the scanned intake pipeline into the approval queue |
| `verify` | verify a memory receipt against the ledger |
| `forget` | request that the owner forget a memory (owner must confirm) |

The raw key (`mc_agent_…`) is shown **once**; only its SHA-256 hash is stored.
Use the same panel to revoke a key or inspect the **Agent access log**.

API equivalent (owner auth via WorkOS session cookie or `X-Owner-Token`):

```bash
curl -X POST https://memory-customs-b3xki.sprites.app/agent/grants \
  -H "X-Owner-Token: $MC_OWNER_TOKEN" -H 'Content-Type: application/json' \
  -d '{"name":"Claude Desktop","purpose":"personal assistant","scopes":["recall","propose"]}'
```

## 2. Connect an MCP client (stdio bridge)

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
- `propose_memory(content)` → scanned proposal in the owner queue, never memory
- `verify_receipt(memory_id)` → ledger verification JSON
- `request_forget(memory_id)` → queued forget request (owner confirms)

Remote/HTTP MCP is also available at `POST /mcp` using JSON-RPC 2.0
(`initialize`, `tools/list`, `tools/call`) with the same Bearer token.

## 3. Direct HTTP agent calls

```bash
curl -X POST https://memory-customs-b3xki.sprites.app/agent/recall \
  -H "Authorization: Bearer $MC_AGENT_TOKEN" -H 'Content-Type: application/json' \
  -d '{"question":"what does Dana prefer?"}'
```

## 4. Memory Passport export & verification

Owner exports a signed snapshot (`POST /passport`, purpose + expiry). The
bundle includes claims, evidence, receipt hashes, an Ed25519 signature, and
the issuer public key.

- Verify a bundle signature offline-style: `POST /passport/verify` or use
  `GET /passport/pubkey` and `passport.verify_bundle_signature(bundle, public_key)`.
- Authoritative status (revocation, expiry, live ledger claims):
  `GET /passport/{passport_id}` (JSON) or the same URL with `Accept: text/html`.
- Re-download the signed bundle later from the control room or
  `GET /passports/{id}/bundle` (owner auth).
- Revoke from the control room or `POST /passports/{id}/revoke` (owner auth).
- Fail-closed: revoked, expired, stale (a claim was forgotten/superseded), or
  tampered passports return no claims.

The Ed25519 issuer key is generated once on the Sprite's persistent disk
(`passport_ed25519.pem` beside the SQLite ledger, mode `0600`) and never
leaves the server.
