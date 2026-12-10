"""Export tools: capabilities/presets/validate/start/status/list (Spec 04)."""
from __future__ import annotations

import os

from ..cli import build_args
from ..paths import require_fresh
from . import make_tool, ok


def register(mcp, ctx) -> None:
    t = make_tool(mcp, ctx)

    @t("export_capabilities")
    async def export_capabilities() -> dict:
        """Compiled codec availability + the advanced export config schema (mode/format/codecs/
        bitrates/quality_mode/video_options/hardware/threads). No session needed. Device availability
        is only checked when a job actually opens the encoder — use export_validate to be sure."""
        cmd, result = await ctx.cli.run(["export", "capabilities"])
        return ok("export_capabilities", None, cmd, result)

    @t("export_presets")
    async def export_presets(preset_id: str | None = None) -> dict:
        """List export presets (builtin:format_mp4_x264, builtin:tiktok, builtin:youtube_shorts, ...)
        or get one preset's details."""
        args = ["export", "preset", "get", preset_id] if preset_id else ["export", "preset", "list"]
        cmd, result = await ctx.cli.run(args)
        return ok("export_presets", None, cmd, result)

    @t("export_validate")
    async def export_validate(
        output: str,
        preset: str | None = None,
        profile: str | None = None,
        encoder: str | None = None,
        config: dict | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Validate export settings WITHOUT rendering: opens encoders + container in an isolated
        process. Run this before real renders on new settings. Fails as incompatible_export with
        details.cause.path naming the setting to change. output must be a fresh path."""
        sid = ctx.sessions.resolve(session_id)
        p = require_fresh(ctx.config, output)
        args = ["export", "validate", str(p)] + build_args(
            {"preset": preset, "profile": profile, "encoder": encoder}
        )
        tmp = None
        try:
            if config:
                tmp = ctx.cli.temp_json(config)
                args += ["--json", f"@{tmp}"]
            cmd, result = await ctx.cli.run(args, session_id=sid)
        finally:
            if tmp:
                os.unlink(tmp)
        return ok("export_validate", sid, cmd, result)

    @t("export_start")
    async def export_start(
        output: str,
        preset: str | None = None,
        profile: str | None = None,
        quality: str | None = None,
        encoder: str | None = None,
        config: dict | None = None,
        start_frame: int | None = None,
        end_frame: int | None = None,
        wait: bool = False,
        wait_timeout: int = 600,
        session_id: str | None = None,
    ) -> dict:
        """Export an immutable snapshot of the timeline (later edits don't affect a running job).
        output must be a NEW path — existing outputs are never overwritten. Default H.264/AAC.
        profile (e.g. builtin:01080x1920p0030_09-16) applies to THIS JOB only. encoder: auto|gpu|
        software (auto prefers GPU, reports fallbacks; gpu never silently falls back).
        wait=false (default) returns a job_id immediately — poll with export_status. wait=true blocks
        up to wait_timeout seconds; on wait timeout the job KEEPS RUNNING (poll export_status, don't
        re-start). start/end_frame render a range (1-based inclusive, at export FPS). Exporting does
        NOT save the .osp — call project_save separately."""
        sid = ctx.sessions.resolve(session_id)
        p = require_fresh(ctx.config, output)
        args = ["export", "start", str(p)] + build_args(
            {
                "preset": preset,
                "profile": profile,
                "quality": quality,
                "encoder": encoder,
                "start_frame": start_frame,
                "end_frame": end_frame,
            }
        )
        if wait:
            args += ["--wait", "--wait-timeout", str(wait_timeout)]
        tmp = None
        try:
            if config:
                tmp = ctx.cli.temp_json(config)
                args += ["--json", f"@{tmp}"]
            cmd, result = await ctx.cli.run(args, session_id=sid, timeout=max(wait_timeout + 30, ctx.config.call_timeout) if wait else None)
        finally:
            if tmp:
                os.unlink(tmp)
        return ok("export_start", sid, cmd, result)

    @t("export_status")
    async def export_status(job_id: str, wait: bool = False, session_id: str | None = None) -> dict:
        """Inspect an export job's progress/result/failure. With wait=true, block until done."""
        sid = ctx.sessions.resolve(session_id)
        args = ["export", "status", job_id] + (["--wait"] if wait else [])
        cmd, result = await ctx.cli.run(args, session_id=sid)
        return ok("export_status", sid, cmd, result)

    @t("export_list")
    async def export_list(session_id: str | None = None) -> dict:
        """List this session's export jobs, including completed/failed ones and their outputs."""
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(["export", "list"], session_id=sid)
        return ok("export_list", sid, cmd, result)
