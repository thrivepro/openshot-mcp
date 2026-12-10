"""Image results: MCP ImageContent blocks + JSON envelope (Spec 03 §9).

Image tools return a list of content blocks [ImageContent, TextContent(envelope)]
when the PNG fits OPENSHOT_MCP_MAX_IMAGE_BYTES, otherwise a plain dict envelope
with the path (agent should re-render smaller).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastmcp.utilities.types import Image
from mcp.types import TextContent

from .config import Config


def image_result(
    tool: str,
    session_id: str | None,
    cmd: list[str],
    result: Any,
    png_path: Path,
    cfg: Config,
) -> list | dict:
    data = png_path.read_bytes()
    env: dict[str, Any] = {
        "ok": True,
        "tool": tool,
        "session_id": session_id,
        "cli": {"cmd": cmd, "exit_code": 0},
        "result": result,
        "image_path": str(png_path),
        "image_bytes": len(data),
    }
    if len(data) > cfg.max_image_bytes:
        env["note"] = (
            "Image exceeds OPENSHOT_MCP_MAX_IMAGE_BYTES; not inlined. "
            "Re-render with smaller width/height/count."
        )
        return env
    blocks = [Image(data=data, format="png").to_image_content(), TextContent(type="text", text=json.dumps(env))]
    return blocks
