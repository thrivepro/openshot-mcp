"""Keyframe tools shared by clips/transitions/effects (Spec 03 §7)."""
from __future__ import annotations

import os

from ..cli import build_args
from ..errors import ToolError
from . import make_tool, ok

_OBJ = {"clip": "clip", "transition": "transition", "effect": "effects", "effects": "effects"}


def register(mcp, ctx) -> None:
    t = make_tool(mcp, ctx)

    def grp(object: str) -> str:
        try:
            return _OBJ[object.lower()]
        except KeyError:
            raise ToolError("invalid_params", f"object must be one of {sorted(_OBJ)}; got {object!r}")

    def base(sub: str, object: str, object_id: str, property: str | None, space: str | None, unit: str | None) -> list[str]:
        return [grp(object), "keyframe", sub, object_id] + build_args(
            {"property": property, "space": space, "unit": unit}
        )

    @t("keyframe_set")
    async def keyframe_set(
        object: str,
        object_id: str,
        property: str,
        value: float,
        at: float | None = None,
        space: str | None = None,
        unit: str | None = None,
        frame: int | None = None,
        interpolation: str | None = None,
        easing: str | None = None,
        handles: dict | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Set one keyframe point. object: clip|transition|effect. space: native|clip|timeline
        (default native); unit: frames|seconds (frames 1-based at project FPS; seconds snap to frames).
        Use at= (with space/unit) or legacy frame= (native). interpolation (linear|constant|bezier)
        and easing presets describe the segment INTO this point; easing requires an earlier point and
        implies bezier. For one eased move use two endpoints only. Verify with keyframe_preview."""
        sid = ctx.sessions.resolve(session_id)
        if at is None and frame is None:
            raise ToolError("invalid_params", "Provide at= (with space/unit) or frame= (native).")
        args = base("set", object, object_id, property, space, unit) + ["--value", str(value)]
        if at is not None:
            args += build_args({"at": at})
        elif frame is not None:
            args += ["--frame", str(frame)]
        if interpolation:
            args += ["--interpolation", interpolation]
        if easing:
            args += ["--easing", easing]
        tmp = None
        try:
            if handles:
                tmp = ctx.cli.temp_json(handles)
                args += ["--handles", f"@{tmp}"]
            cmd, result = await ctx.cli.run(args, session_id=sid)
        finally:
            if tmp:
                os.unlink(tmp)
        return ok("keyframe_set", sid, cmd, result)

    @t("keyframe_list")
    async def keyframe_list(
        object: str,
        object_id: str,
        property: str | None = None,
        space: str | None = None,
        unit: str | None = None,
        session_id: str | None = None,
    ) -> dict:
        """List keyframe curves (all, or one property) with points in the requested space/unit.
        Omit property to discover all editable curve paths."""
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(
            base("list", object, object_id, property, space, unit), session_id=sid
        )
        return ok("keyframe_list", sid, cmd, result)

    @t("keyframe_remove")
    async def keyframe_remove(
        object: str,
        object_id: str,
        property: str,
        at: float | None = None,
        start: float | None = None,
        end: float | None = None,
        space: str | None = None,
        unit: str | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Remove points at one coordinate (--at) or in an inclusive range (--start/--end). Removing
        the last point retains its value as a constant at native frame 1."""
        sid = ctx.sessions.resolve(session_id)
        args = base("remove", object, object_id, property, space, unit) + build_args(
            {"at": at, "start": start, "end": end}
        )
        cmd, result = await ctx.cli.run(args, session_id=sid)
        return ok("keyframe_remove", sid, cmd, result)

    @t("keyframe_clear")
    async def keyframe_clear(
        object: str,
        object_id: str,
        property: str,
        at: float | None = None,
        value: float | None = None,
        space: str | None = None,
        unit: str | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Replace animation with a constant (--value, or evaluated at --at; default native frame 1)."""
        sid = ctx.sessions.resolve(session_id)
        args = base("clear", object, object_id, property, space, unit) + build_args(
            {"at": at, "value": value}
        )
        cmd, result = await ctx.cli.run(args, session_id=sid)
        return ok("keyframe_clear", sid, cmd, result)

    @t("keyframe_preview")
    async def keyframe_preview(
        object: str,
        object_id: str,
        property: str,
        at: float | None = None,
        start: float | None = None,
        end: float | None = None,
        count: int | None = None,
        space: str | None = None,
        unit: str | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Read-only curve sampling: values + incoming/outgoing rates per second. Reveals easing,
        pauses, holds, jumps without rendering. count 2..256 (max 1024 with a narrower range)."""
        sid = ctx.sessions.resolve(session_id)
        args = base("preview", object, object_id, property, space, unit) + build_args(
            {"at": at, "start": start, "end": end, "count": count}
        )
        cmd, result = await ctx.cli.run(args, session_id=sid)
        return ok("keyframe_preview", sid, cmd, result)

    @t("keyframe_transform")
    async def keyframe_transform(
        object: str,
        object_id: str,
        property: str,
        start: float | None = None,
        end: float | None = None,
        offset: float | None = None,
        scale: float | None = None,
        pivot: float | None = None,
        space: str | None = None,
        unit: str | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Move/scale an inclusive point range around its first point (or --pivot): positive time
        --scale then signed --offset. Rejects duplicate-coordinate collisions."""
        sid = ctx.sessions.resolve(session_id)
        args = base("transform", object, object_id, property, space, unit) + build_args(
            {"start": start, "end": end, "offset": offset, "scale": scale, "pivot": pivot}
        )
        cmd, result = await ctx.cli.run(args, session_id=sid)
        return ok("keyframe_transform", sid, cmd, result)

    @t("keyframe_copy")
    async def keyframe_copy(
        object: str,
        object_id: str,
        property: str,
        source_id: str,
        mode: str,
        source_property: str | None = None,
        at: float | None = None,
        start: float | None = None,
        end: float | None = None,
        space: str | None = None,
        unit: str | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Copy a curve range from a source object of the same kind (--source-id, optional
        --source-property) onto this object/property, anchored at --at. mode: merge|replace."""
        sid = ctx.sessions.resolve(session_id)
        args = base("copy", object, object_id, property, space, unit) + build_args(
            {
                "source_id": source_id,
                "source_property": source_property,
                "mode": mode,
                "at": at,
                "start": start,
                "end": end,
            }
        )
        cmd, result = await ctx.cli.run(args, session_id=sid)
        return ok("keyframe_copy", sid, cmd, result)

    @t("keyframe_paste")
    async def keyframe_paste(
        object: str,
        object_id: str,
        property: str,
        points: list,
        mode: str,
        space: str | None = None,
        unit: str | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Paste a points array from keyframe_list (same space/unit). mode: merge (replace matching
        frames) | replace (whole curve)."""
        sid = ctx.sessions.resolve(session_id)
        args = base("paste", object, object_id, property, space, unit) + ["--mode", mode]
        tmp = ctx.cli.temp_json(points)
        try:
            args += ["--json", f"@{tmp}"]
            cmd, result = await ctx.cli.run(args, session_id=sid)
        finally:
            os.unlink(tmp)
        return ok("keyframe_paste", sid, cmd, result)

    @t("keyframe_presets")
    async def keyframe_presets() -> dict:
        """List available easing presets (same as the editor menus). No session needed."""
        cmd, result = await ctx.cli.run(["clip", "keyframe", "presets"])
        return ok("keyframe_presets", None, cmd, result)
