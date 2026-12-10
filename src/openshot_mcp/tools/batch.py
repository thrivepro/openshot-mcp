"""Batch edits, selection, undo/redo, operations (Spec 03 §8)."""
from __future__ import annotations

import os

from ..cli import build_args
from . import make_tool, ok


def register(mcp, ctx) -> None:
    t = make_tool(mcp, ctx)

    @t("edit_select")
    async def edit_select(selector: dict, session_id: str | None = None) -> dict:
        """Preview a deterministic clip selection WITHOUT editing. Selector keys (AND-combined):
        ids[], layer, start/end (timeline seconds, half-open overlap), file_id, effect (class/alias),
        text: true, or {\"all\": true}. Max 256 clips. Returns ordered clips + current revision
        (pass it as expect_revision when applying)."""
        sid = ctx.sessions.resolve(session_id)
        tmp = ctx.cli.temp_json(selector)
        try:
            cmd, result = await ctx.cli.run(["edit", "select", "--json", f"@{tmp}"], session_id=sid)
        finally:
            os.unlink(tmp)
        return ok("edit_select", sid, cmd, result)

    @t("edit_apply")
    async def edit_apply(
        edits: list,
        dry_run: bool = False,
        expect_revision: int | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Apply an ordered batch of mutation commands as ONE undo group (max 256). Each entry:
        {\"method\": \"clip.set\", \"params\": {...}, \"as\": \"optional_name\"}; later params may use
        {\"$ref\": \"name.field\"} referencing EARLIER names only. Examples of methods: file.import,
        clip.add, clip.set, clip.fade, clip.split, effects.add, effects.set, text.add, text.set,
        transition.add, project.profile.set. Validate first with dry_run=true, then apply with
        expect_revision from project_get/timeline_overview/edit_select. Invalid input changes
        nothing; runtime failures report completed operations (undo reverts the group)."""
        sid = ctx.sessions.resolve(session_id)
        tmp = ctx.cli.temp_json(edits)
        try:
            args = ["edit", "apply", "--json", f"@{tmp}"] + build_args(
                {"dry_run": dry_run, "expect_revision": expect_revision}
            )
            cmd, result = await ctx.cli.run(args, session_id=sid)
        finally:
            os.unlink(tmp)
        return ok("edit_apply", sid, cmd, result)

    @t("edit_bulk")
    async def edit_bulk(
        selector: dict,
        template: list,
        dry_run: bool = False,
        expect_revision: int | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Apply a command template to EACH clip matched by selector, as one undo group (max 256
        expanded). Existing-clip commands inherit id; effects.add inherits clip_id; named $refs are
        local to each clip. Preview with edit_select first."""
        sid = ctx.sessions.resolve(session_id)
        tmp_sel = ctx.cli.temp_json(selector)
        tmp_tpl = ctx.cli.temp_json(template)
        try:
            args = ["edit", "bulk", "--select", f"@{tmp_sel}", "--json", f"@{tmp_tpl}"]
            args += build_args({"dry_run": dry_run, "expect_revision": expect_revision})
            cmd, result = await ctx.cli.run(args, session_id=sid)
        finally:
            os.unlink(tmp_sel)
            os.unlink(tmp_tpl)
        return ok("edit_bulk", sid, cmd, result)

    @t("history_undo")
    async def history_undo(session_id: str | None = None) -> dict:
        """Undo the latest transaction (a successful edit_apply/edit_bulk batch is ONE transaction).
        Shared with the GUI editor's history."""
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(["history", "undo"], session_id=sid)
        return ok("history_undo", sid, cmd, result)

    @t("history_redo")
    async def history_redo(session_id: str | None = None) -> dict:
        """Redo the latest undone transaction."""
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(["history", "redo"], session_id=sid)
        return ok("history_redo", sid, cmd, result)

    @t("operation_list")
    async def operation_list(session_id: str | None = None) -> dict:
        """List recent mutations/exports with operation IDs and outcomes (session-only, bounded).
        THE timeout-retry path: after a timed-out mutation, check here before retrying."""
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(["operation", "list"], session_id=sid)
        return ok("operation_list", sid, cmd, result)

    @t("operation_get")
    async def operation_get(operation_id: str, session_id: str | None = None) -> dict:
        """Get the recorded result/error of a recent operation — use after a timeout to learn whether
        the mutation actually applied before retrying."""
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(["operation", "get", operation_id], session_id=sid)
        return ok("operation_get", sid, cmd, result)
