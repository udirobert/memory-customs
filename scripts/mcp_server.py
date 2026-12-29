#!/usr/bin/env python3
"""Memory Customs MCP server (stdio bridge).

Use this from MCP clients that launch local stdio servers (Claude Desktop,
Cursor, etc.). It forwards MCP tool calls to the Memory Customs HTTP API using
a scoped agent grant token and never sees provider credentials or the ledger.

Env:
    MC_AGENT_URL    Base URL (default https://memory-customs-b3xki.sprites.app)
    MC_AGENT_TOKEN  Bearer token created in the control room (mc_agent_...)

Example client config:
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
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = os.environ.get("MC_AGENT_URL", "https://memory-customs-b3xki.sprites.app").rstrip("/")
TOKEN = os.environ.get("MC_AGENT_TOKEN", "").strip()

TOOLS = [
    {
        "name": "recall_memory",
        "description": (
            "Recall owner-approved memories for the grant namespace. Every call "
            "returns provenance and a ledger-backed read receipt."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "question": {"type": "string", "description": "What to recall."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 10, "default": 5},
            },
            "required": ["question"],
        },
    },
    {
        "name": "propose_memory",
        "description": (
            "Send a note through the scanned intake pipeline into the owner's "
            "approval queue. Never writes memory directly."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "The note to propose."},
            },
            "required": ["content"],
        },
    },
    {
        "name": "verify_receipt",
        "description": "Verify a memory receipt against the ledger and hash chain.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "memory_id": {"type": "string", "description": "Receipt / memory id."},
            },
            "required": ["memory_id"],
        },
    },
    {
        "name": "request_forget",
        "description": (
            "Ask the owner to forget one memory. This only queues the request; "
            "the owner must confirm in the control room."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "memory_id": {"type": "string", "description": "Memory id to forget."},
            },
            "required": ["memory_id"],
        },
    },
]


def _api(method: str, path: str, body: dict | None = None) -> dict:
    if not TOKEN:
        raise RuntimeError("MC_AGENT_TOKEN is not set")
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        BASE_URL + path,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:500]
        raise RuntimeError(f"Memory Customs HTTP {exc.code}: {detail}") from exc


def _call_tool(name: str, args: dict) -> dict:
    if name == "recall_memory":
        question = str(args.get("question") or "").strip()
        if not question:
            raise ValueError("question is required")
        try:
            limit = max(1, min(int(args.get("limit", 5)), 10))
        except (TypeError, ValueError):
            limit = 5
        return _api("POST", "/agent/recall", {"question": question, "limit": limit})
    if name == "propose_memory":
        content = str(args.get("content") or "").strip()
        if not content:
            raise ValueError("content is required")
        return _api("POST", "/agent/propose", {"content": content, "source_label": "mcp"})
    memory_id = str(args.get("memory_id") or "").strip()
    if not memory_id:
        raise ValueError("memory_id is required")
    quoted = urllib.parse.quote(memory_id, safe="")
    if name == "verify_receipt":
        return _api("GET", f"/agent/verify/{quoted}")
    if name == "request_forget":
        return _api("POST", f"/agent/forget/{quoted}")
    raise ValueError(f"unknown tool: {name}")


def _handle(req: dict) -> dict | None:
    req_id = req.get("id")
    method = req.get("method")
    if req_id is None and isinstance(method, str) and method.startswith("notifications/"):
        return None
    if method == "initialize":
        params = req.get("params") or {}
        result = {
            "protocolVersion": params.get("protocolVersion") or "2025-03-26",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "memory-customs", "version": "0.1.0"},
            "instructions": (
                "Memory Customs holds owner-approved personal memory. Use "
                "recall_memory before answering personal questions; use "
                "propose_memory for updates (owner approval required)."
            ),
        }
        return {"jsonrpc": "2.0", "id": req_id, "result": result}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = req.get("params") or {}
        name = str(params.get("name") or "")
        args = params.get("arguments") or {}
        try:
            result = _call_tool(name, args)
        except Exception as exc:  # noqa: BLE001 — report tool failures to the client
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": str(exc)}],
                    "isError": True,
                },
            }
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "content": [{"type": "text", "text": json.dumps(result, default=str)}],
                "structuredContent": result,
                "isError": False,
            },
        }
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"method not found: {method}"},
    }


def main() -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception:
            print(
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": None,
                        "error": {"code": -32700, "message": "parse error"},
                    }
                ),
                flush=True,
            )
            continue
        if not isinstance(req, dict):
            continue
        response = _handle(req)
        if response is not None:
            print(json.dumps(response, default=str), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
