#!/usr/bin/env python3
"""Live demo: attach openshot-mcp to your RUNNING OpenShot GUI session and make a visible edit.

Usage:  .venv/bin/python scripts/demo_live.py

What it does:
- finds the first GUI session in the default registry (~/.openshot_qt/sessions) and adopts it
  (falls back to a fresh headless session if no GUI is open)
- imports a generated demo clip, adds it with fades, and adds an animated title text on the top layer
- renders a contact sheet (/tmp/opencode/live-preview.png) and a 3 s preview MP4
  (/tmp/opencode/live-demo.mp4) through the normal export pipeline
- does NOT save your project and does NOT stop your session — undo in the GUI with Ctrl+Z
  (CLI and GUI share undo history), or call history_undo.
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
from pathlib import Path
from typing import Any

WORK = Path("/tmp/opencode")


def dig(obj: Any, key: str) -> Any:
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


async def call(client, name: str, **args: Any) -> Any:
    res = await client.call_tool(name, args)
    data = getattr(res, "data", None) or getattr(res, "structured_content", None)
    if data is None and getattr(res, "content", None):
        for block in res.content:
            if getattr(block, "type", None) == "text":
                data = json.loads(block.text)
                break
    if getattr(res, "is_error", False):
        raise RuntimeError(f"{name}: {res.content[0].text[:500]}")
    if isinstance(data, dict) and data.get("ok") is False:
        raise RuntimeError(f"{name}: {json.dumps(data)[:500]}")
    return data if data is not None else {"content": [type(b).__name__ for b in res.content]}


async def main() -> None:
    # Point at the DEFAULT registry so the running GUI editor is visible.
    os.environ["OPENSHOT_SESSION_DIR"] = os.path.expanduser("~/.openshot_qt/sessions")
    from fastmcp import Client
    from openshot_mcp.server import mcp

    WORK.mkdir(parents=True, exist_ok=True)
    media = WORK / "demo-clip.mp4"
    if not media.exists():
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error",
             "-f", "lavfi", "-i", "testsrc=duration=6:size=1280x720:rate=30",
             "-f", "lavfi", "-i", "sine=frequency=440:duration=6",
             "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(media)],
            check=True,
        )

    async with Client(mcp) as client:
        info = await call(client, "server_info")
        print(f"CLI alive: {info['cli_alive']}, versions match lock: {info['version_match']['match']}")
        sessions = info["reachable_sessions"] or []
        gui = next((s for s in sessions if s.get("mode") == "gui"), None)
        if gui:
            sid = gui["session_id"]
            await call(client, "session_adopt", session_id=sid)
            print(f"attached to your GUI session {sid}")
        else:
            started = await call(client, "session_start")
            sid = started["result"]["session_id"]
            print(f"no GUI session found; started headless {sid}")

        proj = await call(client, "project_get")
        layers = dig(proj, "layers")
        print("project counts:", dig(proj, "counts"))
        bottom, top = layers[0]["number"], layers[-1]["number"]

        imp = await call(client, "file_import", path=str(media))
        fid = dig(imp, "id") or dig(imp, "file_id")
        clip = await call(client, "clip_add", file_id=fid, layer=bottom, position=0, end=6)
        cid = dig(clip, "id")
        await call(client, "clip_fade", clip_id=cid, fade_in=0.5, fade_out=0.5)

        tx = await call(client, "text_add", text="Hello from openshot-mcp", layer=top,
                        position=0, duration=3, place="center", size=96, bold=True,
                        color="#ffffff", background="#80000000",
                        background_padding=24, background_corner=16)
        tid = dig(tx, "id")
        for prop in ("scale_x", "scale_y"):
            await call(client, "keyframe_set", object="clip", object_id=tid, property=prop,
                       space="clip", unit="seconds", at=0, value=0.6)
            await call(client, "keyframe_set", object="clip", object_id=tid, property=prop,
                       space="clip", unit="seconds", at=1, value=1.0, easing="ease-in-out")

        ov = await call(client, "timeline_overview")
        print("timeline now:", dig(ov, "counts"))

        await call(client, "timeline_strip", end=6, output=str(WORK / "live-preview.png"), count=6)
        out = WORK / "live-demo.mp4"
        if out.exists():
            out.unlink()
        await call(client, "export_validate", output=str(out))
        await call(client, "export_start", output=str(out), start_frame=1, end_frame=90,
                   wait=True, wait_timeout=240)
        print(f"export: {out} ({out.stat().st_size} bytes)")
        print(f"contact sheet: {WORK / 'live-preview.png'}")
        print("\nDONE — check your OpenShot window: the demo clip and the animated title")
        print("should be visible live. Ctrl+Z in the GUI undoes the batch (shared history).")


if __name__ == "__main__":
    asyncio.run(main())
