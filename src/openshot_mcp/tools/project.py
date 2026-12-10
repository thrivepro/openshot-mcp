"""Project tools: project_get/open/save (Spec 02 §2)."""
from __future__ import annotations

from ..errors import ToolError
from ..paths import require_existing, resolve_path
from . import make_tool, ok


def register(mcp, ctx) -> None:
    t = make_tool(mcp, ctx)

    @t("project_get")
    async def project_get(session_id: str | None = None) -> dict:
        """Inspect the current project: revision, profile (width/height/fps), layers (use layer
        NUMBERS for clip add), and object counts. Call this FIRST before editing — use returned
        IDs and the revision (expect_revision), never guesses."""
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(["project", "get"], session_id=sid)
        return ok("project_get", sid, cmd, result)

    @t("project_open")
    async def project_open(path: str, discard: bool = False, session_id: str | None = None) -> dict:
        """Open an existing .osp in the current session (replaces the current project; refuses to
        discard unsaved edits unless discard=true)."""
        sid = ctx.sessions.resolve(session_id)
        p = require_existing(ctx.config, path, "project")
        cmd, result = await ctx.cli.run(
            ["project", "open", str(p)] + (["--discard"] if discard else []), session_id=sid
        )
        return ok("project_open", sid, cmd, result)

    @t("project_save")
    async def project_save(path: str, overwrite: bool = False, session_id: str | None = None) -> dict:
        """Save the editable .osp project (separate from any export). Refuses existing files unless
        overwrite=true. Saving does NOT render video — use export_start for that."""
        sid = ctx.sessions.resolve(session_id)
        p = resolve_path(ctx.config, path)
        if p.exists() and not overwrite:
            raise ToolError(
                "output_exists",
                f"Project file already exists: {p}",
                hint="Pass overwrite=true to replace it.",
            )
        if not p.parent.is_dir():
            raise ToolError("not_found", f"Directory does not exist: {p.parent}")
        cmd, result = await ctx.cli.run(
            ["project", "save", str(p)] + (["--overwrite"] if overwrite else []), session_id=sid
        )
        return ok("project_save", sid, cmd, result)
