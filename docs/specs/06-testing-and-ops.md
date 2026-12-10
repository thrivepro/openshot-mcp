# Spec 06 — Testing, security & operations

## 1. Version pinning & drift

- `versions.lock` (bundled, committed): openshot-qt / libopenshot / ffmpeg / fastmcp / python versions +
  a hash of the CLI help output. `server_info` compares live versions → `match` + warnings (Spec 02 §4).
- The local install is a **daily** 4.1.1 and the CLI is explicitly experimental: treat contract drift as
  expected. Any tool call whose JSON doesn't match the expected envelope → `contract_drift` error including
  the raw payload (truncated), so we can diff and adapt.
- Test matrix: run the smoke suite against (a) the installed daily and (b) a pinned release in a
  container/venv when available. Codec availability differs per OS — always `export_validate` in tests
  before asserting render success.

## 2. Smoke suite (`scripts/smoke.sh` + `tests/test_smoke.py`)

End-to-end against a real headless session (this exact flow was verified manually on 2026-12-10):

1. `server_info` → CLI reachable, versions reported.
2. `session_start` → session_id; `session_status` → revision 0.
3. Generate test media with ffmpeg (2 s color clip + sine tone, 1280x720@30; plus a 1080x1920 vertical variant).
4. `project_get` → read layer number; `project_profile_set` vertical for short-form test.
5. `file_import` media → file_id; `clip_add` at position 0, layer → clip_id.
6. `text_add` lower-third → text clip; `clip_fade`; `keyframe_set` scale 1→1.2 with `--easing ease-in-out`;
   `keyframe_preview` sanity.
7. `edit_apply` dry-run → apply a 2-command batch with `$ref` → one undo group; `history_undo` → verify.
8. `timeline_overview` → item present; `timeline_strip` → image content non-empty, under size cap.
9. `export_validate` → `export_start(wait: true, wait_timeout: 300)` → MP4 exists, ffprobe duration ≈ 2 s.
10. `project_save` fresh path → `.osp` exists; `session_stop` (with save) → registry empties.
11. Negative tests: mutation on stopped session → `session_required`; `edit_apply` with bad `$ref` → dry-run
    fails, revision unchanged; `export_start` to existing path → `output_exists`; timeout on a mutation →
    error carries operation guidance.

## 3. pytest structure

- `tests/conftest.py`: session-scoped fixture that starts one headless session per test module
  (env `QT_QPA_PLATFORM=offscreen`, `OPENSHOT_SESSION_DIR` in a tmp dir, chmod 700), yields a client
  wrapper around the tool functions, tears down with `session_stop --discard`.
- `tests/test_cli_contract.py`: runner-level (argv building, temp-file JSON, stdin, timeout, exit-code
  mapping) with a fake CLI shell script.
- `tests/test_tools_*.py`: one file per tool group, using the real session (marked `integration`).
- `tests/test_composites.py`: whisper on a tiny generated audio (model `tiny`), beat grid on a synthetic
  click track (assert BPM within tolerance), batch apply refs.
- `tests/test_soak.py` (phase 5, marked `soak`): long session — 200+ sequential edits + a 10-min export,
  checkpoint saves every N ops, assert revision consistency and no leaked CLI processes (`pgrep -f
  openshot`). No published benchmarks exist for headless reliability — these tests create ours.

## 4. Security model

- Session registry (`OPENSHOT_SESSION_DIR`, default `~/.openshot-mcp/sessions`) contains credentials:
  dir created 0700, never logged, never returned by tools (session IDs are fine; registry contents are not).
- `OPENSHOT_MCP_ALLOWED_PATHS` (optional colon-separated allowlist) enforced in `paths.py` for every
  file/project/output/import path — blocks path traversal outside the workspace when enabled.
- No shell invocation anywhere; args as argv lists; big JSON via temp files with 0600 in a private tmp dir.
- stdio only in v1 → no network surface. (HTTP transport is a future spec with auth + registry isolation.)
- Composite sidecar rendering (`motion_render`) is allowlisted to `OPENSHOT_MCP_MOTION_DIR` + its own
  template names; no arbitrary commands.
- Logs (`OPENSHOT_MCP_LOG_LEVEL`) redact session IDs beyond the last 4 chars and never log registry paths'
  contents.

## 5. Error mapping table (errors.py)

| Condition | CLI signal | MCP `error.code` | Hint |
|---|---|---|---|
| No/ambiguous session | `session_required` | `session_required` | run `session_list`, `session_adopt` |
| Revision conflict | `--expect-revision` failure | `revision_mismatch` | re-run `project_get`/`timeline_overview`, re-issue batch |
| Bad input | exit 1, field errors | `invalid_params` | echo `details` (field, expected, received, correction) |
| Parser misuse | exit 2 | `usage_error` | fix args per `cli_error` |
| Mutation timeout | exit 1 + operation id | `timeout` | "not necessarily failed — `operation_get <id>` before retry" |
| Export wait timeout | exit 1 + job id | `export_wait_timeout` | job still running — poll `export_status` |
| Export failure | exit 1 + job details | `export_failed` | inspect job payload; try `export_validate`, `--encoder software` |
| Incompatible settings | `incompatible_export` | `incompatible_export` | change `details.cause.path` |
| Output exists | CLI refusal | `output_exists` (wrapper pre-check too) | choose a fresh path |
| Session gone | session unreachable | `session_required` | `session_list`; never auto-start mid-edit |
| Locked track / bounds | exit 1 | `cli_error` | verbatim CLI error |
| Path outside allowlist | — (wrapper) | `path_not_allowed` | adjust `OPENSHOT_MCP_ALLOWED_PATHS` |
| Image too large | CLI refusal | `image_too_large` | reduce width/height/count |
| Unexpected JSON shape | — (wrapper) | `contract_drift` | raw payload attached; check versions |
| Missing optional dep | — | `dependency_missing` | `pip install openshot-mcp[composites]` |
| No display for `session_show` | — (wrapper) | `no_display` | save `.osp`, open in desktop session |

## 6. Agent-host wiring

- OpenCode (`~/.config/opencode/opencode.jsonc`):
  ```jsonc
  "mcp": {
    "openshot": {
      "type": "local",
      "command": ["python3", "-m", "openshot_mcp"],   // or the installed console script
      "enabled": true,
      "timeout": 120000,
      "environment": {
        "OPENSHOT_SESSION_DIR": "/home/you/.openshot-mcp/sessions",
        "OPENSHOT_MCP_WHISPER_MODEL": "base"
      }
    }
  }
  ```
- Same stdio entry works for Claude Code (`.mcp.json`), Cursor, Codex — document the generic form in README.
- The agent should call `server_info` once at session start, then `session_start` (or `session_adopt`).

## 7. Release checklist

- [ ] `versions.lock` regenerated on the pinned release; `server_info` match on CI image
- [ ] smoke suite green on release + daily build
- [ ] soak test green (phase 5)
- [ ] README: quickstart, tool list, composite recipes, security notes, limitations (experimental CLI,
      daily builds, no long-session benchmarks, vertical-caption issue #5476)
- [ ] `NOTICE` with MIT attribution for the ported beat-grid / safe-write code from `alecray/openshot-mcp`
- [ ] License: MIT (consistent with the ecosystem)
- [ ] `openshot-mcp[composites]` extra declared; lazy imports verified by importing the server without them
