"""Long-form assembly: turn a transcript into kept source ranges (cut list) — Spec 05 §5."""
from __future__ import annotations

import re

FILLER_WORDS = {
    "um", "umm", "uh", "uhm", "erm", "ah", "ahh", "hmm", "hm", "like", "you know", "i mean",
    "so", "well", "yeah", "okay", "ok", "right", "actually", "basically", "literally", "anyway",
}
_FILLER_RE = re.compile(r"^[\W_]*(" + "|".join(re.escape(w) for w in sorted(FILLER_WORDS, key=len, reverse=True)) + r")[\W_]*$", re.I)


def _is_filler(word: str) -> bool:
    return bool(_FILLER_RE.match(word.strip()))


def cut_ranges(
    segments: list[dict],
    *,
    remove_fillers: bool = True,
    remove_silences: bool = True,
    silence_threshold_s: float = 0.6,
    min_clip_s: float = 0.4,
) -> list[dict]:
    """Return kept source ranges [{start, end}] after dropping filler words and splitting at
    silence gaps longer than silence_threshold_s. Word-level timestamps are used when present;
    otherwise segment-level timing is used (silence removal only between segments)."""
    words = [w for s in segments for w in (s.get("words") or [])]
    if not words:
        # segment-level fallback
        ranges: list[dict] = []
        for s in segments:
            if not (s.get("text") or "").strip():
                continue
            if remove_silences and ranges and s["start"] - ranges[-1]["end"] > silence_threshold_s:
                pass  # gap: just don't extend; ranges stay separate clips
            ranges.append({"start": float(s["start"]), "end": float(s["end"])})
        return [r for r in ranges if r["end"] - r["start"] >= min_clip_s]

    kept = [w for w in words if not (remove_fillers and _is_filler(w["word"]))]
    ranges = []
    cur: dict | None = None
    prev_end: float | None = None
    for w in kept:
        if remove_silences and prev_end is not None and w["start"] - prev_end > silence_threshold_s:
            if cur and cur["end"] - cur["start"] >= min_clip_s:
                ranges.append(cur)
            cur = None
        if cur is None:
            cur = {"start": float(w["start"]), "end": float(w["end"])}
        else:
            cur["end"] = max(cur["end"], float(w["end"]))
        prev_end = float(w["end"])
    if cur and cur["end"] - cur["start"] >= min_clip_s:
        ranges.append(cur)
    return ranges


def wrap_text(text: str, max_chars_per_line: int = 42, max_lines: int = 2) -> str:
    """Simple word wrap for caption text."""
    words = text.split()
    if not words:
        return text
    lines: list[str] = []
    cur = ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > max_chars_per_line:
            lines.append(cur)
            cur = w
            if len(lines) == max_lines - 1:
                break
        else:
            cur = f"{cur} {w}".strip()
    if cur and len(lines) < max_lines:
        lines.append(cur)
    elif cur:
        lines[-1] = (lines[-1] + " " + cur).strip()
    return "\n".join(lines)
