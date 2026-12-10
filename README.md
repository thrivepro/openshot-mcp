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
python3 -m venv .venv && .venv/bin/pip install -e ".[dev,composites]"
.venv/bin/python -m pytest -q             # integration suites (needs openshot-cli + ffmpeg)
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

The same stdio entry works for Claude Code (`.mcp.json`), Cursor, Codex.

## User guide

All examples are tool calls your agent makes (or you can make from any MCP client). The golden rule:
**inspect before editing** — call `project_get` / `timeline_overview` first and use the returned
IDs, layer numbers, and revision; never guess.

### 1. First video, step by step

```
server_info                                                    # versions vs versions.lock, reachable sessions
session_start                                                  # new headless session -> session_id
project_get                                                    # profile, layer numbers (e.g. 1000000..5000000), revision
file_import(path="/media/a.mp4")                               # -> file_id
clip_add(file_id=…, layer=1000000, position=0, end=10)          # -> clip_id (end = source trim, exclusive)
text_add(text="Hello", layer=5000000, place="lower-third", duration=3, size=72)
keyframe_set(object="clip", object_id=…, property="scale_x",
             space="clip", unit="seconds", at=0, value=1)     # animate…
keyframe_set(…, at=2, value=1.2, easing="ease-in-out")
timeline_strip(end=10, output="/tmp/preview.png")              # returns an image you can look at
project_save(path="/tmp/out.osp")                              # editable project (never overwritten)
export_validate(output="/tmp/out.mp4")
export_start(output="/tmp/out.mp4", wait=true)                 # rendered MP4
```

Multi-step edits should go through one atomic batch: `edit_apply(edits=[…], dry_run=true)` first,
then apply with `expect_revision` from `project_get`. `history_undo` reverses a whole batch.

### 2. Short-form in one call (vertical, beat-synced, titled, captioned)

```
short_form_assemble(media_paths=["/clips/a.mp4", "/clips/b.mp4"],
                    output_path="/tmp/short.mp4",               # saves /tmp/short.osp too
                    music_path="/audio/song.mp3",               # optional -> beat-synced cuts
                    title="My short", captions=true,            # captions = whisper transcription
                    vertical=true)                              # 1080x1920p30 + tiktok preset
```

Lower-level alternative: `beat_sync_cuts(media_paths=[…], audio_path="/audio/song.mp3")`.

### 3. Long-form from a talking-head video

```
transcribe(path="/talks/lecture.mp4", output_dir="/tmp/out")   # word-level transcript + SRT
assemble_from_transcript(path="/talks/lecture.mp4",             # drops "um"/long pauses
                         chapter_every_seconds=300,
                         output_osp="/tmp/lecture.osp")
captions_add(path="/talks/lecture.mp4", mode="text_clips")      # or caption_effect | srt_file
batch_export_projects(project_paths=["/tmp/lecture.osp"], output_dir="/tmp/renders")
```

### 4. Motion graphics

- Simple animated titles/lower-thirds: native — `text_add` + `keyframe_set` (see §1).
- Code-first graphics (kinetic type, branded intros, charts): render with a sidecar and overlay:

```
motion_render(template="lower-third", output_path="/tmp/lt.webm",
              params={"text": "Big news"})                      # needs OPENSHOT_MCP_MOTION_DIR
                                                                  # (see examples/motion-sidecar/)
motion_overlay_import(path="/tmp/lt.webm")                      # top layer; alpha preserved for .webm
```

### 5. Exporting variants

```
export_start(output="/tmp/short-vertical.mp4", profile="builtin:01080x1920p0030_09-16",
             preset="builtin:tiktok", wait=false)              # -> job_id, poll export_status(job_id)
export_start(output="/tmp/excerpt.mp4", start_frame=1, end_frame=90)   # 3 s @ 30 fps
```

Per-job `profile` never changes the project profile. Existing outputs are never overwritten.

### 6. Troubleshooting

| Symptom | Fix |
|---|---|
| `session_required` | `session_list` → `session_adopt(session_id=…)`, or `session_start` |
| `revision_mismatch` | re-run `project_get` / `timeline_overview`, re-issue the batch with the new `expect_revision` |
| `timeout` | NOT a failure — `operation_get(operation_id=…)` / `export_status(job_id=…)` before retrying |
| `output_exists` | choose a fresh output path (by design) |
| `contract_drift` | CLI JSON changed (daily build) — check `server_info` → `version_match`; pin/upgrade OpenShot |
| `dependency_missing` | `pip install 'openshot-mcp[composites]'` |
| `no_display` (`session_show`) | headless server — `project_save` the `.osp` and open it in desktop OpenShot instead |
| `path_not_allowed` | adjust `OPENSHOT_MCP_ALLOWED_PATHS` |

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

Phases 0–5 implemented (v0.2.0): **90 tools** — 82 core (lifecycle, project, profiles, media,
timeline/clips/transitions, text, effects, keyframes, batch/history/operations, export, image
previews) + 8 composites (`transcribe`, `captions_add`, `beat_sync_cuts`, `short_form_assemble`,
`assemble_from_transcript`, `batch_export_projects`, `motion_overlay_import`, `motion_render`).
Tests green: `pytest` = 3 integration suites (smoke, all core wrappers, composites) against real
headless sessions, plus a soak test (`pytest -o addopts="" -m soak`: 250+ edits + checkpoint saves +
export + process-leak check in one session). CI via `bitbucket-pipelines.yml` (default: integration
tests + wheel build; custom `soak` pipeline). v0.2.0 — see `CHANGELOG.md`. Project plan with
finished/pending milestones: [`docs/PROJECT-PLAN.md`](docs/PROJECT-PLAN.md).
