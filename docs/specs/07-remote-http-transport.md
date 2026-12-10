# Spec 07 — Optional remote transport (streamable HTTP) — NOT YET IMPLEMENTED

Status: **spec only (Phase 5 deliverable)**. v1 ships stdio only. This spec defines how to add a
remote mode later without weakening the security model.

## Motivation

stdio covers local agent hosts (OpenCode, Claude Code, Cursor, Codex). A streamable-HTTP mode would
let a shared render box serve multiple agents (e.g. a headless server rendering short-form at
scale). It must not expose the session registry (which holds session credentials).

## Design

- Transport selection via env: `OPENSHOT_MCP_TRANSPORT=stdio|http` (default `stdio`),
  `OPENSHOT_MCP_HTTP_HOST` (default `127.0.0.1` — never bind 0.0.0.0 by default),
  `OPENSHOT_MCP_HTTP_PORT` (default 8765). FastMCP: `mcp.run(transport="http", host=…, port=…)`.
- Auth: required when host is not loopback. `OPENSHOT_MCP_HTTP_TOKEN` (min 32 random chars);
  verify `Authorization: Bearer <token>` in a middleware before any tool call; constant-time compare.
  TLS must be terminated in front (reverse proxy) — never serve plain HTTP on a public interface.
- Session registry isolation: in HTTP mode, `OPENSHOT_SESSION_DIR` becomes a parent and each
  authenticated token gets `OPENSHOT_SESSION_DIR/<sha256(token)[:16]>/` (created 0700), so one
  client can never address another's sessions by guessing IDs.
- Rate/size limits: max request body (edit batches are capped at 256 commands anyway), per-token
  concurrent-session cap, per-call timeouts unchanged (`OPENSHOT_MCP_CALL_TIMEOUT`).
- Tool surface identical to stdio. `session_show` stays disabled in HTTP mode (no local display
  semantics) — `no_display` error.
- Health/ready endpoint for orchestrators: `/healthz` → `{"ok": true, "cli_alive": …}`.

## Open questions

- Multi-tenant vs single-tenant deployment (single shared token is acceptable for v1 of HTTP mode).
- Whether export outputs should be downloadable over HTTP (path allowlist already restricts; add an
  explicit `OPENSHOT_MCP_HTTP_SERVE_OUTPUTS` dir if yes).

## Acceptance criteria (when implemented)

- `pytest` gains `tests/test_http.py`: spin server on an ephemeral loopback port with a token,
  assert 401 without/with wrong token, 200 with token, run one session_start→export smoke over
  HTTP, assert token-A cannot see token-B's sessions, assert registry dirs are per-token.
