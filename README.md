# openshot-mcp

An MCP server that gives AI agents programmatic control of **OpenShot 4.1+** through its
`openshot-cli` JSON command surface — sessions, projects, media, clips, text, effects, keyframes,
batch edits, and headless rendering. Agents get an **editable `.osp` project plus a rendered MP4**
in one pipeline, with GUI hand-off (`session_show`) for human review.

- Strategy & research: [`OpenShot video automation options.md`](OpenShot%20video%20automation%20options.md)
- Specs: [`docs/specs/`](docs/specs/) (start at [00-architecture.md](docs/specs/00-architecture.md))

## How it works

```
Agent host (OpenCode / Claude Code / Cursor / Codex) --stdio MCP--> openshot-mcp (Python + FastMCP)
        --asyncio subprocess--> openshot-cli --session <id> <cmd>  -->  headless session host
                                                                    -->  .osp + MP4
```

The server is a thin typed wrapper: every tool spawns `openshot-cli`, passes JSON, parses JSON, maps
errors (see `docs/specs/06-testing-and-ops.md` §5). All editing state lives in the persistent headless
session, so per-call process spawn is cheap.

## Requirements

- `openshot-cli` on PATH (OpenShot ≥ 4.1; override with `OPENSHOT_CLI`, e.g. `"openshot-qt --cli"`)
- Python ≥ 3.11, `pip install .` (optionally `.[composites]` for whisper/beat-sync composites)
- `ffmpeg`/`ffprobe` for test media and composites
- Headless operation sets `QT_QPA_PLATFORM=offscreen` automatically

## Quickstart

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/python scripts/smoke.py        # end-to-end: session -> import -> clip -> text -> keyframe -> export MP4
```

## Wiring into an agent host (OpenCode example)

```jsonc
// ~/.config/opencode/opencode.jsonc
"mcp": {
  "openshot": {
    "type": "local",
    "command": ["/path/to/openshot-mcp/.venv/bin/openshot-mcp"],
    "enabled": true,
    "timeout": 120000,
    "environment": {
      "OPENSHOT_SESSION_DIR": "/home/you/.openshot-mcp/sessions"
    }
  }
}
```

The same stdio entry works for Claude Code (`.mcp.json`), Cursor, Codex. Recommended first calls for
an agent: `server_info` → `session_start` (or `session_adopt`) → `project_get` → edit → `project_save`
+ `export_start`.

## Configuration (env vars)

| Var | Default | Purpose |
|---|---|---|
| `OPENSHOT_CLI` | `openshot-cli` | CLI binary (may include args, e.g. `"openshot-qt --cli"`) |
| `OPENSHOT_SESSION_DIR` | `~/.openshot-mcp/sessions` | Private session registry (holds credentials; created 0700) |
| `OPENSHOT_MCP_CALL_TIMEOUT` | `120` | Per-tool-call wall-clock timeout (s) |
| `OPENSHOT_MCP_CLI_TIMEOUT` | `30` | Passed to CLI `--timeout` |
| `OPENSHOT_MCP_TOOL_PREFIX` | `""` | Prefix for all tool names |
| `OPENSHOT_MCP_ALLOWED_PATHS` | unset | Colon-separated allowlist for file/project/output paths |
| `OPENSHOT_MCP_WHISPER_MODEL` | `base` | faster-whisper model (composites) |
| `OPENSHOT_MCP_MOTION_DIR` | unset | Sidecar motion-graphics project dir (enables `motion_render`) |
| `OPENSHOT_MCP_LOG_LEVEL` | `INFO` | Logging level (stderr) |

## Safety rules baked in

- A timeout never triggers blind retries — errors carry `operation_id`/`job_id` and guidance.
- Exports and saves never overwrite existing files.
- The session registry is private and never exposed by tools.
- No shell invocation anywhere; large JSON goes via temp files, not command lines.

## Status

Phases 0–4 implemented: **90 tools** — 82 core (lifecycle, project, profiles, media,
timeline/clips/transitions, text, effects, keyframes, batch/history/operations, export, image
previews) + 8 composites (`transcribe`, `captions_add`, `beat_sync_cuts`, `short_form_assemble`,
`assemble_from_transcript`, `batch_export_projects`, `motion_overlay_import`, `motion_render`).
Tests green: `pytest` = 3 integration suites (smoke, all core wrappers, composites) against real
headless sessions, plus a soak test (`pytest -o addopts="" -m soak`: 250+ edits + checkpoint saves +
export + process-leak check in one session). CI via `bitbucket-pipelines.yml` (default: integration
tests + wheel build; custom `soak` pipeline). v0.2.0 — see `CHANGELOG.md`. Project plan with
finished/pending milestones: [`docs/PROJECT-PLAN.md`](docs/PROJECT-PLAN.md).
