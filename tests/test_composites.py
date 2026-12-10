"""Integration tests for Phase 4 composites (Spec 05). Run: .venv/bin/python -m pytest tests/test_composites.py -q
Needs the 'composites' extra (faster-whisper, librosa). Downloads the tiny whisper model on first run."""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import wave
from pathlib import Path
from typing import Any

import numpy as np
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
        text = res.content[0].text if res.content else ""
        raise RuntimeError(f"{name}: {text[:600]}")
    if isinstance(data, dict) and data.get("ok") is False:
        raise RuntimeError(f"{name}: {json.dumps(data)[:600]}")
    return data if data is not None else {"content": [type(b).__name__ for b in res.content]}


async def call_err(client, name: str, **args: Any) -> str:
    """Call a tool expected to fail; return the error text (in-memory Client re-raises
    tool exceptions, so catch; over stdio it arrives as an isError result)."""
    try:
        res = await client.call_tool(name, args)
    except Exception as e:
        return str(e)
    assert getattr(res, "is_error", False), f"{name} unexpectedly succeeded"
    return res.content[0].text if res.content else ""


def make_media(workdir: Path) -> dict[str, Path]:
    media = workdir / "media.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error",
         "-f", "lavfi", "-i", "testsrc=duration=6:size=1280x720:rate=30",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=6",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(media)],
        check=True,
    )
    m2 = workdir / "media2.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error",
         "-f", "lavfi", "-i", "testsrc2=duration=3:size=1280x720:rate=30",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(m2)],
        check=True,
    )
    overlay = workdir / "overlay.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error",
         "-f", "lavfi", "-i", "color=c=red@0.5:size=320x180:rate=30:duration=2",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(overlay)],
        check=True,
    )
    # 120 BPM click track, 4 s, mono 22.05 kHz wav
    click = workdir / "click120.wav"
    sr = 22050
    beat = 60.0 / 120.0
    n = int(sr * 4.0)
    y = np.zeros(n)
    click_len = int(0.03 * sr)
    t = np.arange(click_len) / sr
    impulse = np.exp(-t * 80) * np.sin(2 * np.pi * 1000 * t)
    k = 0
    while k * beat * sr + click_len < n:
        t0 = int(k * beat * sr)
        y[t0:t0 + click_len] += impulse
        k += 1
    y = (y / (np.max(np.abs(y)) + 1e-9) * 0.8 * 32767).astype(np.int16)
    with wave.open(str(click), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(y.tobytes())
    return {"media": media, "media2": m2, "overlay": overlay, "click": click}


FAKE_TRANSCRIPT = [
    {"start": 0.0, "end": 1.0, "text": "Hello world",
     "words": [{"start": 0.0, "end": 0.5, "word": "Hello"}, {"start": 0.5, "end": 1.0, "word": "world"}]},
    {"start": 1.0, "end": 1.5, "text": "um",
     "words": [{"start": 1.0, "end": 1.5, "word": "um"}]},
    {"start": 3.0, "end": 4.0, "text": "second part here",
     "words": [{"start": 3.0, "end": 3.3, "word": "second"}, {"start": 3.3, "end": 3.6, "word": "part"},
               {"start": 3.6, "end": 4.0, "word": "here"}]},
]


async def run_composites(workdir: Path) -> list[str]:
    workdir.mkdir(parents=True, exist_ok=True)
    os.environ["OPENSHOT_SESSION_DIR"] = str(workdir / "sessions")
    from fastmcp import Client
    from openshot_mcp.server import mcp

    files = make_media(workdir)
    done: list[str] = []

    async def step(name: str, **args: Any) -> Any:
        data = await call(client, name, **args)
        done.append(name)
        return data

    async with Client(mcp) as client:
        await step("session_start")
        proj = await step("project_get")
        layers = dig(proj, "layers")

        # 1. transcribe (tiny model; sine audio -> segments may be empty, structure must exist)
        tr = await step("transcribe", path=str(files["media"]), model="tiny",
                        output_dir=str(workdir), base_name="media")
        assert "segments" in tr["result"] and tr["result"]["model"] == "tiny"
        assert Path(tr["result"]["files"]["srt_path"]).exists()
        assert Path(tr["result"]["files"]["json_path"]).exists()

        # import media for caption-effect + assembly steps
        imp = await step("file_import", path=str(files["media"]))
        file_id = dig(imp, "id") or dig(imp, "file_id")
        c1 = await step("clip_add", file_id=file_id, layer=layers[0]["number"], position=0, end=6)
        clip_id = dig(c1, "id")

        # 2. captions: text_clips mode
        cap = await step("captions_add", transcript=FAKE_TRANSCRIPT, mode="text_clips")
        assert cap["result"]["captions"] == 3
        # caption_effect mode on the clip
        cap2 = await step("captions_add", clip_id=clip_id, transcript=FAKE_TRANSCRIPT, mode="caption_effect")
        assert cap2["result"]["effect_id"]
        # srt_file mode
        cap3 = await step("captions_add", transcript=FAKE_TRANSCRIPT, mode="srt_file",
                          output_path=str(workdir / "caps.srt"))
        assert Path(cap3["result"]["srt_path"]).exists()
        srt_text = Path(cap3["result"]["srt_path"]).read_text()
        assert "Hello world" in srt_text and "-->" in srt_text

        # 3. beat_sync_cuts with explicit 120 BPM grid
        bs = await step("beat_sync_cuts", media_paths=[str(files["media"]), str(files["media2"])],
                        audio_path=str(files["click"]), bpm=120, offset_seconds=0)
        grid = bs["result"]["grid"]
        assert abs(grid["bpm"] - 120) < 0.5, grid
        assert grid["confidence"] == "explicit"
        ov = await step("timeline_overview")
        counts = dig(ov, "counts")
        assert counts and counts.get("clips", 0) >= 3, counts  # 1 + 2 beat-synced

        # 4. assemble_from_transcript: filler "um" + silence gap must be cut
        asm = await step("assemble_from_transcript", path=str(files["media"]),
                         transcript=FAKE_TRANSCRIPT, output_osp=str(workdir / "long.osp"))
        kept = asm["result"]["kept_ranges"]
        assert any(abs(r["start"] - 0.0) < 0.01 and abs(r["end"] - 1.0) < 0.01 for r in kept), kept
        assert any(abs(r["start"] - 3.0) < 0.01 for r in kept), kept
        assert not any(r["start"] < 1.5 and r["end"] > 1.0 for r in kept), kept  # no filler range
        assert Path(workdir / "long.osp").exists()

        # 5. short_form_assemble end-to-end (vertical + music + title + export)
        sf = await step("short_form_assemble",
                        media_paths=[str(files["media"]), str(files["media2"])],
                        output_path=str(workdir / "short.mp4"),
                        music_path=str(files["click"]), title="Composite smoke",
                        wait=True, wait_timeout=300)
        out = Path(sf["result"]["output"])
        assert out.exists() and out.stat().st_size > 0
        assert Path(sf["result"]["project_path"]).exists()
        dur = float(subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
            capture_output=True, text=True, check=True).stdout.strip())
        assert dur > 0.5, dur

        # 6. batch_export_projects on the saved .osp
        be = await step("batch_export_projects", project_paths=[str(workdir / "short.osp")],
                        output_dir=str(workdir / "batch"))
        assert be["result"]["ok_count"] == 1
        assert (workdir / "batch" / "short.mp4").exists()

        # 7. motion_overlay_import on the top layer
        mo = await step("motion_overlay_import", path=str(files["overlay"]))
        assert mo["result"]["clip"]

        # 8. motion_render without configured sidecar -> typed error
        err = await call_err(client, "motion_render", template="intro", output_path=str(workdir / "x.mp4"))
        assert "motion_dir_not_configured" in err, err

        await step("session_stop", discard=True)
    return done


@pytest.mark.integration
def test_composites(tmp_path):
    done = asyncio.run(run_composites(tmp_path))
    print(f"\nexercised composites: {', '.join(done)}")
    assert len(done) >= 12
