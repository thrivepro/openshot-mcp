"""Integration test for the Phase 1-3 wrappers: exercises every new tool group against a real
headless session. Run: .venv/bin/python -m pytest tests/test_wrappers.py -q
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
        first = res.content[0]
        data = json.loads(first.text) if getattr(first, "type", None) == "text" else None
        if data is None:  # image-first result: envelope is the TextContent block
            for block in res.content:
                if getattr(block, "type", None) == "text":
                    data = json.loads(block.text)
                    break
    if getattr(res, "is_error", False):
        text = res.content[0].text if res.content else ""
        raise RuntimeError(f"{name}: {text[:600]}")
    if isinstance(data, dict) and data.get("ok") is False:
        raise RuntimeError(f"{name}: {json.dumps(data)[:600]}")
    return data if data is not None else {"content": [type(b).__name__ for b in res.content]}


def make_media(workdir: Path) -> Path:
    media = workdir / "media.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error",
         "-f", "lavfi", "-i", "testsrc=duration=6:size=1280x720:rate=30",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=6",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(media)],
        check=True,
    )
    mask = workdir / "mask.png"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
         "gradients=size=320x180:duration=1", "-frames:v", "1", str(mask)],
        check=True,
    )
    return media, mask


async def run_wrappers(workdir: Path) -> list[str]:
    workdir.mkdir(parents=True, exist_ok=True)
    os.environ["OPENSHOT_SESSION_DIR"] = str(workdir / "sessions")
    from fastmcp import Client
    from openshot_mcp.server import mcp

    media, mask = make_media(workdir)
    done: list[str] = []

    async def step(name: str, **args: Any) -> Any:
        data = await call(client, name, **args)
        done.append(name)
        return data

    async with Client(mcp) as client:
        await step("session_start")
        proj = await step("project_get")
        layers = dig(proj, "layers")
        l1, l2 = layers[0]["number"], layers[1]["number"]

        # profiles
        await step("profile_list", search="1920")
        await step("profile_get", profile_id="builtin:01080x1920p0030_09-16")
        await step("project_profile_get")

        # media
        imp = await step("file_import", path=str(media))
        file_id = dig(imp, "id") or dig(imp, "file_id")
        assert file_id
        await step("file_list")
        await step("file_get", file_id=file_id)
        await step("profile_match", file_id=file_id)
        r = await step("file_thumbnail", file_id=file_id, frame=1, output=str(workdir / "f1.png"))
        assert (workdir / "f1.png").exists()
        r = await step("file_strip", file_id=file_id, end=2, output=str(workdir / "fstrip.png"), count=4)
        assert (workdir / "fstrip.png").exists()

        # clips
        c1 = await step("clip_add", file_id=file_id, layer=l1, position=0, start=0, end=4)
        clip1 = dig(c1, "id")
        c2 = await step("clip_add", file_id=file_id, layer=l1, position=4, start=0, end=2)
        clip2 = dig(c2, "id")
        assert clip1 and clip2
        await step("clip_list")
        await step("clip_get", clip_id=clip1)
        await step("clip_properties", clip_id=clip1)
        await step("clip_set", clip_id=clip1, properties={"volume": 0.8})
        await step("clip_adjust", clip_id=clip1, values={"volume": {"multiply": 1.0}})
        await step("clip_fade", clip_id=clip1, fade_in=0.5, fade_out=0.5)
        await step("clip_motion", clip_id=clip1, preset="slide-in-left")
        await step("clip_look", clip_id=clip1, effect="ColorGrade", preset="warm_up")
        await step("clip_speed", clip_id=clip1, mode="forward", factor=2)
        await step("clip_speed", clip_id=clip1, mode="reset")
        await step("clip_repeat", clip_id=clip2, passes=2)
        await step("clip_speed", clip_id=clip2, mode="reset")
        await step("clip_waveform", clip_id=clip1)
        await step("clip_waveform", clip_id=clip1, hide=True)
        sp = await step("clip_split", clip_id=clip1, at=2)

        # transitions
        tr = await step("transition_add", mask_path=str(mask), layer=l1, position=0, duration=1)
        tid = dig(tr, "id")
        if tid:
            await step("transition_list")
            await step("transition_get", transition_id=tid)
            await step("transition_set", transition_id=tid, properties={"contrast": 4})
            await step("transition_properties", transition_id=tid)
            await step("transition_remove", transition_id=tid)
        else:
            await step("transition_list")

        # effects
        await step("effects_list")
        await step("effects_help", effect_type="saturation")
        ef = await step("effects_add", clip_id=clip1, effect_type="saturation")
        eff_id = dig(ef, "id")
        assert eff_id
        await step("effects_set", effect_id=eff_id, properties={"saturation": 1.2})
        await step("effects_get", effect_id=eff_id)
        await step("effects_properties", effect_id=eff_id)
        await step("effects_instances")
        await step("keyframe_set", object="effect", object_id=eff_id, property="saturation",
                   space="clip", at=0, value=0, unit="seconds")
        await step("keyframe_list", object="effect", object_id=eff_id, property="saturation")
        await step("effects_remove", effect_id=eff_id)

        # keyframes on clip
        await step("keyframe_presets")
        await step("keyframe_set", object="clip", object_id=clip1, property="scale_x",
                   space="clip", unit="seconds", at=0, value=1)
        await step("keyframe_set", object="clip", object_id=clip1, property="scale_x",
                   space="clip", unit="seconds", at=1, value=1.2, easing="ease-in-out")
        kl = await step("keyframe_list", object="clip", object_id=clip1, property="scale_x",
                        space="clip", unit="seconds")
        points = dig(kl, "points")
        assert points
        await step("keyframe_preview", object="clip", object_id=clip1, property="scale_x",
                   space="clip", unit="seconds", start=0, end=1)
        await step("keyframe_transform", object="clip", object_id=clip1, property="scale_x",
                   space="clip", unit="seconds", start=0, end=1, offset=0.5, scale=1)
        await step("keyframe_copy", object="clip", object_id=clip2, property="scale_x",
                   source_id=clip1, mode="merge", at=1, space="clip", unit="seconds")
        await step("keyframe_paste", object="clip", object_id=clip2, property="scale_x",
                   points=points, mode="merge", space="clip", unit="seconds")
        # transform above shifted points by +0.5s -> they now sit at 0.5 and 1.5
        await step("keyframe_remove", object="clip", object_id=clip1, property="scale_x",
                   space="clip", unit="seconds", at=1.5)
        await step("keyframe_clear", object="clip", object_id=clip1, property="scale_x", value=1)

        # text
        tx = await step("text_add", text="Wrapper test", layer=l2, position=0, duration=2,
                        place="lower-third", size=64, color="#ffffff", bold=True)
        text_id = dig(tx, "id")
        assert text_id
        await step("text_get", clip_id=text_id)
        await step("text_set", clip_id=text_id, size=48, color="#ffff00")
        await step("text_list")
        await step("text_fonts", search="noto")
        await step("text_reset", clip_id=text_id, keyframes_only=True)

        # batch / history / operations
        sel = await step("edit_select", selector={"layer": l1})
        revision = dig(sel, "revision")
        batch = [
            {"method": "clip.fade", "params": {"id": clip2, "fade_in": 0.5, "fade_out": 0.5}},
        ]
        await step("edit_apply", edits=batch, dry_run=True)
        await step("edit_apply", edits=batch, expect_revision=revision)
        await step("edit_bulk", selector={"ids": [clip2]},
                   template=[{"method": "clip.set", "params": {"values": {"volume": 0.5}}}],
                   dry_run=True)
        await step("edit_bulk", selector={"ids": [clip2]},
                   template=[{"method": "clip.set", "params": {"values": {"volume": 0.5}}}])
        await step("history_undo")
        await step("history_redo")
        ops = await step("operation_list")
        op_id = dig(ops, "id")
        if op_id:
            await step("operation_get", operation_id=op_id)

        # timeline views & images
        await step("timeline_view", format="json")
        await step("timeline_overview")
        r = await step("timeline_thumbnail", frame=1, output=str(workdir / "t1.png"))
        assert (workdir / "t1.png").exists()
        r = await step("timeline_strip", end=4, output=str(workdir / "tstrip.png"), count=4)
        assert (workdir / "tstrip.png").exists()
        r = await step("timeline_image", output=str(workdir / "tracks.png"), mode="waveforms")
        assert (workdir / "tracks.png").exists()

        # profile change on populated timeline + save + stop
        await step("project_profile_set", profile_id="builtin:01080x1920p0030_09-16")
        await step("project_profile_get")
        await step("project_save", path=str(workdir / "wrappers.osp"))
        assert (workdir / "wrappers.osp").exists()
        await step("session_stop")

    return done


@pytest.mark.integration
def test_core_wrappers(tmp_path):
    done = asyncio.run(run_wrappers(tmp_path))
    print(f"\nexercised {len(done)} tools: {', '.join(done)}")
    assert len(done) >= 45
