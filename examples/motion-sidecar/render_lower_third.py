#!/usr/bin/env python3
"""Example sidecar renderer for openshot-mcp's `motion_render` tool.

Renders a branded lower-third animation with Pillow (frame by frame) and encodes it with
ffmpeg. Output .webm keeps alpha (yuva420p/vp9) so it overlays cleanly in OpenShot;
.mp4 drops alpha (no alpha in h264/yuv420p).

Invoked only through templates.json (allowlist) — never directly with arbitrary args:

    python3 render_lower_third.py {output} {props_file}

props_file JSON: {"text": "...", "seconds": 2.0, "fps": 30, "width": 1080, "height": 1920,
                  "color": "#ffffff", "accent": "#e63946"}
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]


def _hex_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def main() -> None:
    output = Path(sys.argv[1])
    props = json.loads(Path(sys.argv[2]).read_text())
    text = props.get("text", "Lower third")
    seconds = float(props.get("seconds", 2.0))
    fps = int(props.get("fps", 30))
    width = int(props.get("width", 1080))
    height = int(props.get("height", 1920))
    color = _hex_rgb(props.get("color", "#ffffff"))
    accent = _hex_rgb(props.get("accent", "#e63946"))

    font = None
    for cand in FONT_CANDIDATES:
        if Path(cand).exists():
            font = ImageFont.truetype(cand, int(height * 0.055))
            break
    if font is None:
        font = ImageFont.load_default()

    frames = max(int(seconds * fps), 1)
    bar_h = int(height * 0.12)
    y0 = int(height * 0.78)
    tmp = Path(tempfile.mkdtemp(prefix="lower-third-"))
    for i in range(frames):
        p = i / max(frames - 1, 1)
        slide = int((1 - min(p * 4, 1.0)) * width * 0.3)  # slide-in over first 25%
        alpha = int(255 * min(p * 6, 1.0) * (1.0 - max(p - 0.9, 0.0) * 10))  # fade in/out
        img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rectangle([0, y0, width, y0 + bar_h], fill=(0, 0, 0, int(alpha * 0.6)))
        d.rectangle([0, y0, max(int(width * 0.06), 1), y0 + bar_h], fill=accent + (alpha,))
        d.text((int(width * 0.08) + slide, y0 + bar_h // 2), text, font=font,
               fill=color + (alpha,), anchor="lm")
        img.save(tmp / f"f{i:05d}.png")

    if output.suffix == ".webm":
        codec = ["-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p"]
    else:
        codec = ["-c:v", "libx264", "-pix_fmt", "yuv420p"]
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", str(tmp / "f%05d.png"),
         *codec, str(output)],
        check=True,
    )
    print(f"rendered {frames} frames -> {output}", file=sys.stderr)


if __name__ == "__main__":
    main()
