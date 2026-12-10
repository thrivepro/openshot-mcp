# Spec 00 — Architecture

## 1. Overview

```
Agent host (OpenCode, Claude Code, Cursor, Codex, ...)
   │  MCP over stdio (v1; streamable-HTTP explicitly out of scope for v1)
   ▼
openshot-mcp server  (Python 3.14 + FastMCP)
   │  - owns session lifecycle (start/reuse/stop headless sessions)
   │  - one asyncio subprocess per tool call: openshot-cli --session <id> <group> <cmd> [args]
   │  - env per call: QT_QPA_PLATFORM=offscreen, OPENSHOT_SESSION, OPENSHOT_SESSION_DIR
   │  - parses JSON stdout / JSON stderr, maps to MCP results & errors
   ▼
openshot-cli client ──► session host process (headless Qt; holds live project, undo history, export jobs)
   │                       │
   │                       ├──► .osp project files (human-reviewable, GUI hand-off via `session show`)
   │                       └──► MP4/audio/image exports (snapshot semantics, never overwrite)
   ▼
companion libs (composites only, Spec 05): ffprobe/ffmpeg, faster-whisper, librosa,
   optional Pillow/cairo frames, optional sidecar renderer (Remotion/HyperFrames/Revideo) project dir
```

Key insight (verified 2026-12-10): the CLI client process is short-lived and cheap — all heavy state lives
in the persistent **session host**, so spawning one CLI process per MCP tool call is the right model.
`session serve` (foreground supervisor mode) is not needed for v1.

## 2. CLI invocation contract (verified on this machine, OpenShot 4.1.1 daily)

- Binary: `openshot-cli` (configurable via `OPENSHOT_CLI`, default resolved from PATH; fall back to
  `openshot-qt --cli`).
- Shape: `openshot-cli [--session ID] [--timeout SEC] <group> <cmd> [flags]` — global flags **before** the
  command group. JSON args: inline JSON, `@file.json`, or `-` (stdin) via `--json` where supported.
- Success: stdout = `{"ok": true, "result": …}`, exit 0.
- Failure: stderr = JSON error object, exit 1. Argument-parser errors: exit 2.
- Session selection: `--session` flag, or `OPENSHOT_SESSION` env var. If exactly one reachable session
  exists, selection is automatic; otherwise the CLI errors `session_required`.
- Registry: `~/.openshot_qt/sessions` by default; override with `OPENSHOT_SESSION_DIR` (contains
  credentials — see Spec 06 security).

### Server-side runner rules

- One `asyncio.create_subprocess_exec` per tool call; **never** a shell (no injection surface); args passed
  as a list. Large JSON payloads (`edit apply`, advanced export config) go via a temp file (`@path`) or
  stdin (`-`), never interpolated into a command line.
- Per-call wall-clock timeout (default 120 s, config `OPENSHOT_MCP_CALL_TIMEOUT`), mapped to CLI
  `--timeout` (default 30 s) for the request itself. On timeout: return a typed error carrying any
  `operation_id`/`job_id` the CLI emitted and the guidance "check `operation_get`/`export_status` before
  retrying — a timeout does not mean the mutation failed".
- Env for every call: `QT_QPA_PLATFORM=offscreen` (unless a desktop session is targeted), `OPENSHOT_SESSION`
  (current session), `OPENSHOT_SESSION_DIR` (server-controlled private dir), plus `PATH` passthrough.

## 3. Server state & session management

- Server keeps a single **current session** (the common case) plus a registry of known session IDs
  (`session_id` may be passed explicitly to any tool to target another session; default = current).
- `session_start` (optionally `--project`) sets current session; `session_list` refreshes the registry;
  `session_adopt` lets the user attach an existing editor/session ID.
- If the current session disappears (crash, `session stop`), the next tool call returns a typed
  `session_required` error listing reachable sessions — never auto-start silently mid-edit.
- Sessions started by the server are headless; `session_show` is only offered when a display is available
  (env `DISPLAY` set) and is documented as the human-review hand-off.

## 4. Config (env vars, all optional)

| Var | Default | Purpose |
|---|---|---|
| `OPENSHOT_CLI` | `openshot-cli` from PATH | CLI binary (or `openshot-qt --cli` split form) |
| `OPENSHOT_SESSION_DIR` | `~/.openshot-mcp/sessions` | Private session registry (chmod 700) |
| `OPENSHOT_MCP_CALL_TIMEOUT` | `120` | Per-call wall-clock timeout (seconds) |
| `OPENSHOT_MCP_CLI_TIMEOUT` | `30` | Passed as CLI `--timeout` |
| `OPENSHOT_MCP_TOOL_PREFIX` | `""` | Optional prefix for all tool names (collision avoidance) |
| `OPENSHOT_MCP_MAX_IMAGE_BYTES` | `8_000_000` | Cap for image content returned to the agent |
| `OPENSHOT_MCP_ALLOWED_PATHS` | unset = any | Optional allowlist (colon-separated) for file/project/output paths |
| `OPENSHOT_MCP_WHISPER_MODEL` | `base` | faster-whisper model for composites |
| `OPENSHOT_MCP_MOTION_DIR` | unset | Sidecar motion-graphics project dir (enables `motion_render`) |
| `OPENSHOT_MCP_LOG_LEVEL` | `INFO` | Logging |
| `OPENSHOT_MCP_VERSIONS_LOCK` | bundled `versions.lock` | Pinned openshot/libopenshot/ffmpeg versions for `server_info` |

## 5. Result & error envelope

Tool results (success) — MCP `CallToolResult` with `structuredContent`:

```json
{
  "ok": true,
  "tool": "clip_add",
  "session_id": "…",
  "cli": {"cmd": ["clip", "add", …], "exit_code": 0},
  "result": { /* CLI result, verbatim */ }
}
```

Errors — MCP tool error (isError) with `structuredContent`:

```json
{
  "ok": false,
  "tool": "clip_add",
  "error": {
    "code": "revision_mismatch | session_required | invalid_params | cli_error | timeout | not_found | path_not_allowed | export_failed | …",
    "message": "human-readable",
    "cli_error": { /* verbatim stderr JSON when present */ },
    "exit_code": 1,
    "hint": "e.g. 'check operation_get <id> before retrying' / 'pass --expect-revision <n> from project_get'"
  }
}
```

Mapping table lives in Spec 06 §5; the server classifies by the CLI error JSON fields (`error`/`code`/
`details`) and exit code, never by parsing English messages (fallback: `cli_error`).

## 6. Tool naming

Flat snake_case names mirroring CLI groups: `session_start`, `project_get`, `file_import`, `clip_add`,
`clip_keyframe_set`, `effects_add`, `text_add`, `edit_apply`, `export_start`, `captions_add`, …
Optional `OPENSHOT_MCP_TOOL_PREFIX`. Full inventory in Spec 01.

## 7. Repo layout (implementation target)

```
openshot-mcp/
├── pyproject.toml            # hatchling; console script: openshot-mcp = openshot_mcp.server:main
├── README.md
├── versions.lock             # pinned openshot/libopenshot/ffmpeg + python deps
├── docs/specs/…              # these specs
├── src/openshot_mcp/
│   ├── server.py             # FastMCP app, tool registration, main()
│   ├── config.py             # env-var config (pydantic-settings)
│   ├── cli.py                # subprocess runner: build argv, env, temp files, JSON parse, timeout
│   ├── errors.py             # CLI→MCP error classification
│   ├── sessions.py           # current-session state, registry, lifecycle
│   ├── paths.py              # path allowlist + fresh-output-path enforcement
│   ├── images.py             # PNG → MCP image content, size caps
│   ├── tools/
│   │   ├── lifecycle.py      # session_*, server_info
│   │   ├── project.py        # project_*, profile_*
│   │   ├── media.py          # file_*
│   │   ├── timeline.py       # clip_*, transition_*, timeline_*
│   │   ├── text.py           # text_*
│   │   ├── effects.py        # effects_*
│   │   ├── keyframes.py      # *_keyframe_* (shared helper for clip/transition/effects)
│   │   ├── batch.py          # edit_*, history_*, operation_*
│   │   ├── export.py         # export_*
│   │   └── composites.py     # transcribe, captions_add, beat_sync_cuts, short_form_assemble, …
│   └── composites/
│       ├── whisper.py        # faster-whisper wrapper → segments/words/SRT
│       ├── beatgrid.py       # librosa beat grid (ported from alecray/openshot-mcp, MIT — see NOTICE)
│       ├── assembly.py       # transcript/silence → cut lists → edit apply batches
│       └── motion.py         # overlay import; optional sidecar render via OPENSHOT_MCP_MOTION_DIR
├── NOTICE                    # MIT attribution for ported beat-grid/safe-write code
├── tests/                    # pytest; fixtures spin a real headless session
└── scripts/smoke.sh          # end-to-end smoke test
```

## 8. Dependencies

- Runtime: `fastmcp` (brings `mcp`, pydantic), Python ≥3.11 (developed on 3.14).
- Composites (import lazily so core works without them): `faster-whisper`, `librosa`, optional `Pillow`.
- External binaries required: `openshot-cli` (or `openshot-qt`), `ffmpeg`/`ffprobe` for composites.
- Optional: Node ≥20 + sidecar project when `OPENSHOT_MCP_MOTION_DIR` is set.
