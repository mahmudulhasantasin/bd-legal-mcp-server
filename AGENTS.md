# Project Agent Instructions (bd-legal-mcp-server)

## Relationship to the main backend
This repo is the standalone MCP server deployed on Render. Its main consumer is
the backend repo at `C:\Users\tasin\Downloads\test\legal-copilot-backend`
(`app/config.py` `MCP_SERVER_URL`, plus fallbacks in `app/agents/qa_graph.py`
and `app/services/verifier.py`).

## Current deployment (2026-11-17)
- URL: `https://bd-legal-mcp-server-z1ea.onrender.com/mcp`
- Health: `https://bd-legal-mcp-server-z1ea.onrender.com/health`
- Older hosts (`bd-legal-mcp-server.onrender.com`, `-6qo6`) are dead/rotated but
  kept in the allowlist for safety.

## CRITICAL: host rotation procedure
The Render service name has rotated multiple times. On ANY new Render URL:

1. Add the new host to `mcp_server.py` → `TransportSecuritySettings`
   `allowed_hosts` AND `allowed_origins` (both lists). Missing entry = HTTP 421
   "Invalid Host header" (SDK DNS-rebinding protection), NOT a code bug.
2. Keep old entries in the allowlists.
3. Commit + push (Render auto-deploys, ~2.5 min).
4. Probe: POST `initialize` then `tools/call` (e.g. `verify_legal_citation`
   act="Penal Code" section="302" → must return valid:true).
5. The backend repo defaults (config.py, qa_graph.py, verifier.py) must also be
   updated to the new URL. If the backend Render Dashboard has a manual
   `MCP_SERVER_URL` env var, it overrides code defaults — update it there too.

## Stack facts
- FastMCP (`mcp.server.fastmcp`), streamable HTTP via `mcp.streamable_http_app()`
  + uvicorn on `$PORT`.
- `json_response=True` + `stateless_http=True` — Render-to-Render SSE streams
  get buffered/disconnected by the proxy, so responses are inline JSON
  (2026-11-15 fix). Do NOT revert to SSE delivery.
- Corpus: Qdrant cloud collection `bd_laws_e5_small` (~35.7k sections,
  ~1.27k acts from bdlaws.minlaw.gov.bd).
