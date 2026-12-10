# Spec 05 — Composite workflows (short-form, long-form, motion graphics, captions)

These are higher-level MCP tools implemented **on top of** the Spec 01–04 tools plus companion libraries.
They keep the "one server for the agent" UX: the agent never needs to leave the MCP to get a finished
short or long-form video. Companion deps are imported lazily — core editing works without them.

## 1. `transcribe` (long-form foundation, captions)

- Input: `file_id` or media `path`, `model?` (default `OPENSHOT_MCP_WHISPER_MODEL` = `base`), `language?`,
  `word_timestamps?` (default true).
- Impl: probe with ffprobe → faster-whisper → segments with word-level timings.
- Returns: `{segments: [{start, end, text, words?}], srt_path, json_path, duration}` — SRT/JSON written
  next to a caller-provided output dir (fresh paths only).
- Note: ffmpeg 8.0.1 on this machine has **no whisper filter** — faster-whisper (CTranslate2) is the STT
  path.

## 2. `captions_add`

- Input: `file_id` (audio/video source), `transcript?` (from `transcribe` or caller-provided SRT path),
  `mode`: `caption_effect` (default) | `text_clips` | `srt_file`, styling passthrough (`font`, `size`,
  `place` = lower-third, `color`, `background`, …), `layer?`, `max_chars_per_line?`, `max_lines?`.
- `caption_effect`: create/burn via OpenShot 4.1's native **Caption** effect on the video clip (discover
  properties via `effects_help`), or place timed text clips per caption segment on a high layer via
  `text_add` in one `edit_apply` batch (atomic). `text_clips` mode gives per-clip keyframable styling
  (e.g. karaoke-style word highlighting via `text_color` keyframes — phase 2).
- `srt_file`: just returns the SRT path; burn-in at export time via ffmpeg `subtitles` filter (documented
  in `export_start` description as an external post-step) — OpenShot itself doesn't take SRT directly.
- Vertical/short-form note: known upstream caption-orientation issues on vertical profiles (issue #5476)
  — verify with `timeline_strip` after applying.

## 3. `beat_sync_cuts` (short-form)

- Input: `file_id` (music) or `audio_path`, `clip_ids` or media paths to cut, `bpm?`, `offset_seconds?`.
- Impl: port the **librosa tempo/phase detection + frame-quantized placement** from
  `alecray/openshot-mcp` (MIT — port with attribution in `NOTICE`), quantized to project FPS.
- Output: an `edit_apply` batch (dry-run first) that places/trims clips on the beat grid; returns the
  batch result. 4.1 also has a native **Beat Sync** effect — spec both, let the agent choose.

## 4. `short_form_assemble` (short-form recipe, one call)

- Input: `media_paths[]`, `music_path?`, `vertical?` (default true → `builtin:01080x1920p0030_09-16`),
  `title?`, `captions?` (bool or transcript), `output_path`, `preset?` (default `builtin:tiktok` or
  mp4_x264), export settings passthrough.
- Steps: ensure session → set profile → import media → `beat_sync_cuts` or sequential placement →
  transitions/fades → `text_add` title (lower-third/center, brand styling) → `captions_add` if requested →
  `project_save` (.osp beside output) → `export_validate` → `export_start` (wait per arg) → return
  `{project_path, job_id, output_path}`.
- All steps logged as tool-call traces the agent can inspect; failures leave the session editable
  (undo via `history_undo`).

## 5. `assemble_from_transcript` (long-form)

- Input: `file_id` of the talking-head source (or multiple), `transcript` (from `transcribe`),
  `remove_fillers?` (um/uh…), `remove_long_silences?` (`threshold_seconds?`), `chapter_every_seconds?`,
  `output_dir`.
- Impl: build a cut list from word timings (drop filler/silence ranges; keep min clip length ~0.4 s),
  emit an `edit_apply` batch of `clip.add`/`clip.split`/`clip.remove`, add chapter titles via `text_add`
  at chapter boundaries, then `project_save` + optional `export_start`.
- Long-render safety: frequent `project_save` checkpoints; background export jobs with polling
  (`export_status`), `export_validate` first; frame-range exports for segment previews.

## 6. `batch_export_projects`

- Input: `project_paths[]`, `output_dir?`, `profile?`, `preset?`, `wait?` (default true, `wait_timeout`
  86400), `quality?`, `on_error`: `stop` (default) | `continue`.
- Impl: for each `.osp` — check output path freshness → `project_open` → `export_start(wait)` → next;
  stop on first failure leaving the session inspectable; finally report per-project results. Mirrors the
  CLI's documented batch recipe.

## 7. Motion graphics (two tiers — see strategy doc "Motion graphics & long-form")

- **Tier 1 (native, no deps):** animated text/lower-thirds via `text_add` + `keyframe_set` on
  `location_x/y`, `scale_x/y`, `rotation`, `alpha`; effects (Glow, Beat Sync, Audio Visualization);
  mask transitions. Fully covered by Spec 03 tools.
- **Tier 2 (code-first graphics):** `motion_overlay_import(rendered_path, layer?, position?, start?, end?)`
  → `file_import` + `clip_add` on a high layer (alpha preserved for webm/transparent PNG-sequence videos).
- **Optional `motion_render`** (only when `OPENSHOT_MCP_MOTION_DIR` points at a sidecar project):
  - Sidecar options as of 2026-12: **Remotion** (React; hosted MCP shut down 2026-10-26 → render headless
    with `npx remotion render` from the project dir; Node ≥20 verified here; mind Remotion's license for
    commercial use), **HyperFrames** (HTML/CSS, heygen-com), **Revideo** (MIT), **Motion Canvas**,
    **Manim** (math/technical), or Pillow/cairo frame generation (no extra runtime — good default for
    charts/bars/progress overlays).
  - Tool contract: `motion_render(template, params_json, output_path)` → runs the sidecar's render
    command in `OPENSHOT_MCP_MOTION_DIR` (config-driven, never arbitrary shell), then imports the result
    via `motion_overlay_import`. Template allowlist lives in the sidecar project, not the MCP.
  - Until configured, `motion_render` returns a typed `motion_dir_not_configured` error pointing at
    `motion_overlay_import` for pre-rendered assets.
- Deterministic frame generation (Pillow) can be a built-in composite `chart_overlay` for long-form
  data overlays — phase 2, optional.

## 8. Shared composite rules

- Composites are **multi-step**: log each underlying CLI call; on failure, return which step failed plus
  the session revision so the agent can `history_undo` or continue manually.
- All file outputs use fresh paths (no overwrite), inside `OPENSHOT_MCP_ALLOWED_PATHS` if configured.
- Composites never close/stop the session implicitly.
- Dependencies: `faster-whisper`, `librosa` (optional `Pillow`); all lazily imported with a clear
  `dependency_missing` error naming the pip extra (`openshot-mcp[composites]`).
