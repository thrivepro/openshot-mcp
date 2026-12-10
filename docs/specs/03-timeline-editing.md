# Spec 03 — Timeline editing: media, clips, transitions, text, effects, keyframes, batches

## 1. Time & coordinate conventions (bake into tool descriptions — the #1 source of agent bugs)

- **Position** = timeline seconds. **`start`/`end`** = source trim seconds, **end exclusive**.
- **Frames are 1-based at project FPS**; seconds start at 0 and snap to the nearest frame.
- Keyframe `--space`: `native` (engine coords, include source trim) | `clip` (starts at visible clip in-point)
  | `timeline` (project time zero). `--unit`: `frames` | `seconds`.
  Example (30 fps, clip at 5 s trimmed at 2 s): clip frame 1 = timeline frame 151 = native frame 61.
- Source frames (thumbnails/strips) use **source FPS**; timeline frames use **project FPS**.
- `clip keyframes use source coordinates at project FPS` — trimming does not move the first visible
  keyframe to frame 1.
- Interpolation describes the segment **into** the destination point. For one eased move use two endpoints
  only. `--easing <preset>` implies Bezier and requires an earlier point; don't combine with custom handles.
- `keyframe preview` (read-only) samples the curve (values + incoming/outgoing rates, 2–256 samples,
  max 1024 with narrower range) — agents should use it to sanity-check motion before rendering.

## 2. Media import

- `file_import(path)` → `file import`. **Caveat verified in help:** image sequences are not auto-detected —
  composite tools convert sequences to a single video via ffmpeg first, or import each frame.
- Recommend `ffprobe` (companion) before import for duration/FPS/streams; `profile_match` after import to
  pick a project profile.
- `file_remove` fails while clips reference the file — surface that error verbatim.

## 3. Clips

- `clip_add(file_id, layer, position?, start?, end?, volume?, audio_only?)` — `layer` is the layer
  **number** from `project_get` (e.g. 1000000); higher layers draw on top. Images default to 10 s.
- New clips are labeled with the source filename; `clip_set {"title": …}` renames the label only.
- `clip_set` merges top-level properties; a scalar on a keyframed property makes it constant; a supplied
  nested curve replaces that curve. `clip_adjust` does `multiply` then `add`.
- Preset commands (single undo step each): `clip_motion --preset slide-in-left|pulse|…`, `clip_look
  --effect ColorGrade --preset warm_up` (`none` removes), `clip_speed --mode forward|reverse|freeze|reset
  --factor`, `clip_repeat --passes --pattern pingpong`, `clip_fade --in --out [--property volume --value]`,
  `clip_split --at` (timeline seconds, snaps to frame; left half keeps ID, effects duplicated with fresh
  IDs on the right), `clip_waveform`.
- Locked tracks are rejected by split/bulk — map to typed error.

## 4. Transitions

- `transition_add(mask_path, layer, position, duration, reverse?)` — mask is a local grayscale image or
  SVG, placed on the **same layer as the clip to reveal**, within that clip's visible range.
- For dissolves: overlap two videos on separate layers and fade the upper clip (`clip_fade`).
- Transitions support the same keyframe commands as clips/effects.

## 5. Text (first-class in 4.1)

- `text_add(text, layer, position?, duration?, place?, font?, size?, bold?, italic?, align?, width?,
  letter_spacing?, line_spacing?, color?, background?, background_padding?, background_corner?,
  stroke?, stroke_width?, border?, border_width?)`.
  - `place`: center/top/bottom/±corners/**lower-third** (5% margin; sets gravity + location).
  - Colors: `#RRGGBB`, `#AARRGGBB`, CSS name, `transparent`. Size 8–1000 px at project resolution.
  - Text lives in Project Files and is **shared by all clips using it**; `text_set` without
    `this_clip_only` changes all (`changed_clip_ids` returned); `--this-clip-only` copies first.
- Not keyframable (documented): font size, padding, box width, letter/line spacing → **animate clip
  `scale_x/scale_y` instead** (known upstream limitation, issue #5476).
- Per-clip keyframable: `text_color`, `text_background`, `text_stroke`, `text_border` (`.red/.green/.blue/
  .alpha` 0–255), `text_stroke_width`, `text_border_width`, `text_background_corner` — via the shared
  keyframe tools with `--space clip`.
- `text_fonts(search?)`, `text_list(search?)`, `text_reset(clip_id, keyframes_only?)`.

## 6. Effects

- `effects_list` → catalog (43 on 4.1.1: Beat Sync, Caption, Audio Visualization, Chroma Key, Color Grade,
  Crop, Glow, Blur, Film Grain, …). `effects_help(effect_type, property?)` → defaults/ranges/choices —
  **agents must discover properties before `effects_set`**.
- `effects_add(clip_id, effect_type)` (class name, display name, or underscore alias) → effect ID;
  `effects_set(effect_id, properties)`; nested paths like `color.red` work in keyframes.
- `effects_instances` lists attached effects with parent clip IDs.

## 7. Keyframes (shared implementation for clip/transition/effects)

- Tools: `keyframe_list/set/remove/clear/preview/transform/copy/paste` + `keyframe_presets` (no session).
- `keyframe_set(object, object_id, property, space, unit, at, value, interpolation?, easing?, handles?)`.
- `transform`: positive time `--scale` around first selected point or `--pivot`, then signed `--offset`;
  duplicate-coordinate collisions rejected. `copy/paste`: `--mode merge|replace`, anchor first source point
  at `--at`. `clear` keeps a constant base point at native frame 1.
- The wrapper normalizes `object` ∈ {clip, transition, effect} → CLI `clip|transition|effects`.

## 8. Batch edits, selection, undo, operations

- `edit_apply(edits, dry_run?, expect_revision?)` — `edits`: array of `{method: "clip.set", params: {…},
  as?: "name"}`; `{"$ref": "name.field"}` references **earlier** named results only (≤256 commands).
  Server writes the array to a temp file and passes `--json @tmp` (never the command line). Always offer
  `dry_run: true` first in tool description; success = one undo group with ordered results + `refs` map.
- `edit_select(selector)` — selectors: `ids`, `layer`, `start`/`end` (half-open overlap, timeline seconds),
  `file_id`, `effect`, `text: true`, `all: true`; AND-combined; ≤256; returns ordered clips + revision.
- `edit_bulk(selector, template, dry_run?, expect_revision?)` — per-clip template expansion; existing-clip
  commands inherit `id`; `effects.add` inherits `clip_id`; names are local per clip.
- `history_undo` / `history_redo` — one batch = one transaction; shared with the GUI.
- `operation_list` / `operation_get(operation_id)` — **the timeout-retry contract**: a timed-out request
  does not mean the mutation failed; check the operation before retrying. Storage: 100 ops / 4 MiB,
  session-only.
- Preflight: batches validate against a detached project first — invalid input changes nothing (revision
  unchanged); runtime failures may be partial and report completed operations.

## 9. Inspection & previews (visual loop for agents)

- `timeline_view` (text default, `--format json`), `timeline_overview` (structured; includes revision for
  `--expect-revision`, pagination limit ≤500).
- Images: `timeline_thumbnail(frame)`, `timeline_strip(start, end, count)`, `file_thumbnail/file_strip`,
  `timeline_image` (full track render, `--mode waveforms|thumbnails|auto`, `--pixels-per-second`).
  Wrapper: enforce CLI caps (≤4096 px/axis, ≤8,388,608 total px, ≤64 strip tiles), require **new** PNG
  paths in existing dirs, return MCP image content (base64, capped by `OPENSHOT_MCP_MAX_IMAGE_BYTES`)
  plus the on-disk path.
- Waveform extraction decodes whole sources (≤600 s/source, ≤1200 source-s/request) — warn in descriptions
  for long-form media.
