"""Timeline tools: clips, transitions, timeline views & image previews (Spec 03)."""
from __future__ import annotations

import os

from ..cli import build_args
from ..errors import ToolError
from ..images import image_result
from ..paths import require_existing, require_fresh
from . import make_tool, ok


def register(mcp, ctx) -> None:
    t = make_tool(mcp, ctx)

    # -- clips -----------------------------------------------------------

    @t("clip_add")
    async def clip_add(
        file_id: str,
        layer: int,
        position: float = 0,
        start: float | None = None,
        end: float | None = None,
        volume: float | None = None,
        audio_only: bool = False,
        session_id: str | None = None,
    ) -> dict:
        """Place an imported file on a timeline layer. layer = layer NUMBER from project_get
        (higher draws on top). position = timeline seconds; start/end = source trim seconds,
        end exclusive (default: full media duration; 10s for images). Returns the clip ID."""
        sid = ctx.sessions.resolve(session_id)
        args = ["clip", "add", file_id, "--layer", str(layer)]
        args += build_args({"position": position, "start": start, "end": end, "volume": volume})
        if audio_only:
            args.append("--audio-only")
        cmd, result = await ctx.cli.run(args, session_id=sid)
        return ok("clip_add", sid, cmd, result)

    @t("clip_get")
    async def clip_get(clip_id: str, session_id: str | None = None) -> dict:
        """Get the native JSON object for a clip."""
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(["clip", "get", clip_id], session_id=sid)
        return ok("clip_get", sid, cmd, result)

    @t("clip_list")
    async def clip_list(session_id: str | None = None) -> dict:
        """List all timeline clips with IDs, positions, trims."""
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(["clip", "list"], session_id=sid)
        return ok("clip_list", sid, cmd, result)

    @t("clip_properties")
    async def clip_properties(clip_id: str, frame: int | None = None, session_id: str | None = None) -> dict:
        """Property metadata + evaluated values at a 1-based native frame (default 1)."""
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(
            ["clip", "properties", clip_id] + build_args({"frame": frame}), session_id=sid
        )
        return ok("clip_properties", sid, cmd, result)

    @t("clip_set")
    async def clip_set(clip_id: str, properties: dict, session_id: str | None = None) -> dict:
        """Merge top-level clip properties (e.g. {\"volume\": 0.5, \"title\": \"...\"}). A scalar on a
        keyframed property makes it constant; a nested curve object replaces that curve."""
        sid = ctx.sessions.resolve(session_id)
        tmp = ctx.cli.temp_json(properties)
        try:
            cmd, result = await ctx.cli.run(["clip", "set", clip_id, "--json", f"@{tmp}"], session_id=sid)
        finally:
            os.unlink(tmp)
        return ok("clip_set", sid, cmd, result)

    @t("clip_adjust")
    async def clip_adjust(clip_id: str, values: dict, session_id: str | None = None) -> dict:
        """Relative adjustments, e.g. {\"position\": {\"add\": 2}, \"volume\": {\"multiply\": 0.5}}.
        Multiply first, then add; preserves curve timing and handles."""
        sid = ctx.sessions.resolve(session_id)
        tmp = ctx.cli.temp_json(values)
        try:
            cmd, result = await ctx.cli.run(["clip", "adjust", clip_id, "--json", f"@{tmp}"], session_id=sid)
        finally:
            os.unlink(tmp)
        return ok("clip_adjust", sid, cmd, result)

    @t("clip_remove")
    async def clip_remove(clip_id: str, session_id: str | None = None) -> dict:
        """Remove a clip (undoable)."""
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(["clip", "remove", clip_id], session_id=sid)
        return ok("clip_remove", sid, cmd, result)

    @t("clip_split")
    async def clip_split(clip_id: str, at: float, session_id: str | None = None) -> dict:
        """Split a clip at timeline seconds (snapped to nearest project frame, strictly inside the
        clip). Left half keeps its ID; right half gets fresh IDs (effects duplicated). One undo group."""
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(["clip", "split", clip_id, "--at", str(at)], session_id=sid)
        return ok("clip_split", sid, cmd, result)

    @t("clip_fade")
    async def clip_fade(
        clip_id: str,
        fade_in: float = 0,
        fade_out: float = 0,
        property: str | None = None,
        value: float | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Linear fade in/out. property: alpha (video, default) | volume (audio, --value = peak gain).
        Durations must fit between first and last visible frames; fade-out reaches zero on the last frame."""
        sid = ctx.sessions.resolve(session_id)
        args = ["clip", "fade", clip_id] + build_args(
            {"in": fade_in, "out": fade_out, "property": property, "value": value}
        )
        cmd, result = await ctx.cli.run(args, session_id=sid)
        return ok("clip_fade", sid, cmd, result)

    @t("clip_motion")
    async def clip_motion(
        clip_id: str, preset: str, at: float | None = None, session_id: str | None = None
    ) -> dict:
        """Apply an editor Motion menu preset (slide-in-left, wipe-in-fade, cam-zoom, credits-*, none
        resets...). Values are relative to the clip's current transform. One undo step. List presets in
        the CLI help (`clip motion help`)."""
        sid = ctx.sessions.resolve(session_id)
        args = ["clip", "motion", clip_id, "--preset", preset] + build_args({"at": at})
        cmd, result = await ctx.cli.run(args, session_id=sid)
        return ok("clip_motion", sid, cmd, result)

    @t("clip_look")
    async def clip_look(
        clip_id: str, effect: str, preset: str, session_id: str | None = None
    ) -> dict:
        """Apply a Look menu preset (adds/replaces one effect): effect in
        all|ColorGrade|FilmGrain|AnalogTape|Blur|Glow|Shadow|Sharpen, preset per effect (e.g.
        ColorGrade: warm_up); preset 'none' removes. One undo step."""
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(
            ["clip", "look", clip_id, "--effect", effect, "--preset", preset], session_id=sid
        )
        return ok("clip_look", sid, cmd, result)

    @t("clip_speed")
    async def clip_speed(
        clip_id: str,
        mode: str,
        factor: float | None = None,
        at: float | None = None,
        duration: float | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Speed menu: mode forward|backward (--factor, 2 = twice as fast) | reverse | freeze |
        freeze-zoom (--at, --duration) | reset. Retimes keyframes and changes clip length."""
        sid = ctx.sessions.resolve(session_id)
        args = ["clip", "speed", clip_id, "--mode", mode] + build_args(
            {"factor": factor, "at": at, "duration": duration}
        )
        cmd, result = await ctx.cli.run(args, session_id=sid)
        return ok("clip_speed", sid, cmd, result)

    @t("clip_repeat")
    async def clip_repeat(
        clip_id: str,
        passes: int,
        pattern: str | None = None,
        reverse: bool = False,
        delay: float | None = None,
        ramp: float | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Repeat the clip's content (passes = total plays incl. first, 2..500; pattern loop|pingpong).
        Extends the clip; clip_speed mode=reset removes it."""
        sid = ctx.sessions.resolve(session_id)
        args = ["clip", "repeat", clip_id, "--passes", str(passes)] + build_args(
            {"pattern": pattern, "delay": delay, "ramp": ramp}
        )
        if reverse:
            args.append("--reverse")
        cmd, result = await ctx.cli.run(args, session_id=sid)
        return ok("clip_repeat", sid, cmd, result)

    @t("clip_waveform")
    async def clip_waveform(clip_id: str, hide: bool = False, session_id: str | None = None) -> dict:
        """Show the audio waveform on the timeline clip (saved with the project), or hide=true."""
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(
            ["clip", "waveform", clip_id] + (["--hide"] if hide else []), session_id=sid
        )
        return ok("clip_waveform", sid, cmd, result)

    # -- transitions -------------------------------------------------------

    @t("transition_add")
    async def transition_add(
        mask_path: str,
        layer: int,
        position: float = 0,
        duration: float = 1,
        reverse: bool = False,
        session_id: str | None = None,
    ) -> dict:
        """Add a mask transition: mask = local grayscale image/SVG; place on the SAME layer as the clip
        to reveal, within that clip's visible range. reverse=true hides instead of reveals."""
        sid = ctx.sessions.resolve(session_id)
        mask = require_existing(ctx.config, mask_path, "mask")
        args = ["transition", "add", "--mask", str(mask), "--layer", str(layer)]
        args += build_args({"position": position, "duration": duration})
        if reverse:
            args.append("--reverse")
        cmd, result = await ctx.cli.run(args, session_id=sid)
        return ok("transition_add", sid, cmd, result)

    @t("transition_list")
    async def transition_list(session_id: str | None = None) -> dict:
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(["transition", "list"], session_id=sid)
        return ok("transition_list", sid, cmd, result)

    @t("transition_get")
    async def transition_get(transition_id: str, session_id: str | None = None) -> dict:
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(["transition", "get", transition_id], session_id=sid)
        return ok("transition_get", sid, cmd, result)

    @t("transition_set")
    async def transition_set(
        transition_id: str, properties: dict, session_id: str | None = None
    ) -> dict:
        """Merge editable transition properties (e.g. {\"contrast\": 4})."""
        sid = ctx.sessions.resolve(session_id)
        tmp = ctx.cli.temp_json(properties)
        try:
            cmd, result = await ctx.cli.run(
                ["transition", "set", transition_id, "--json", f"@{tmp}"], session_id=sid
            )
        finally:
            os.unlink(tmp)
        return ok("transition_set", sid, cmd, result)

    @t("transition_properties")
    async def transition_properties(
        transition_id: str, frame: int | None = None, session_id: str | None = None
    ) -> dict:
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(
            ["transition", "properties", transition_id] + build_args({"frame": frame}), session_id=sid
        )
        return ok("transition_properties", sid, cmd, result)

    @t("transition_remove")
    async def transition_remove(transition_id: str, session_id: str | None = None) -> dict:
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(["transition", "remove", transition_id], session_id=sid)
        return ok("transition_remove", sid, cmd, result)

    # -- inspection & previews ---------------------------------------------

    @t("timeline_view")
    async def timeline_view(
        start: float = 0,
        end: float | None = None,
        format: str = "text",
        detail: str | None = None,
        layer: int | None = None,
        limit: int | None = None,
        offset: int | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Timeline as text (default) or JSON. --detail summary|clips|full; range/layer/pagination to focus."""
        sid = ctx.sessions.resolve(session_id)
        args = ["timeline", "view"] + build_args(
            {
                "start": start,
                "end": end,
                "format": format,
                "detail": detail,
                "layer": layer,
                "limit": limit,
                "offset": offset,
            }
        )
        cmd, result = await ctx.cli.run(args, session_id=sid)
        return ok("timeline_view", sid, cmd, result)

    @t("timeline_overview")
    async def timeline_overview(
        start: float | None = None,
        end: float | None = None,
        layer: int | None = None,
        limit: int | None = None,
        offset: int | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Structured timeline inspection: ordered clip IDs per track, intervals, frame coordinates,
        effects, gaps/overlaps, plus the current revision (use it for expect_revision in batches)."""
        sid = ctx.sessions.resolve(session_id)
        args = ["timeline", "overview"] + build_args(
            {"start": start, "end": end, "layer": layer, "limit": limit, "offset": offset}
        )
        cmd, result = await ctx.cli.run(args, session_id=sid)
        return ok("timeline_overview", sid, cmd, result)

    @t("timeline_thumbnail")
    async def timeline_thumbnail(
        frame: int,
        output: str,
        width: int | None = None,
        height: int | None = None,
        session_id: str | None = None,
    ) -> list | dict:
        """Render one exact composed frame (1-based, project FPS) to a NEW PNG path. Returns MCP
        image content + JSON envelope. Max 4096px/axis, 8 Mi px (CLI-enforced)."""
        sid = ctx.sessions.resolve(session_id)
        out = require_fresh(ctx.config, output)
        args = ["timeline", "thumbnail", "--frame", str(frame), "--output", str(out)]
        args += build_args({"width": width, "height": height})
        cmd, result = await ctx.cli.run(args, session_id=sid)
        return image_result("timeline_thumbnail", sid, cmd, result, out, ctx.config)

    @t("timeline_strip")
    async def timeline_strip(
        end: float,
        output: str,
        start: float = 0,
        count: int | None = None,
        columns: int | None = None,
        width: int | None = None,
        height: int | None = None,
        session_id: str | None = None,
    ) -> list | dict:
        """Timecoded contact sheet of the composed timeline over [start, end) seconds to a NEW PNG.
        count = samples 1..64. Returns MCP image content + envelope."""
        sid = ctx.sessions.resolve(session_id)
        out = require_fresh(ctx.config, output)
        args = ["timeline", "strip", "--end", str(end), "--output", str(out)]
        args += build_args(
            {"start": start, "count": count, "columns": columns, "width": width, "height": height}
        )
        cmd, result = await ctx.cli.run(args, session_id=sid)
        return image_result("timeline_strip", sid, cmd, result, out, ctx.config)

    @t("timeline_image")
    async def timeline_image(
        output: str,
        start: float = 0,
        end: float | None = None,
        mode: str | None = None,
        pixels_per_second: float | None = None,
        width: int | None = None,
        height: int | None = None,
        all_tracks: bool = False,
        track_size: str | None = None,
        track_label_width: int | None = None,
        session_id: str | None = None,
    ) -> list | dict:
        """Render the full track layout (ruler, thumbnails/effects/waveforms per --mode
        auto|thumbnails|waveforms) to a NEW PNG. Returns MCP image content + envelope."""
        sid = ctx.sessions.resolve(session_id)
        out = require_fresh(ctx.config, output)
        args = ["timeline", "view", "--output", str(out)] + build_args(
            {
                "start": start,
                "end": end,
                "mode": mode,
                "pixels_per_second": pixels_per_second,
                "width": width,
                "height": height,
                "track_size": track_size,
                "track_label_width": track_label_width,
            }
        )
        if all_tracks:
            args.append("--all-tracks")
        cmd, result = await ctx.cli.run(args, session_id=sid)
        return image_result("timeline_image", sid, cmd, result, out, ctx.config)
