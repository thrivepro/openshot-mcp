#!/usr/bin/env python3
"""End-to-end smoke test (Spec 06 §2): drives the real MCP server in-process via a FastMCP
client against a real headless openshot-cli session.

Flow: server_info -> session_start -> project_get -> file_import -> clip_add -> text_add
      -> keyframe_set x2 -> timeline_overview -> export_validate -> export_start(wait)
      -> verify MP4 with ffprobe -> project_save -> session_stop.

Usage: .venv/bin/python scripts/smoke.py
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any


def make_media(workdir: Path) -> Path:
    media = workdir / "media.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "lavfi", "-i", "testsrc=duration=4:size=1280x720:rate=30",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=4",
            "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest",
            str(media),
        ],
        check=True,
    )
    return media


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


async def call(client, name: str, **args: Any) -> dict:
    res = await client.call_tool(name, args)
    data = getattr(res, "data", None)
    if data is None:
        data = getattr(res, "structured_content", None)
    if data is None and getattr(res, "content", None):
        data = json.loads(res.content[0].text)
    if getattr(res, "is_error", False) or (isinstance(data, dict) and data.get("ok") is False):
        raise RuntimeError(f"tool {name} failed: {json.dumps(data)[:1000]}")
    return data


async def run_smoke(workdir: Path) -> bool:
    workdir.mkdir(parents=True, exist_ok=True)
    # Must be set BEFORE importing the server (config is read at import time).
    os.environ["OPENSHOT_SESSION_DIR"] = str(workdir / "sessions")

    from fastmcp import Client  # noqa: E402
    from openshot_mcp.server import mcp  # noqa: E402

    media = make_media(workdir)
    out_mp4 = workdir / "smoke-out.mp4"
    out_osp = workdir / "smoke.osp"
    sid = None

    async def call_checked(name: str, **args: Any) -> dict:
        data = await call(client, name, **args)
        print(f"  ok: {name}")
        return data

    async with Client(mcp) as client:
        info = await call_checked("server_info")
        assert info["cli_alive"], f"CLI not reachable: {info}"
        assert info["versions"].get("openshot_qt"), f"no openshot version detected: {info['versions']}"
        print(f"  versions: {info['versions']} match={info['version_match']['match']}")

        started = await call_checked("session_start")
        sid = started["result"]["session_id"]
        assert ctx_current(mcp, sid)

        proj = await call_checked("project_get")
        layers = dig(proj["result"], "layers")
        assert layers, f"no layers in project_get: {proj}"
        layer_number = layers[0]["number"]
        text_layer = layers[1]["number"]

        imp = await call_checked("file_import", path=str(media))
        file_id = dig(imp["result"], "id") or dig(imp["result"], "file_id")
        assert file_id, f"no file id in import result: {imp}"

        clip = await call_checked(
            "clip_add", file_id=file_id, layer=layer_number, position=0, start=0, end=4
        )
        clip_id = dig(clip["result"], "id")
        assert clip_id, f"no clip id: {clip}"

        txt = await call_checked(
            "text_add",
            text="Phase 0 smoke",
            layer=text_layer,
            position=0,
            duration=2,
            place="lower-third",
            size=72,
            color="#ffffff",
        )
        text_id = dig(txt["result"], "id")
        assert text_id, f"no text clip id: {txt}"

        await call_checked(
            "keyframe_set",
            object="clip", object_id=clip_id, property="scale_x",
            space="clip", unit="seconds", at=0, value=1,
        )
        await call_checked(
            "keyframe_set",
            object="clip", object_id=clip_id, property="scale_x",
            space="clip", unit="seconds", at=1, value=1.2, easing="ease-in-out",
        )
        kf = await call_checked(
            "keyframe_list", object="clip", object_id=clip_id, property="scale_x",
            space="clip", unit="seconds",
        )
        assert dig(kf["result"], "points"), f"keyframe curve empty: {kf}"

        ov = await call_checked("timeline_overview")
        items = dig(ov["result"], "items")
        assert items is not None and len(items) >= 2, f"expected >=2 timeline items: {ov}"

        await call_checked("export_validate", output=str(out_mp4))
        job = await call_checked(
            "export_start", output=str(out_mp4), wait=True, wait_timeout=300
        )
        assert out_mp4.exists() and out_mp4.stat().st_size > 0, f"export produced no file: {job}"
        dur = float(
            subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                 "-of", "csv=p=0", str(out_mp4)],
                capture_output=True, text=True, check=True,
            ).stdout.strip()
        )
        assert abs(dur - 4.0) < 0.6, f"unexpected duration {dur}"
        print(f"  export: {out_mp4.name} {out_mp4.stat().st_size} bytes, {dur:.2f}s")

        await call_checked("project_save", path=str(out_osp))
        assert out_osp.exists(), "project_save produced no .osp"

        await call_checked("session_stop")
        sid = None

    listing = await _session_list_after()
    print(f"  sessions after stop: {listing}")
    print(f"SMOKE PASS — artifacts in {workdir}")
    return True


def ctx_current(mcp, sid: str) -> bool:
    from openshot_mcp.server import ctx

    return ctx.sessions.current == sid


async def _session_list_after() -> Any:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    proc = await asyncio.create_subprocess_exec(
        "openshot-cli", "session", "list",
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        env={**os.environ, "OPENSHOT_SESSION_DIR": os.environ["OPENSHOT_SESSION_DIR"]},
    )
    out, _ = await proc.communicate()
    return out.decode().strip()


def main() -> int:
    workdir = Path(tempfile.mkdtemp(prefix="openshot-mcp-smoke-", dir="/tmp/opencode"))
    print(f"smoke workdir: {workdir}")
    try:
        ok = asyncio.run(run_smoke(workdir))
        return 0 if ok else 1
    except Exception as e:
        print(f"SMOKE FAIL: {type(e).__name__}: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
