"""Media tools: file import/list/get/remove + thumbnails/strips (Spec 03 §2, §9)."""
from __future__ import annotations

from ..cli import build_args
from ..images import image_result
from ..paths import require_existing, require_fresh
from . import make_tool, ok


def register(mcp, ctx) -> None:
    t = make_tool(mcp, ctx)

    @t("file_import")
    async def file_import(path: str, session_id: str | None = None) -> dict:
        """Import a media file into the project (undoable). Returns the file ID — use it for
        clip_add / profile_match / export --from-file. Note: image sequences are NOT auto-detected;
        convert them to a video with ffmpeg first. Probe with ffprobe if you need duration/FPS."""
        sid = ctx.sessions.resolve(session_id)
        p = require_existing(ctx.config, path, "media")
        cmd, result = await ctx.cli.run(["file", "import", str(p)], session_id=sid)
        return ok("file_import", sid, cmd, result)

    @t("file_list")
    async def file_list(session_id: str | None = None) -> dict:
        """List imported source files with their IDs."""
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(["file", "list"], session_id=sid)
        return ok("file_list", sid, cmd, result)

    @t("file_get")
    async def file_get(file_id: str, session_id: str | None = None) -> dict:
        """Get the native JSON object for an imported file (streams, duration, FPS, ...)."""
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(["file", "get", file_id], session_id=sid)
        return ok("file_get", sid, cmd, result)

    @t("file_remove")
    async def file_remove(file_id: str, session_id: str | None = None) -> dict:
        """Remove an imported file from the project (does NOT delete media from disk). Rejected while
        any clip references it. Undoable."""
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(["file", "remove", file_id], session_id=sid)
        return ok("file_remove", sid, cmd, result)

    @t("file_thumbnail")
    async def file_thumbnail(
        file_id: str,
        frame: int,
        output: str,
        width: int | None = None,
        height: int | None = None,
        session_id: str | None = None,
    ) -> list | dict:
        """Render one exact source frame (1-based at SOURCE FPS) to a NEW PNG. Returns MCP image
        content + envelope."""
        sid = ctx.sessions.resolve(session_id)
        out = require_fresh(ctx.config, output)
        args = ["file", "thumbnail", file_id, "--frame", str(frame), "--output", str(out)]
        args += build_args({"width": width, "height": height})
        cmd, result = await ctx.cli.run(args, session_id=sid)
        return image_result("file_thumbnail", sid, cmd, result, out, ctx.config)

    @t("file_strip")
    async def file_strip(
        file_id: str,
        end: float,
        output: str,
        start: float = 0,
        count: int | None = None,
        columns: int | None = None,
        width: int | None = None,
        height: int | None = None,
        session_id: str | None = None,
    ) -> list | dict:
        """Contact sheet of a source file over [start, end) source seconds to a NEW PNG. Returns MCP
        image content + envelope."""
        sid = ctx.sessions.resolve(session_id)
        out = require_fresh(ctx.config, output)
        args = ["file", "strip", file_id, "--end", str(end), "--output", str(out)]
        args += build_args(
            {"start": start, "count": count, "columns": columns, "width": width, "height": height}
        )
        cmd, result = await ctx.cli.run(args, session_id=sid)
        return image_result("file_strip", sid, cmd, result, out, ctx.config)
