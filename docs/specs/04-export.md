# Spec 04 — Export & rendering

## 1. Principles

- Exports are **immutable snapshots** of the timeline at job start — later edits never affect a running
  job, and editing continues while a job runs.
- **Existing outputs are never overwritten.** The wrapper additionally checks the destination and fails
  fast with `output_exists` before calling the CLI.
- Exporting does **not** save the `.osp` — tool descriptions remind agents to `project_save` separately.
- Always offer `export_validate` before real renders on a new machine/settings combo: it opens encoders +
  container in an isolated process without writing a file; failures come back as `incompatible_export`
  with `details.cause.path` naming the setting to change.

## 2. Settings resolution (precedence, per `export capabilities`)

project defaults → preset → advanced JSON → explicit flags (profile/quality/range). Tools:

- `export_presets(preset_id?)` → `export preset list/get` (verified: includes `builtin:format_mp4_x264`,
  `tiktok`, `youtube_shorts`, `instagram_reels`, `youtube_4K`, …).
- `export_capabilities()` → config schema (`mode`, `format`, `video_codec`, `audio_codec`, bitrates,
  `quality_mode` bitrate|crf|cqp|qp, `video_options`/`audio_options` native FFmpegWriter options,
  `hardware`, `threads`, …) + compiled codec availability. Note: availability = compiled support, not
  physical GPU; device availability is checked by the worker.
- Per-job `--profile` (e.g. `builtin:01080x1920p0030_09-16` for vertical) **does not change the project
  profile**; `--from-file FILE_ID` matches a source exactly (`--create-custom` allowed).
- `--encoder auto|gpu|software`: `auto` prefers GPU H.264 and reports rejected candidates +
  `encoder_selection` fallback; `gpu` fails rather than silently falling back; explicit preset/JSON choices
  keep their own behavior.
- Frame ranges: `--start-frame/--end-frame`, 1-based inclusive at **export** FPS (e.g. frames 1–90 @30 fps
  = 3 s excerpt) — used for long-form segment previews.
- Modes via advanced JSON: `video_audio` (default), `video`, `audio` (e.g. wav/mp3), `image_sequence`
  (png/jpg to a **new** directory).

## 3. Job model (server-side async registry)

- `export_start(output, preset?, profile?, quality?, encoder?, config?, start_frame?, end_frame?, wait?,
  wait_timeout?)` → default `wait: false`: returns `{job_id, status: "queued|running"}` immediately.
  With `wait: true` the server passes `--wait --wait-timeout` (default 600 s, configurable) and blocks the
  tool call until done; on wait-timeout the CLI exits 1 **but the job keeps running** — the error carries
  `job_id` and the hint to poll `export_status`.
- `export_status(job_id, wait?)` → progress/result/failure (`--wait` supported).
- `export_list()` → all jobs incl. completed/failed with outputs. `export_cancel(job_id)` → cancels and
  removes partial output.
- Server keeps an in-memory job registry (job_id → output path, settings, started_at) for convenience;
  the CLI remains the source of truth.
- Failures/cancellations/wait-timeouts exit 1 with job details — mapped to `export_failed` /
  `export_cancelled` / `export_wait_timeout` typed errors with the job payload attached.
- Long-form rendering guidance in tool descriptions: prefer background jobs + polling for long renders;
  use frame-range exports for segment previews; `export validate` first on untested codec/profile combos;
  software encoder (`--encoder software`) as the deterministic fallback.

## 4. Multi-profile & batch exports

- Same timeline → multiple outputs with different `--profile` (720p/1080p/square/portrait), each to a
  fresh path; keep edits unchanged between jobs for matching versions. Framing can change with aspect
  ratio — preview each output (`timeline_strip` won't reflect per-job profile; use a short frame-range
  export instead).
- Batch over projects: loop `project open` → `export_start(wait: true, wait_timeout: 86400)` per `.osp`
  (composite `batch_export_projects`, Spec 05). Pre-check: project exists, output doesn't; stop on first
  failure and leave the session inspectable.
