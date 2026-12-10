"""Tool registration helpers. Every tool returns the Spec 00 §5 success envelope;
ToolError exceptions become MCP error results carrying the JSON envelope as text."""
from __future__ import annotations

from typing import Any


def make_tool(mcp, ctx):
    """Decorator factory applying the optional tool-name prefix."""
    prefix = ctx.config.tool_prefix

    def deco(name: str):
        return mcp.tool(name=prefix + name)

    return deco


def ok(tool: str, session_id: str | None, cmd: list[str], result: Any) -> dict:
    return {
        "ok": True,
        "tool": tool,
        "session_id": session_id,
        "cli": {"cmd": cmd, "exit_code": 0},
        "result": result,
    }


def register_all(mcp, ctx) -> None:
    from . import batch, effects, export as export_tools
    from . import keyframes, lifecycle, media, profiles, project, text, timeline

    for mod in (lifecycle, project, profiles, media, timeline, text, effects, keyframes, batch, export_tools):
        mod.register(mcp, ctx)
