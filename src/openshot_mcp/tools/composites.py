"""Composite workflow tools (Spec 05): transcribe, captions_add, beat_sync_cuts,
short_form_assemble, assemble_from_transcript, batch_export_projects, motion_overlay_import,
motion_render. These orchestrate the core tools + companion libs (faster-whisper, librosa,
ffmpeg, optional sidecar)."""
from __future__ import annotations

import asyncio
import os
from pathlib import Path

from ..cli import build_args
from ..composites import assembly, beatgrid, motion, whisper
from ..errors import ToolError
from ..paths import require_existing, require_fresh, resolve_path
from . import dig, make_tool, ok


def register(mcp, ctx) -> None:
    t = make_tool(mcp, ctx)

    # -- helpers -----------------------------------------------------------

    async def resolve_media_path(path: str | None, file_id: str | None, session_id: str | None) -> str:
        if file_id:
            sid = ctx.sessions.resolve(session_id)
            _, res = await ctx.cli.run(["file", "get", file_id], session_id=sid)
            p = dig(res, "path") or dig(res, "file_path")
            if not p:
                raise ToolError("cli_error", f"file_get {file_id} returned no path", cli_error={"result": res})
            return str(p)
        if path:
            return str(require_existing(ctx.config, path, "media"))
        raise ToolError("invalid_params", "Provide path= or file_id=")

    async def project_state(session_id: str | None):
        sid = ctx.sessions.resolve(session_id)
        _, res = await ctx.cli.run(["project", "get"], session_id=sid)
        layers = dig(res, "layers") or []
        fps = dig(res, "fps") or {"num": 30, "den": 1}
        return sid, layers, fps

    async def top_layer(session_id: str | None) -> int:
        _, layers, _ = await project_state(session_id)
        return max(int(l["number"]) for l in layers)

    async def run(args: list[str], sid: str, **kw):
        return await ctx.cli.run(args, session_id=sid, **kw)

    async def apply_batch(sid: str, edits: list, dry_run: bool = False, expect_revision: int | None = None):
        tmp = ctx.cli.temp_json(edits)
        try:
            args = ["edit", "apply", "--json", f"@{tmp}"] + build_args(
                {"dry_run": dry_run, "expect_revision": expect_revision}
            )
            return await run(args, sid)
        finally:
            os.unlink(tmp)

    async def file_table(sid: str) -> dict[str, dict]:
        """Map resolved absolute media path -> {id, duration} from file list
        (file list result shape: {"result": {"data": [{id, name, path, duration, ...}]}})."""
        _, flist = await run(["file", "list"], sid)
        items = flist if isinstance(flist, list) else (dig(flist, "data") or dig(flist, "items") or dig(flist, "files") or [])
        out: dict[str, dict] = {}
        for it in items:
            if not isinstance(it, dict):
                continue
            fid = it.get("id")
            p = it.get("path") or it.get("file_path")
            if fid and p:
                out[str(Path(p).resolve())] = {"id": fid, "duration": float(it.get("duration") or 0)}
        return out

    async def file_duration(fid: str, sid: str) -> float:
        _, res = await run(["file", "get", fid], sid)
        d = dig(res, "duration")
        return float(d) if d else 0.0

    # -- 1. transcribe -------------------------------------------------------

    @t("transcribe")
    async def transcribe(
        path: str | None = None,
        file_id: str | None = None,
        model: str | None = None,
        language: str | None = None,
        word_timestamps: bool = True,
        output_dir: str | None = None,
        base_name: str | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Speech-to-text with faster-whisper (CPU). Returns segments with word-level timings
        (used by captions_add and assemble_from_transcript). Optionally writes <base>.srt and
        <base>.transcript.json into output_dir (fresh names). ffmpeg here has no whisper filter,
        hence faster-whisper. Requires the 'composites' extra."""
        sid = ctx.sessions.resolve(session_id) if (session_id or file_id) else None
        media = await resolve_media_path(path, file_id, session_id)
        model = model or ctx.config.whisper_model
        result = await whisper.transcribe(media, model, language, word_timestamps)
        files = {}
        if output_dir:
            out = resolve_path(ctx.config, output_dir)
            base = base_name or Path(media).stem
            files = await asyncio.to_thread(whisper.write_transcript_files, result["segments"], out, base)
        return ok("transcribe", sid, ["faster-whisper", model], {**result, "files": files})

    # -- 2. captions_add -----------------------------------------------------

    @t("captions_add")
    async def captions_add(
        path: str | None = None,
        file_id: str | None = None,
        clip_id: str | None = None,
        transcript: list | None = None,
        srt_path: str | None = None,
        mode: str = "text_clips",
        layer: int | None = None,
        place: str = "lower-third",
        font: str | None = None,
        size: int | None = None,
        color: str = "#ffffff",
        background: str = "#80000000",
        max_chars_per_line: int = 42,
        max_lines: int = 2,
        output_path: str | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Add captions to a video. mode: text_clips (default; one styled text clip per caption
        segment on a top layer, applied as one atomic edit_apply batch), caption_effect (native
        OpenShot Caption effect with SRT in caption_text; needs clip_id), or srt_file (writes SRT
        to output_path only; burn in at export with ffmpeg subtitles filter). transcript: pass
        segments from transcribe, or srt_path to parse, or omit to transcribe path/file_id first."""
        sid, _, _ = await project_state(session_id)
        media = await resolve_media_path(path, file_id, sid) if (path or file_id) else None
        if transcript is not None:
            segments = transcript
        elif srt_path:
            segments = whisper.parse_srt(require_existing(ctx.config, srt_path, "srt"))
        elif media:
            segments = (await whisper.transcribe(media, ctx.config.whisper_model))["segments"]
        else:
            raise ToolError("invalid_params", "Provide transcript=, srt_path=, or path=/file_id= to transcribe")
        segments = [s for s in segments if (s.get("text") or "").strip()]
        if not segments:
            raise ToolError("invalid_params", "Transcript has no non-empty segments")

        if mode == "srt_file":
            if not output_path:
                raise ToolError("invalid_params", "srt_file mode requires output_path=")
            out = require_fresh(ctx.config, output_path)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(whisper.to_srt(segments))
            return ok("captions_add", sid, ["write-srt"], {"mode": mode, "srt_path": str(out), "captions": len(segments)})

        if mode == "caption_effect":
            if not clip_id:
                _, clips = await run(["clip", "list"], sid)
                clip_id = dig(clips, "id")
                if not clip_id:
                    raise ToolError("invalid_params", "caption_effect mode needs clip_id= (no clips found)")
            srt = whisper.to_srt(segments)
            _, add = await run(["effects", "add", clip_id, "caption"], sid)
            eff_id = dig(add, "id")
            values: dict = {"caption_text": srt}
            if font:
                values["caption_font"] = font
            if size:
                values["font_size"] = size
            tmp = ctx.cli.temp_json(values)
            try:
                _, setres = await run(["effects", "set", eff_id, "--json", f"@{tmp}"], sid)
            finally:
                os.unlink(tmp)
            return ok("captions_add", sid, ["effects", "add", "caption"], {
                "mode": mode, "clip_id": clip_id, "effect_id": eff_id, "captions": len(segments), "result": setres,
            })

        if mode != "text_clips":
            raise ToolError("invalid_params", f"mode must be text_clips|caption_effect|srt_file; got {mode!r}")

        layer = layer if layer is not None else await top_layer(sid)
        edits = []
        for i, s in enumerate(segments):
            text = assembly.wrap_text(s["text"], max_chars_per_line, max_lines)
            params = {
                "text": text,
                "layer": layer,
                "position": round(float(s["start"]), 3),
                "duration": round(max(0.5, float(s["end"]) - float(s["start"])), 3),
                "place": place,
                "color": color,
                "background": background,
            }
            if font:
                params["font_family"] = font
            if size:
                params["font_size"] = size
            edits.append({"method": "text.add", "as": f"cap{i}", "params": params})
        _, applied = await apply_batch(sid, edits)
        return ok("captions_add", sid, ["edit", "apply", f"{len(edits)} text.add"], {
            "mode": mode, "layer": layer, "captions": len(segments), "result": applied,
        })

    # -- 3. beat_sync_cuts ---------------------------------------------------

    @t("beat_sync_cuts")
    async def beat_sync_cuts(
        media_paths: list[str] | None = None,
        file_ids: list[str] | None = None,
        audio_path: str | None = None,
        audio_file_id: str | None = None,
        layer: int | None = None,
        bpm: float | None = None,
        offset_seconds: float | None = None,
        snap: str = "beat",
        dry_run: bool = False,
        expect_revision: int | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Place clips on the beat grid of an audio track (librosa tempo/phase detection refined by
        onset-strength grid search; frame-quantized to project FPS). Each clip starts on the next
        beat/bar line and is trimmed to the following line. media_paths are imported inside the
        same batch (file_ids may reference already-imported files). Returns the detected grid
        (bpm/offset/confidence/sections) + the edit_apply batch result."""
        sid, layers, fps = await project_state(session_id)
        audio = await resolve_media_path(audio_path, audio_file_id, sid)
        if not (media_paths or file_ids):
            raise ToolError("invalid_params", "Provide media_paths=[...] or file_ids=[...]")
        grid = await asyncio.to_thread(beatgrid.analyze_media, audio, fps, bpm, offset_seconds)
        layer = layer if layer is not None else min(int(l["number"]) for l in layers)

        edits = []
        sources: list[str | dict] = list(file_ids or [])
        for i, p in enumerate(media_paths or []):
            edits.append({"method": "file.import", "as": f"m{i}",
                          "params": {"path": str(require_existing(ctx.config, p, "media"))}})
            sources.append({"$ref": f"m{i}.id"})

        cursor = 0.0
        for i, src in enumerate(sources):
            pos = grid.next_line_after(cursor, snap)
            nxt = grid.next_line_after(pos + 1e-6, snap)
            gap = max(nxt - pos, grid.frame_to_s(1))
            edits.append({
                "method": "clip.add", "as": f"c{i}",
                "params": {"file_id": src, "layer": layer, "position": round(pos, 3), "end": round(gap, 3)},
            })
            cursor = pos + gap
        _, applied = await apply_batch(sid, edits, dry_run=dry_run, expect_revision=expect_revision)
        return ok("beat_sync_cuts", sid, ["librosa", "beat_track"], {
            "grid": grid.as_dict(), "snap": snap, "dry_run": dry_run, "result": applied,
        })

    # -- 4. short_form_assemble ----------------------------------------------

    @t("short_form_assemble")
    async def short_form_assemble(
        media_paths: list[str],
        output_path: str,
        music_path: str | None = None,
        vertical: bool = True,
        title: str | None = None,
        captions: bool = False,
        preset: str | None = None,
        profile: str | None = None,
        export_video: bool = True,
        wait: bool = True,
        wait_timeout: int = 600,
        session_id: str | None = None,
    ) -> dict:
        """One-call short-form pipeline: set profile (default vertical 1080x1920p30), import media,
        place clips sequentially (beat-synced when music_path is given), add title text, optionally
        add captions (transcribes the first media path), save <output>.osp beside the video, then
        export_validate + export_start. Returns a step trace, project_path, output and job."""
        sid, layers, fps = await project_state(session_id)
        profile = profile or ("builtin:01080x1920p0030_09-16" if vertical else "builtin:01920x1080p0030_16-09")
        preset = preset or ("builtin:tiktok" if vertical else "builtin:format_mp4_x264")
        out_mp4 = require_fresh(ctx.config, output_path)
        out_osp = out_mp4.with_suffix(".osp")
        if out_osp.exists():
            raise ToolError("output_exists", f"Project path already exists: {out_osp}")
        trace = []

        await run(["project", "profile", "set", profile], sid)
        trace.append(f"profile={profile}")
        video_layer = layers[1]["number"] if len(layers) > 1 else layers[0]["number"]
        audio_layer = layers[0]["number"]
        top = max(int(l["number"]) for l in layers)

        import_edits = [{"method": "file.import", "as": f"m{i}",
                         "params": {"path": str(require_existing(ctx.config, p, "media"))}}
                        for i, p in enumerate(media_paths)]
        if music_path:
            import_edits.append({"method": "file.import", "as": "music",
                                 "params": {"path": str(require_existing(ctx.config, music_path, "media"))}})
        await apply_batch(sid, import_edits)
        trace.append(f"imported {len(media_paths)} media" + (" + music" if music_path else ""))

        table = await file_table(sid)
        grid = None
        if music_path:
            grid = await asyncio.to_thread(beatgrid.analyze_media, music_path, fps)

        place_edits = []
        cursor = 0.0
        for i, p in enumerate(media_paths):
            entry = table.get(str(Path(p).expanduser().resolve()))
            if not entry:
                raise ToolError("cli_error", f"imported file not found in file list: {p}")
            fid, dur = entry["id"], entry["duration"] or 10.0
            pos = grid.next_line_after(cursor, "beat") if grid else round(cursor, 3)
            nxt = grid.next_line_after(pos + 1e-6, "beat") if grid else pos + dur
            min_frame = float(fps["den"]) / float(fps["num"])
            clip_dur = min(dur, max(nxt - pos, min_frame))
            place_edits.append({"method": "clip.add", "as": f"c{i}", "params": {
                "file_id": fid, "layer": video_layer, "position": round(pos, 3), "end": round(clip_dur, 3)}})
            cursor = pos + clip_dur
        if music_path:
            mentry = table.get(str(Path(music_path).expanduser().resolve()))
            place_edits.append({"method": "clip.add", "params": {
                "file_id": mentry["id"] if mentry else None, "layer": audio_layer, "position": 0, "volume": 0.8}})
        await apply_batch(sid, place_edits)
        trace.append(f"placed {len(media_paths)} clips (beat_sync={bool(grid)})")

        if title:
            await run(["text", "add", "--text", title, "--layer", str(top), "--position", "0",
                       "--duration", "2.5", "--place", "lower-third", "--size", "88", "--color", "#ffffff"], sid)
            trace.append("title added")

        if captions:
            await captions_add(path=media_paths[0], mode="text_clips", session_id=sid)
            trace.append("captions added (transcribe + text clips)")

        await run(["project", "save", str(out_osp)], sid)
        trace.append(f"saved {out_osp.name}")

        job = None
        if export_video:
            await run(["export", "validate", str(out_mp4), "--preset", preset, "--profile", profile], sid)
            args = ["export", "start", str(out_mp4), "--preset", preset, "--profile", profile]
            if wait:
                args += ["--wait", "--wait-timeout", str(wait_timeout)]
            _, job = await run(args, sid, timeout=(wait_timeout + 30) if wait else None)
            trace.append(f"exported {out_mp4.name}")
        return ok("short_form_assemble", sid, ["composite"], {
            "trace": trace, "profile": profile, "preset": preset,
            "project_path": str(out_osp), "output": str(out_mp4), "job": job,
            "beat_grid": grid.as_dict() if grid else None,
        })

    # -- 5. assemble_from_transcript ------------------------------------------

    @t("assemble_from_transcript")
    async def assemble_from_transcript(
        path: str | None = None,
        file_id: str | None = None,
        transcript: list | None = None,
        srt_path: str | None = None,
        remove_fillers: bool = True,
        remove_silences: bool = True,
        silence_threshold_s: float = 0.6,
        min_clip_s: float = 0.4,
        chapter_every_seconds: float | None = None,
        output_osp: str | None = None,
        layer: int | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Long-form assembly: transcribe (or use given transcript/srt), drop filler words and long
        silences, then place the kept source ranges back-to-back as one atomic batch (one undo
        step). Optionally add chapter title text clips every chapter_every_seconds and save the
        .osp to output_osp."""
        sid, layers, _, = await project_state(session_id)
        media = await resolve_media_path(path, file_id, sid)
        if transcript is not None:
            segments = transcript
        elif srt_path:
            segments = whisper.parse_srt(require_existing(ctx.config, srt_path, "srt"))
        else:
            segments = (await whisper.transcribe(media, ctx.config.whisper_model))["segments"]
        ranges = assembly.cut_ranges(
            segments, remove_fillers=remove_fillers, remove_silences=remove_silences,
            silence_threshold_s=silence_threshold_s, min_clip_s=min_clip_s,
        )
        if not ranges:
            raise ToolError("invalid_params", "Cut list is empty — transcript produced no kept ranges")
        layer = layer if layer is not None else layers[0]["number"]
        top = max(int(l["number"]) for l in layers)

        edits = [{"method": "file.import", "as": "src", "params": {"path": media}}]
        cursor = 0.0
        for i, r in enumerate(ranges):
            edits.append({
                "method": "clip.add", "as": f"cut{i}",
                "params": {"file_id": {"$ref": "src.id"}, "layer": layer,
                           "position": round(cursor, 3), "start": round(r["start"], 3), "end": round(r["end"], 3)},
            })
            cursor += r["end"] - r["start"]
        total = cursor
        if chapter_every_seconds and chapter_every_seconds > 0:
            for c in range(1, int(total // chapter_every_seconds) + 1):
                edits.append({"method": "text.add", "params": {
                    "text": f"Chapter {c}", "layer": top,
                    "position": round(c * chapter_every_seconds, 3), "duration": 2.0,
                    "place": "center", "font_size": 72}})
        _, applied = await apply_batch(sid, edits)
        if output_osp:
            p = resolve_path(ctx.config, output_osp)
            if p.exists():
                raise ToolError("output_exists", f"Project file already exists: {p}")
            await run(["project", "save", str(p)], sid)
        return ok("assemble_from_transcript", sid, ["edit", "apply", f"{len(ranges)} cuts"], {
            "source": media, "kept_ranges": ranges, "removed_ranges": _removed(ranges, segments),
            "total_duration_s": round(total, 3), "result": applied,
            "project_path": str(output_osp) if output_osp else None,
        })

    def _removed(ranges, segments):
        if not segments:
            return []
        end = max(float(s["end"]) for s in segments)
        removed = []
        cur = 0.0
        for r in sorted(ranges, key=lambda r: r["start"]):
            if r["start"] - cur > 1e-6:
                removed.append({"start": round(cur, 3), "end": round(r["start"], 3)})
            cur = r["end"]
        if end - cur > 1e-6:
            removed.append({"start": round(cur, 3), "end": round(end, 3)})
        return removed

    # -- 6. batch_export_projects ----------------------------------------------

    @t("batch_export_projects")
    async def batch_export_projects(
        project_paths: list[str],
        output_dir: str | None = None,
        profile: str | None = None,
        preset: str | None = None,
        quality: str | None = None,
        wait: bool = True,
        wait_timeout: int = 86400,
        on_error: str = "stop",
        session_id: str | None = None,
    ) -> dict:
        """Batch-render saved .osp projects to MP4 in one session: for each project, check the
        output is a fresh path, project_open it, export_start (wait). on_error: stop (default) |
        continue. Existing outputs are never overwritten."""
        sid = ctx.sessions.resolve(session_id)
        results = []
        out_base = resolve_path(ctx.config, output_dir) if output_dir else None
        if out_base:
            out_base.mkdir(parents=True, exist_ok=True)
        for p in project_paths:
            proj = require_existing(ctx.config, p, "project")
            out = (out_base / f"{proj.stem}.mp4") if out_base else proj.with_suffix(".mp4")
            try:
                require_fresh(ctx.config, str(out))
                await run(["project", "open", str(proj)], sid)
                args = ["export", "start", str(out)] + build_args({"profile": profile, "preset": preset, "quality": quality})
                if wait:
                    args += ["--wait", "--wait-timeout", str(wait_timeout)]
                _, job = await run(args, sid, timeout=(wait_timeout + 30) if wait else None)
                results.append({"project": str(proj), "output": str(out), "ok": True, "job": job})
            except ToolError as e:
                results.append({"project": str(proj), "output": str(out), "ok": False, "error": e.envelope()["error"]})
                if on_error == "stop":
                    raise
        return ok("batch_export_projects", sid, ["batch"], {
            "results": results, "ok_count": sum(1 for r in results if r["ok"]),
        })

    # -- 7/8. motion graphics ----------------------------------------------------

    @t("motion_overlay_import")
    async def motion_overlay_import(
        path: str,
        layer: int | None = None,
        position: float = 0,
        start: float | None = None,
        end: float | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Import a rendered motion-graphics asset (MP4 with alpha / PNG-sequence video / image)
        and place it as a clip, defaulting to the TOP layer so it overlays the timeline. Render
        the asset code-first (Remotion/HyperFrames/Revideo/Pillow frames) and feed it here."""
        sid = ctx.sessions.resolve(session_id)
        p = require_existing(ctx.config, path, "overlay")
        layer = layer if layer is not None else await top_layer(sid)
        _, imp = await run(["file", "import", str(p)], sid)
        fid = dig(imp, "id") or dig(imp, "file_id")
        args = ["clip", "add", fid, "--layer", str(layer)] + build_args({"position": position, "start": start, "end": end})
        _, clip = await run(args, sid)
        return ok("motion_overlay_import", sid, ["file.import", "+", "clip.add"], {"file_id": fid, "clip": clip})

    @t("motion_render")
    async def motion_render(
        template: str,
        output_path: str,
        params: dict | None = None,
        timeout: float = 600,
    ) -> dict:
        """Render a code-first motion graphic via the configured sidecar project
        (OPENSHOT_MCP_MOTION_DIR with a templates.json allowlist; e.g. a Remotion project rendered
        headless with `npx remotion render`). The MCP runs only allowlisted argv, never arbitrary
        shell. Without OPENSHOT_MCP_MOTION_DIR, render externally and use motion_overlay_import."""
        if not ctx.config.motion_dir:
            raise ToolError(
                "motion_dir_not_configured",
                "OPENSHOT_MCP_MOTION_DIR is not set",
                hint="Render with your sidecar (e.g. npx remotion render) and import the result with motion_overlay_import, or set OPENSHOT_MCP_MOTION_DIR to a project containing templates.json.",
            )
        out = require_fresh(ctx.config, output_path)
        await asyncio.to_thread(motion.render_sidecar, ctx.config.motion_dir, template, params or {}, out, timeout)
        return ok("motion_render", None, ["sidecar", template], {"template": template, "output": str(out), "bytes": out.stat().st_size})
