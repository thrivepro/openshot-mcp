"""Profile tools: catalog + project profile (Spec 02 §3)."""
from __future__ import annotations

import os

from ..cli import build_args
from . import make_tool, ok


def register(mcp, ctx) -> None:
    t = make_tool(mcp, ctx)

    @t("profile_list")
    async def profile_list(
        search: str | None = None, limit: int | None = None, offset: int | None = None
    ) -> dict:
        """List installed/user profiles with stable IDs (builtin:…, user:…). No session needed.
        Vertical builtins verified: builtin:01080x1920p0030_09-16 (24/25/30/50/60 fps variants)."""
        cmd, result = await ctx.cli.run(
            ["profile", "list"] + build_args({"search": search, "limit": limit, "offset": offset})
        )
        return ok("profile_list", None, cmd, result)

    @t("profile_get")
    async def profile_get(profile_id: str) -> dict:
        """Full settings for one profile ID. No session needed."""
        cmd, result = await ctx.cli.run(["profile", "get", profile_id])
        return ok("profile_get", None, cmd, result)

    @t("profile_match")
    async def profile_match(file_id: str, limit: int | None = None, session_id: str | None = None) -> dict:
        """Rank installed profiles against an imported video file; returns exact match + ranked
        alternatives with explicit differences. Images/audio-only files do not define a profile."""
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(
            ["profile", "match", "--file", file_id] + build_args({"limit": limit}), session_id=sid
        )
        return ok("profile_match", sid, cmd, result)

    @t("project_profile_get")
    async def project_profile_get(session_id: str | None = None) -> dict:
        """Current project profile + exact installed matches."""
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(["project", "profile", "get"], session_id=sid)
        return ok("project_profile_get", sid, cmd, result)

    @t("project_profile_set")
    async def project_profile_set(
        profile_id: str | None = None,
        from_file: str | None = None,
        create_custom: bool = False,
        values: dict | None = None,
        width: int | None = None,
        height: int | None = None,
        fps_num: int | None = None,
        fps_den: int | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Set the project profile (one undo transaction; retimes existing clips/keyframes through
        OpenShot). Pick ONE source: profile_id (installed), from_file (exact source match;
        create_custom allows a portable source-derived profile), or explicit width/height/fps/values
        JSON. Choose the profile BEFORE building animations. Export can override the profile per job
        without changing the project."""
        sid = ctx.sessions.resolve(session_id)
        args = ["project", "profile", "set"]
        if profile_id:
            args.append(profile_id)
        args += build_args(
            {
                "from_file": from_file,
                "create_custom": create_custom,
                "width": width,
                "height": height,
                "fps_num": fps_num,
                "fps_den": fps_den,
            }
        )
        tmp = None
        try:
            if values:
                tmp = ctx.cli.temp_json(values)
                args += ["--json", f"@{tmp}"]
            cmd, result = await ctx.cli.run(args, session_id=sid)
        finally:
            if tmp:
                os.unlink(tmp)
        return ok("project_profile_set", sid, cmd, result)
