# openshot-mcp — Specs Index

Status: **implemented through Spec 05 (2026-12-10)**; Spec 06 partially (smoke/pytest done, soak + CI
pending — see [PROJECT-PLAN.md](../PROJECT-PLAN.md)). These specs guided the implementation of
`openshot-mcp`, a thin MCP server (Python + FastMCP, stdio) that gives AI agents programmatic control
of OpenShot 4.1+ via its `openshot-cli` JSON command surface. Strategy and verified environment
findings live in
[`../../OpenShot video automation options.md`](../../OpenShot\ video\ automation\ options.md).

## Reading order

| # | Spec | Covers |
|---|------|--------|
| 00 | [Architecture](./00-architecture.md) | Process/session model, CLI invocation contract, config, error envelope, timeouts, repo layout |
| 01 | [Tool inventory](./01-tool-inventory.md) | Every MCP tool → CLI command mapping, params, returns (master list) |
| 02 | [Session & project](./02-session-and-project.md) | Session lifecycle, default session, revisions, save/collect, GUI hand-off, `server_info` self-check |
| 03 | [Timeline editing](./03-timeline-editing.md) | Media, profiles, clips, transitions, text, effects, keyframes, batch edits, undo, inspection/previews, time conventions |
| 04 | [Export](./04-export.md) | Presets, capabilities, validate, async jobs, per-job profiles, frame ranges, no-overwrite rules |
| 05 | [Composite workflows](./05-composites.md) | `transcribe`, `captions_add`, `beat_sync_cuts`, `short_form_assemble`, `assemble_from_transcript`, `batch_export_projects`, motion-graphics overlay tools |
| 06 | [Testing & ops](./06-testing-and-ops.md) | Version pinning, smoke suite, pytest, soak tests, security model, agent-host wiring, logging |
| 07 | [Remote HTTP transport](./07-remote-http-transport.md) | **Spec only — not implemented.** Optional streamable-HTTP mode: auth, per-token session-registry isolation, limits |

## Ground rules (apply to every spec)

1. **The CLI is the engine; the server is a typed, validating wrapper.** We never reimplement editing logic
   in Python — we spawn `openshot-cli`, pass JSON, parse JSON, map errors.
2. **IDs flow through calls.** Create-tools return the CLI's IDs; later tools take them. Never guess IDs.
3. **Inspect before editing** (`project get`, `timeline overview`, `clip get`, `properties`) — expose this in
   tool descriptions so agents do it.
4. **Multi-step mutations are atomic** via `edit apply` / `edit bulk` with `--dry-run` and `--expect-revision`
   where possible.
5. **A timeout is not a failure** — on timeout of a mutation, direct the agent to `operation_get` /
   `export_status` before retrying.
6. **Never overwrite**: exports and image outputs require fresh paths; the wrapper checks existence first.
7. **Keep the session registry private** (`OPENSHOT_SESSION_DIR` under a private dir) — it holds session
   credentials.
8. **Every tool returns the CLI's JSON verbatim** inside a stable envelope, so nothing is lost if the CLI
   contract is richer than our schema.
