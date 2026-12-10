# openshot-mcp — Project Plan

Last updated: 2026-12-10 · Repo: `git@ssh.bitbucket.org:thrive-ke/openshotmcp.git` (branch `main`)
Strategy & research: [`../OpenShot video automation options.md`](../OpenShot%20video%20automation%20options.md) · Specs: [`specs/`](specs/) · Code: [`../src/openshot_mcp/`](../src/openshot_mcp/)

## Goal

Give AI agents programmatic control to **create short-form and long-form videos** with OpenShot:
agents drive a persistent headless OpenShot session through one MCP server (stdio), producing an
**editable `.osp` project + a rendered MP4** in one pipeline, with GUI hand-off (`session_show`)
for human review. Motion graphics come from code-first sidecars composited as overlays; captions
come from faster-whisper; beat-sync from a ported librosa beat grid.

## Architecture (one paragraph)

Agent host (OpenCode / Claude Code / Cursor / Codex) → **MCP over stdio** → `openshot-mcp`
(Python + FastMCP) → per-tool `asyncio` subprocess of **`openshot-cli --session <id> …`** →
persistent headless session host (holds project, undo history, export jobs) → `.osp` + MP4.
The server is a thin typed wrapper: JSON in/out, typed error envelope, no shell, no-overwrite,
private session registry, version self-check (`server_info` vs `versions.lock`), contract-drift
detection. Companion libs (faster-whisper, librosa, ffmpeg, optional sidecar) only serve the
composite tools.

## Stack

| Layer | Choice |
|---|---|
| MCP server | Python 3.14 + FastMCP 4.2.8, stdio (v1) |
| Engine | `openshot-cli` (OpenShot 4.1.1 daily, libopenshot 1.1.1) — JSON CLI |
| Process/media | asyncio subprocess, ffmpeg/ffprobe 8.0.1 |
| Composites | faster-whisper 1.2.1 (av pinned <17), librosa 1.0.1, Pillow; optional Remotion/HyperFrames sidecar via `OPENSHOT_MCP_MOTION_DIR` + `templates.json` allowlist |
| Tests | pytest; integration tests spin real headless sessions |
| Repo/dist | Bitbucket `thrive-ke/openshotmcp`, hatchling, console script `openshot-mcp`, extras `[composites]`/`[dev]` |

## Milestones & status

| # | Phase | Scope | Status |
|---|---|---|---|
| 0 | Scaffold | repo, `pyproject`, runner, error mapping, session manager, lifecycle tools, `server_info`, stdio wiring, smoke test | ✅ done |
| 1 | Project/media/profiles | `project_*`, `profile_*`, `project_profile_*`, `file_*`, image previews | ✅ done |
| 2 | Timeline editing | clips (add/set/adjust/split/fade/motion/look/speed/repeat/waveform/remove), transitions, text, effects, keyframes (full op set), `edit_*`, `history_*`, `operation_*`, timeline views/images | ✅ done |
| 3 | Export | presets/capabilities/validate/start/status/list, async jobs, per-job profiles, frame ranges, no-overwrite | ✅ done |
| 4 | Composites | `transcribe`, `captions_add` (text_clips/caption_effect/srt_file), `beat_sync_cuts`, `short_form_assemble`, `assemble_from_transcript`, `batch_export_projects`, `motion_overlay_import`, `motion_render` | ✅ done |
| 5 | Hardening & distribution | soak test (250+ edits + checkpoint saves + export + process-leak check in one session), Bitbucket Pipelines CI (default: integration + wheel build; custom `soak` pipeline), packaging (classifiers, CHANGELOG, v0.2.0, wheel build verified), example sidecar `examples/motion-sidecar/` (Pillow renderer + templates.json + Remotion variant), spec 07 (optional streamable-HTTP; spec-only) | ✅ done (PyPI publish itself is a manual step; HTTP mode implemented only as spec) |

**Tool count: 90 MCP tools** (82 core + 8 composites). Tests: **3/3 suites green** —
`test_smoke` (end-to-end: session→import→clip→text→keyframe→validate→export MP4→save→stop),
`test_wrappers` (all core tool groups against a real session), `test_composites`
(transcribe/captions×3 modes/beat-sync at explicit 120 BPM/transcript assembly/short-form
end-to-end export/batch export/motion overlay/motion_render error path).

## Feature checklist (user-facing capabilities)

- [x] Headless session lifecycle + adopt running GUI editor + GUI hand-off
- [x] Editable `.osp` + MP4 in one pipeline; save separately from export
- [x] Short-form: vertical 9:16 profiles, tiktok/shorts presets, beat-synced placement, titles, captions, one-call `short_form_assemble`
- [x] Long-form: whisper transcription, filler/silence cutting, chapter titles, `assemble_from_transcript`, `batch_export_projects`
- [x] Captions: text clips / native Caption effect / SRT file (+ffmpeg burn-in at export)
- [x] Motion graphics: native animated text/effects/keyframes + code-first sidecar overlays (`motion_overlay_import`, optional `motion_render`)
- [x] Agent visual loop: timeline/file thumbnails & contact sheets as MCP image content
- [x] Safety: atomic batches with dry-run + revisions, undo/redo, timeout-safe retries via operation IDs, no-overwrite outputs, path allowlist, private credential registry, contract-drift errors
- [x] Long-headless-session soak benchmark (no published data existed — `tests/test_soak.py` generates ours: 250+ edits, checkpoint saves, export, leak check; CI custom pipeline)
- [x] CI (`bitbucket-pipelines.yml`) + packaging (v0.2.0, CHANGELOG, classifiers, wheel build verified in CI)
- [x] Example motion sidecar (`examples/motion-sidecar/`)
- [ ] Optional remote/streamable-HTTP mode (spec 07 written; implementation pending)
- [ ] Publish to PyPI (manual, needs credentials)

## How to run

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev,composites]"
.venv/bin/python -m pytest -q                 # 3 integration suites (needs openshot-cli + ffmpeg)
.venv/bin/python scripts/smoke.py              # quick end-to-end
```

Agent wiring (OpenCode `~/.config/opencode/opencode.jsonc`; same stdio entry for Claude Code/Cursor/Codex):

```jsonc
"mcp": { "openshot": { "type": "local",
  "command": ["/path/to/openshot-mcp/.venv/bin/openshot-mcp"],
  "enabled": true, "timeout": 120000,
  "environment": { "OPENSHOT_SESSION_DIR": "/home/you/.openshot-mcp/sessions" } } }
```

Recommended agent flow: `server_info` → `session_start`/`session_adopt` → `project_get` → edit →
`project_save` + `export_start` (or `short_form_assemble` / `assemble_from_transcript` /
`batch_export_projects`).

## Risks (top)

1. **Experimental/daily CLI contract** — mitigated by `versions.lock` + `server_info` + `contract_drift` errors; fallback plan: `.osp`-generation or FFmpeg/Remotion pipeline.
2. **No long-session reliability data** — Phase 5 soak tests; frequent `project_save` checkpoints.
3. **Codec/GPU variance** — `export_validate` before renders; explicit `--encoder software` fallback.
4. **faster-whisper/PyAV pin** — `av<17` pinned in `[composites]` (PyAV 17+ removed `metadata_errors`).

## Next up (post-Phase-5 backlog, in priority order)

1. Publish v0.2.0 to PyPI (manual step: `python -m build && twine upload`)
2. Implement spec 07 (streamable-HTTP transport) when a shared render box is needed
3. Expand `examples/motion-sidecar/` into a real Remotion project template
4. Watch the daily-build contract: rerun `server_info` + full pytest on each OpenShot upgrade; `versions.lock` bumps with each tested release
