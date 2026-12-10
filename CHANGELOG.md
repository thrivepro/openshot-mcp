# Changelog

All notable changes to openshot-mcp. Format: Keep a Changelog. Versions follow SemVer.

## [0.2.0] - 2026-12-10

### Added
- Phase 4 composites (8 tools): `transcribe` (faster-whisper), `captions_add`
  (text_clips / caption_effect / srt_file), `beat_sync_cuts` (ported MIT librosa beat grid,
  see NOTICE), `short_form_assemble`, `assemble_from_transcript`, `batch_export_projects`,
  `motion_overlay_import`, `motion_render` (allowlisted sidecar via `OPENSHOT_MCP_MOTION_DIR`).
- Phase 5 hardening: soak test (250+ edits + checkpoint saves + export + process-leak check in
  one headless session; run with `pytest -o addopts="" -m soak`), Bitbucket Pipelines CI
  (default: integration tests + wheel build; custom: soak), example motion sidecar
  (`examples/motion-sidecar/`), spec 07 (optional streamable-HTTP transport), this changelog.
- `av>=14,<17` pin in `[composites]` (PyAV 17+ removed the `metadata_errors` kwarg that
  faster-whisper 1.2.1 passes to `av.open`).
- `docs/PROJECT-PLAN.md`: milestones, finished vs pending, runbook, risks.

## [0.1.0] - 2026-12-10

### Added
- Initial release: Phases 0–3. 82 MCP tools over `openshot-cli` (OpenShot 4.1+): session
  lifecycle, project/profiles, media, clips, transitions, text, effects, keyframes,
  edit apply/bulk/select, history/operations, export jobs, image previews (MCP ImageContent).
- Thin async subprocess runner: JSON in/out, typed error envelope, timeout-safe retries via
  operation IDs, no-overwrite outputs, path allowlist, private session registry,
  `server_info` version self-check vs `versions.lock`, contract-drift detection.
- Specs `docs/specs/00–06`, strategy/research doc, smoke + wrapper integration tests (stdio
  transport, Python + FastMCP).
