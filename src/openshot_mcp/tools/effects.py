"""Effects tools: list/help/instances/add/get/set/properties/remove (Spec 03 §6)."""
from __future__ import annotations

import os

from ..cli import build_args
from . import make_tool, ok


def register(mcp, ctx) -> None:
    t = make_tool(mcp, ctx)

    @t("effects_list")
    async def effects_list() -> dict:
        """List the available effects (class name, display name, alias, description). No session needed."""
        cmd, result = await ctx.cli.run(["effects", "list"])
        return ok("effects_list", None, cmd, result)

    @t("effects_help")
    async def effects_help(effect_type: str, property: str | None = None) -> dict:
        """Discover an effect's properties, defaults, ranges, choices BEFORE using effects_set.
        effect_type: class name, display name, or alias (e.g. saturation). No session needed."""
        cmd, result = await ctx.cli.run(["effects", effect_type, "help"] + build_args({"property": property}))
        return ok("effects_help", None, cmd, result)

    @t("effects_instances")
    async def effects_instances(session_id: str | None = None) -> dict:
        """List effects attached to clips, with parent clip IDs."""
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(["effects", "instances"], session_id=sid)
        return ok("effects_instances", sid, cmd, result)

    @t("effects_add")
    async def effects_add(clip_id: str, effect_type: str, session_id: str | None = None) -> dict:
        """Attach an effect to a clip. Returns the effect ID (use with effects_set / keyframe_* with
        object=effect)."""
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(["effects", "add", clip_id, effect_type], session_id=sid)
        return ok("effects_add", sid, cmd, result)

    @t("effects_get")
    async def effects_get(effect_id: str, session_id: str | None = None) -> dict:
        """Full native JSON for one effect."""
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(["effects", "get", effect_id], session_id=sid)
        return ok("effects_get", sid, cmd, result)

    @t("effects_set")
    async def effects_set(effect_id: str, properties: dict, session_id: str | None = None) -> dict:
        """Merge editable effect properties (e.g. {\"saturation\": 1.2}). Scalars set constant
        keyframes; a Points object replaces the whole curve. Nested paths like color.red work in
        keyframe commands."""
        sid = ctx.sessions.resolve(session_id)
        tmp = ctx.cli.temp_json(properties)
        try:
            cmd, result = await ctx.cli.run(
                ["effects", "set", effect_id, "--json", f"@{tmp}"], session_id=sid
            )
        finally:
            os.unlink(tmp)
        return ok("effects_set", sid, cmd, result)

    @t("effects_properties")
    async def effects_properties(
        effect_id: str, frame: int | None = None, session_id: str | None = None
    ) -> dict:
        """Property metadata + evaluated values at a 1-based frame (default 1)."""
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(
            ["effects", "properties", effect_id] + build_args({"frame": frame}), session_id=sid
        )
        return ok("effects_properties", sid, cmd, result)

    @t("effects_remove")
    async def effects_remove(effect_id: str, session_id: str | None = None) -> dict:
        """Remove an effect (undoable)."""
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(["effects", "remove", effect_id], session_id=sid)
        return ok("effects_remove", sid, cmd, result)
