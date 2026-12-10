# Spec 02 — Session & project lifecycle

## 1. Session model

- The server owns a **current session** (default target for all session-scoped tools) and a best-effort
  registry of reachable session IDs (refreshed by `session_list`).
- `session_start(project?)` → runs `session start [--project P]` → stores `result.session_id` as current.
  New sessions are **headless** (`QT_QPA_PLATFORM=offscreen` in the child env).
- `session_adopt(session_id)` → verifies with `session status`, then sets current. Use this to attach to an
  already-running GUI editor (the "agent builds, human polishes" loop).
- `session_stop(discard?)` / `session_close(save?, overwrite?, discard?)` → lifecycle teardown. The wrapper
  surfaces the CLI's refusal (unsaved edits / active exports) as a typed error with a hint
  ("save first via `project_save`, or pass `discard: true`").
- If the current session vanishes (crash/stop), session-scoped tools fail with `session_required` listing
  `session_list` output. **Never silently start a new session mid-edit.**
- `session_show` → `session show` (GUI hand-off, preserves live project + undo history). Only expose/enable
  when `DISPLAY` is set; otherwise return a typed `no_display` error explaining to save the `.osp` and open
  it in a desktop session.

## 2. Project semantics

- `project_open(path, discard?)` → `project open` — replaces the current session's project; refuses to
  discard unsaved edits unless `discard: true`.
- `project_get()` → the **inspection entry point**: returns revision, profile (width/height/fps), sample
  rate, layers (`[{id, label, number, lock}]` — layer **numbers** are what `clip add --layer` expects),
  and counts. Tool descriptions must tell agents: call `project_get` first; use returned layer numbers and
  revision (`--expect-revision`) — never guess.
- `project_save(path, overwrite?)` → default **refuse existing files**; `overwrite: true` maps to
  `--overwrite`. Always save the `.osp` separately from exports.
- `project_collect(dir, name)` → portable copy with media; never replaces existing dirs.
- Revisions: every project mutation bumps `revision`. All batch tools accept `expect_revision` — the
  server should pass the revision the agent last saw when the agent provides it; on `revision_mismatch`,
  the error hint says to re-run `project_get` / `timeline_overview` and re-issue the batch.

## 3. Profiles

- `profile_list(search?)` / `profile_get(id)` / `profile_match(file_id)` wrap the CLI catalog.
- Short-form builtins verified on this machine: `builtin:01080x1920p0030_09-16` (+24/25/50/60 fps variants);
  landscape e.g. `builtin:01280x0720p0030_16-09`, `builtin:01920x1080p0030_16-09`.
- `project_profile_set` accepts a builtin/custom ID, `--from-file FILE_ID` (exact match or
  `--create-custom`), or a JSON profile object; works on populated timelines as one undo step.
- Guidance baked into tool descriptions: **choose the project profile before building animations**;
  export can override profile per job without touching the project (Spec 04).

## 4. `server_info` self-check

Runs without a session. Returns:

- `openshot_cli` path + detected OpenShot/libopenshot versions (probe: `session list` works ⇒ CLI alive;
  version from package metadata or `--help` banner), `ffmpeg`/`ffprobe` versions.
- Comparison against bundled `versions.lock`: `match: true|false`, with `warnings[]` on drift. Because the
  local install is a **daily** build and the CLI is explicitly experimental, drift is a warning, not a
  hard failure — but any unexpected JSON shape from a tool call is a hard `contract_drift` error (Spec 00 §5).
- `capabilities` summary from `export capabilities` (codec availability) and `effects_list` count, so
  agents know what the machine can render.
- Reachable sessions and the current session ID.
