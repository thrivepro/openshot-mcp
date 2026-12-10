"""Speech-to-text via faster-whisper (lazy import) + SRT/JSON output (Spec 05 §1)."""
from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path

from ..errors import ToolError


def _whisper_model_cls():
    try:
        from faster_whisper import WhisperModel

        return WhisperModel
    except ImportError:
        raise ToolError(
            "dependency_missing",
            "faster-whisper is not installed",
            hint="pip install 'openshot-mcp[composites]'",
        )


def transcribe_sync(
    path: str | Path,
    model: str,
    language: str | None = None,
    word_timestamps: bool = True,
) -> dict:
    WhisperModel = _whisper_model_cls()
    m = WhisperModel(model, device="cpu", compute_type="int8")
    segments, info = m.transcribe(str(path), language=language, word_timestamps=word_timestamps, beam_size=1)
    out = []
    for s in segments:
        out.append(
            {
                "start": float(s.start),
                "end": float(s.end),
                "text": s.text.strip(),
                "words": (
                    [{"start": float(w.start), "end": float(w.end), "word": w.word} for w in (s.words or [])]
                    if word_timestamps
                    else None
                ),
            }
        )
    return {
        "model": model,
        "language": info.language,
        "language_probability": float(info.language_probability),
        "duration": float(info.duration),
        "segments": out,
    }


async def transcribe(
    path: str | Path, model: str, language: str | None = None, word_timestamps: bool = True
) -> dict:
    return await asyncio.to_thread(transcribe_sync, path, model, language, word_timestamps)


def _srt_ts(t: float) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def to_srt(segments: list[dict]) -> str:
    lines = []
    for i, s in enumerate(segments, 1):
        text = (s.get("text") or "").strip()
        if not text:
            continue
        lines.append(f"{i}\n{_srt_ts(s['start'])} --> {_srt_ts(s['end'])}\n{text}\n")
    return "\n".join(lines)


_SRT_RE = re.compile(
    r"(\d+)\s*\n(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*\n(.*?)(?=\n\n|\Z)",
    re.S,
)


def parse_srt(path: str | Path) -> list[dict]:
    text = Path(path).read_text()
    segs = []
    for m in _SRT_RE.finditer(text):
        start = int(m.group(2)) * 3600 + int(m.group(3)) * 60 + int(m.group(4)) + int(m.group(5)) / 1000
        end = int(m.group(6)) * 3600 + int(m.group(7)) * 60 + int(m.group(8)) + int(m.group(9)) / 1000
        segs.append({"start": start, "end": end, "text": " ".join(m.group(10).split()), "words": None})
    return segs


def write_transcript_files(segments: list[dict], out_dir: Path, base: str) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    srt_path = out_dir / f"{base}.srt"
    json_path = out_dir / f"{base}.transcript.json"
    for p in (srt_path, json_path):
        if p.exists():
            raise ToolError("output_exists", f"Transcript output already exists: {p}", hint="Choose a new base name or output dir.")
    srt_path.write_text(to_srt(segments))
    json_path.write_text(json.dumps({"segments": segments}, indent=2))
    return {"srt_path": str(srt_path), "json_path": str(json_path)}
