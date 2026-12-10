# Spec 01 — Tool inventory (master list)

Every MCP tool maps to CLI command(s). `session_id` is an optional param on all session-scoped tools
(default: server's current session). CLI results are returned verbatim inside the envelope (Spec 00 §5).

## Lifecycle & server (tools/lifecycle.py)

| Tool | CLI | Key params | Returns |
|---|---|---|---|
| `server_info` | — (probes `export capabilities`, `session list`, binary versions) | — | openshot/libopenshot/ffmpeg versions, pinned-lock match (ok/warn), reachable sessions, capabilities summary |
| `session_start` | `session start [--project P]` | `project?` | `session_id`, mode, revision; sets current session |
| `session_list` | `session list` | — | array of sessions |
| `session_adopt` | — (server-side) | `session_id` | sets current session after verifying via `session status` |
| `session_status` | `session status` | — | mode, project, revision, dirty, can_undo/redo |
| `session_stop` | `session stop [--discard]` | `discard?` | stopping ack; refuses unsaved changes/active exports unless discard |
| `session_close` | `session close [--save P --overwrite | --discard]` | `save?`, `overwrite?`, `discard?` | ack |
| `session_show` | `session show` | — | GUI hand-off (only when display available) |

## Project & profiles (tools/project.py)

| Tool | CLI | Key params | Returns |
|---|---|---|---|
| `project_new` | `session start` without project (server-side convenience) | — | empty project session |
| `project_open` | `project open P [--discard]` | `path`, `discard?` | project summary + revision |
| `project_get` | `project get` | — | full project JSON: revision, profile, fps, layers (id/number/lock), counts |
| `project_save` | `project save P [--overwrite]` | `path`, `overwrite?` | saved path; wrapper refuses existing path unless overwrite |
| `project_collect` | `project collect DIR --name N` | `dir`, `name` | portable copy path |
| `project_profile_get` | `project profile get` | — | current profile |
| `project_profile_set` | `project profile set ID` / `--from-file F` / `--json` | `profile_id?` `from_file_id?` `custom?` | new profile (one undo step) |
| `profile_list` | `profile list [--search S]` | `search?` | profile catalog (paginated) |
| `profile_get` | `profile get ID` | `profile_id` | profile detail |
| `profile_match` | `profile match --file F` | `file_id` | exact + ranked matches |

## Media (tools/media.py)

| Tool | CLI | Key params | Returns |
|---|---|---|---|
| `file_import` | `file import PATH` | `path` | file ID, media info (note: image sequences are **not** auto-detected — composite tools handle sequences) |
| `file_list` | `file list` | — | imported files |
| `file_get` | `file get ID` | `file_id` | native object JSON |
| `file_properties` | `file properties ID` | `file_id` | editable properties |
| `file_remove` | `file remove ID` | `file_id` | ack (fails while clips reference it) |
| `file_thumbnail` | `file thumbnail ID --frame F --output P` | `file_id`, `frame`, `width?`, `height?` | image content + path |
| `file_strip` | `file strip ID --start --end --count --output P` | `file_id`, `start`, `end`, `count` | contact sheet image + path |

## Timeline: clips & transitions (tools/timeline.py)

| Tool | CLI | Key params | Returns |
|---|---|---|---|
| `clip_add` | `clip add FILE_ID --layer L [--position --start --end --volume --audio-only]` | `file_id`, `layer`, `position?`, `start?`, `end?`, `volume?`, `audio_only?` | clip summary + ID + label |
| `clip_get` / `clip_list` / `clip_properties` | `clip get/list/properties` | `clip_id?` | object JSON / list / property metadata |
| `clip_set` | `clip set ID --json '{…}'` | `clip_id`, `properties` (object) | updated summary (scalars replace curves) |
| `clip_adjust` | `clip adjust ID --json` | `clip_id`, `adjustments` (`add`/`multiply`) | summary |
| `clip_remove` | `clip remove ID` | `clip_id` | ack |
| `clip_split` | `clip split ID --at T` | `clip_id`, `at` | left/right summaries (left keeps ID) |
| `clip_fade` | `clip fade ID --in D --out D [--property volume --value V]` | `clip_id`, `fade_in`, `fade_out`, `property?`, `value?` | curve summary |
| `clip_motion` | `clip motion ID --preset P [--at T]` | `clip_id`, `preset`, `at?` | summary (presets from `clip motion help`) |
| `clip_look` | `clip look ID --effect E --preset P` | `clip_id`, `effect`, `preset` | effect summary |
| `clip_speed` | `clip speed ID --mode forward|reverse|freeze|reset --factor --at --duration` | … | summary |
| `clip_repeat` | `clip repeat ID --passes --pattern` | … | summary |
| `clip_waveform` | `clip waveform ID` | `clip_id` | waveform data |
| `transition_add` | `transition add --mask M --layer L --position P --duration D [--reverse]` | `mask_path`, `layer`, `position`, `duration`, `reverse?` | transition ID |
| `transition_list/get/set/properties/remove` | `transition …` | `transition_id?`, `properties?` | … |
| `timeline_view` | `timeline view [--format json] [--detail summary|clips|full] [--start --end --layer]` | … | text or JSON timeline |
| `timeline_overview` | `timeline overview [--start --end --layer --limit --offset]` | … | structured items, revision, pagination |
| `timeline_thumbnail` | `timeline thumbnail --frame F --output P` | `frame`, `width?`, `height?` | composed frame image |
| `timeline_strip` | `timeline strip --start --end --count --output P` | … | contact sheet image |
| `timeline_image` | `timeline view … --output P [--mode waveforms|thumbnails|auto] [--pixels-per-second]` | … | full timeline render image |

## Text (tools/text.py)

| Tool | CLI | Key params | Returns |
|---|---|---|---|
| `text_add` | `text add --text --layer [--position --duration --place --font --size --bold --italic --align --width --letter-spacing --line-spacing --color --background --background-padding --background-corner --stroke --stroke-width --border --border-width]` | `text`, `layer`, styling… | clip ID (`id`; `clip.id` also present) |
| `text_get` / `text_set` / `text_list` / `text_reset` | `text get/set/list/reset` | `clip_id`, `properties?`, `search?`, `this_clip_only?`, `keyframes_only?` | object / changed_clip_ids / list |
| `text_fonts` | `text fonts [--search S]` | `search?` | installed font families |

## Effects (tools/effects.py)

| Tool | CLI | Key params | Returns |
|---|---|---|---|
| `effects_list` | `effects list` | — | catalog (43 effects on 4.1.1) with descriptions |
| `effects_help` | `effects <type> help [--property P]` | `effect_type`, `property?` | properties, defaults, ranges, choices |
| `effects_instances` | `effects instances` | — | attached effects with parent clip IDs |
| `effects_add` | `effects add CLIP_ID TYPE` | `clip_id`, `effect_type` | effect ID |
| `effects_get` / `effects_set` / `effects_properties` / `effects_remove` | `effects …` | `effect_id`, `properties?` | … |

## Keyframes (tools/keyframes.py — shared for clip/transition/effects)

| Tool | CLI | Key params | Returns |
|---|---|---|---|
| `keyframe_list` | `<obj> keyframe list ID [--property P --space --unit]` | `object` (`clip`/`transition`/`effect`), `object_id`, `property?`, `space?`, `unit?` | curve paths, points, timing context |
| `keyframe_set` | `<obj> keyframe set ID --property P --space S --unit U --at A --value V [--interpolation --easing --handles]` | … | point summary |
| `keyframe_remove` / `keyframe_clear` | `… remove/clear` | … | curve summary |
| `keyframe_preview` | `<obj> keyframe preview ID --property P [--start --end --count | --at]` | … | sampled values + incoming/outgoing rates |
| `keyframe_transform` | `<obj> keyframe transform … --start --end --scale --offset [--pivot]` | … | transformed curve |
| `keyframe_copy` / `keyframe_paste` | `… copy/paste` | `source_id`, `mode` (merge/replace), points JSON | … |
| `keyframe_presets` | `clip keyframe presets` (no session) | — | easing preset names |

Coordinate rules (Spec 03 §7): `--space native|clip|timeline`, `--unit frames|seconds`; frames 1-based at
project FPS; seconds from 0 snap to frames; legacy `--frame` = native. Interpolation belongs to the
destination point; `--easing` implies Bezier and needs a prior point.

## Batch, history, operations (tools/batch.py)

| Tool | CLI | Key params | Returns |
|---|---|---|---|
| `edit_select` | `edit select --json '{…}'` | `selector` (ids/layer/start/end/file_id/effect/text/all) | matched clips + revision (≤256) |
| `edit_apply` | `edit apply --json … [--dry-run] [--expect-revision N]` | `edits` (array of {method, params, as?}), `dry_run?`, `expect_revision?` | ordered results + refs map; one undo group |
| `edit_bulk` | `edit bulk --select S --json T [--dry-run] [--expect-revision N]` | `selector`, `template` | per-clip expanded results |
| `history_undo` / `history_redo` | `history undo/redo` | — | transaction reversed/reapplied |
| `operation_list` / `operation_get` | `operation list/get ID` | `operation_id?` | recent mutations, states, results (100 ops / 4 MiB, session-only) — the timeout-retry path |

## Export (tools/export.py)

| Tool | CLI | Key params | Returns |
|---|---|---|---|
| `export_presets` | `export preset list` / `preset get ID` | `preset_id?` | presets incl. tiktok/youtube_shorts/instagram_reels |
| `export_capabilities` | `export capabilities` | — | config schema + codec availability |
| `export_validate` | `export validate OUT [opts]` | `output`, `preset?`, `profile?`, `encoder?`, `config?` | validation result / `incompatible_export` with `details.cause.path` |
| `export_start` | `export start OUT [--preset --profile --from-file --create-custom --quality --json --start-frame --end-frame --encoder] [--wait --wait-timeout]` | `output`, settings…, `wait?` (default **false** — return job immediately), `wait_timeout?` | job ID (+ result if wait) |
| `export_status` | `export status JOB [--wait]` | `job_id`, `wait?` | progress/result/failure |
| `export_list` | `export list` | — | all jobs |
| `export_cancel` | `export cancel JOB` | `job_id` | ack; removes partial output |

## Build note (2026-12-10, 4.1.1 daily)

Verified against this machine's build: the `project` group has only `get/open/save/profile` and the
`file` group has only `list/get/remove/import/thumbnail/strip` — so `project collect` and
`file properties` (present in the 4.1.0 guide) are **not** wrapped. 82 tools are registered in total
(see `server_info` / `mcp.list_tools()`); image tools (`*_thumbnail`, `*_strip`, `timeline_image`)
return MCP ImageContent + a JSON envelope with the on-disk path.

## Composites (tools/composites.py — Spec 05)

`transcribe`, `captions_add`, `beat_sync_cuts`, `short_form_assemble`, `assemble_from_transcript`,
`batch_export_projects`, `motion_overlay_import`, `motion_render` (optional).
