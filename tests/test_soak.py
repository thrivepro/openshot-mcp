"""Soak test (Spec 06 §3, Phase 5): many sequential edits + checkpoint saves + an export in ONE
headless session; verifies revision monotonicity and that no CLI client processes leak.

Not run by default (skipped via addopts `-m 'not soak'`). Run explicitly:

    .venv/bin/python -m pytest -o addopts="" -m soak tests/test_soak.py -q

Edit count configurable via OPENSHOT_MCP_SOAK_EDITS (default 250).
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
from pathlib import Path
from typing import Any

import pytest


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
    return data


def count_cli_procs() -> int:
    r = subprocess.run(["pgrep", "-c", "-f", "openshot-cli"], capture_output=True, text=True)
    return int(r.stdout.strip() or 0)


async def run_soak(workdir: Path) -> dict:
    workdir.mkdir(parents=True, exist_ok=True)
    os.environ["OPENSHOT_SESSION_DIR"] = str(workdir / "sessions")
    from fastmcp import Client
    from openshot_mcp.server import mcp

    media = workdir / "media.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error",
         "-f", "lavfi", "-i", "testsrc=duration=8:size=1280x720:rate=30",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=8",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(media)],
        check=True,
    )
    edits_target = int(os.environ.get("OPENSHOT_MCP_SOAK_EDITS", "250"))
    before = count_cli_procs()
    stats: dict[str, Any] = {"edits": 0, "saves": 0, "max_revision": 0}

    async with Client(mcp) as client:
        await call(client, "session_start")
        proj = await call(client, "project_get")
        layer = dig(proj, "layers")[0]["number"]
        imp = await call(client, "file_import", path=str(media))
        fid = dig(imp, "id") or dig(imp, "file_id")
        c = await call(client, "clip_add", file_id=fid, layer=layer, position=0, end=8)
        clip_id = dig(c, "id")

        last_rev = -1
        for i in range(edits_target):
            op = i % 4
            if op == 0:
                await call(client, "clip_set", clip_id=clip_id,
                           properties={"volume": round(0.5 + (i % 5) * 0.1, 2)})
            elif op == 1:
                await call(client, "keyframe_set", object="clip", object_id=clip_id,
                           property="scale_x", space="clip", unit="seconds",
                           at=float(i % 8), value=round(1.0 + (i % 7) * 0.05, 3))
            elif op == 2:
                await call(client, "edit_apply", edits=[{
                    "method": "clip.fade",
                    "params": {"id": clip_id, "fade_in": 0.2, "fade_out": 0.2},
                }])
            else:
                ov = await call(client, "timeline_overview")
                rev = dig(ov, "revision")
                if rev is not None:
                    assert rev >= last_rev, f"revision went backwards: {last_rev} -> {rev}"
                    last_rev = rev
                    stats["max_revision"] = max(stats["max_revision"], rev)
            stats["edits"] += 1
            if (i + 1) % 50 == 0:
                await call(client, "project_save", path=str(workdir / "checkpoint.osp"), overwrite=True)
                stats["saves"] += 1

        out = workdir / "soak.mp4"
        await call(client, "export_validate", output=str(out))
        await call(client, "export_start", output=str(out), wait=True, wait_timeout=300)
        assert out.exists() and out.stat().st_size > 0, "soak export produced no file"
        await call(client, "project_save", path=str(workdir / "final.osp"))
        await call(client, "session_stop")

    after = count_cli_procs()
    stats["cli_procs_before"] = before
    stats["cli_procs_after"] = after
    assert after <= before + 1, f"leaked CLI client processes: {before} -> {after}"
    return stats


@pytest.mark.soak
@pytest.mark.integration
def test_soak_long_session(tmp_path):
    stats = asyncio.run(run_soak(tmp_path))
    print(f"\nsoak stats: {stats}")
    assert stats["edits"] >= 200
    assert stats["saves"] >= 4
