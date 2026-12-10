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


def dig(obj: Any, key: str) -> Any:
    """Depth-first search for the first occurrence of key in nested dicts/lists."""
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        for v in obj.values():
            found = dig(v, key)
            if found is not None:
                return found
    elif isinstance(obj, list):
        for v in obj:
            found = dig(v, key)
            if found is not None:
                return found
    return None


def register_all(mcp, ctx) -> None:
    from . import batch, composites, effects, export as export_tools
    from . import keyframes, lifecycle, media, profiles, project, text, timeline

    for mod in (lifecycle, project, profiles, media, timeline, text, effects, keyframes, batch, export_tools, composites):
        mod.register(mcp, ctx)
