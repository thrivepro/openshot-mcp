"""Text tools: add/get/set/list/fonts/reset (Spec 03 §5)."""
from __future__ import annotations

from ..cli import build_args
from . import make_tool, ok

_STYLE_OPTS = [
    "place", "font", "size", "align", "width", "letter_spacing", "line_spacing",
    "color", "background", "background_padding", "background_corner",
    "stroke", "stroke_width", "border", "border_width",
]


def register(mcp, ctx) -> None:
    t = make_tool(mcp, ctx)

    def style_args(opts: dict) -> list[str]:
        args = []
        for key in _STYLE_OPTS:
            if key in opts:
                args += build_args({key: opts[key]})
        bold = opts.get("bold")
        if bold is True:
            args.append("--bold")
        elif bold is False:
            args.append("--no-bold")
        italic = opts.get("italic")
        if italic is True:
            args.append("--italic")
        elif italic is False:
            args.append("--no-italic")
        return args

    @t("text_add")
    async def text_add(
        text: str,
        layer: int,
        position: float = 0,
        duration: float | None = None,
        place: str | None = None,
        font: str | None = None,
        size: int | None = None,
        bold: bool | None = None,
        italic: bool | None = None,
        align: str | None = None,
        width: int | None = None,
        letter_spacing: float | None = None,
        line_spacing: float | None = None,
        color: str | None = None,
        background: str | None = None,
        background_padding: int | None = None,
        background_corner: int | None = None,
        stroke: str | None = None,
        stroke_width: float | None = None,
        border: str | None = None,
        border_width: float | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Create a text and place it as a clip (same text engine as the GUI Text tool).
        place: center|top|bottom|top-left|top-right|bottom-left|bottom-right|lower-third.
        Colors: #RRGGBB, #AARRGGBB, CSS name, or transparent. size is px at project resolution (8..1000).
        Font size/padding/box width/letter spacing are NOT keyframable — animate the clip's scale
        instead. Returns the clip ID."""
        sid = ctx.sessions.resolve(session_id)
        opts = dict(
            place=place, font=font, size=size, bold=bold, italic=italic, align=align, width=width,
            letter_spacing=letter_spacing, line_spacing=line_spacing, color=color, background=background,
            background_padding=background_padding, background_corner=background_corner,
            stroke=stroke, stroke_width=stroke_width, border=border, border_width=border_width,
        )
        args = ["text", "add"] + build_args(
            {"text": text, "layer": layer, "position": position, "duration": duration}
        ) + style_args(opts)
        cmd, result = await ctx.cli.run(args, session_id=sid)
        return ok("text_add", sid, cmd, result)

    @t("text_get")
    async def text_get(clip_id: str, session_id: str | None = None) -> dict:
        """Shared style, box size, clips using this text, and which styles a clip keyframes."""
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(["text", "get", clip_id], session_id=sid)
        return ok("text_get", sid, cmd, result)

    @t("text_set")
    async def text_set(
        clip_id: str,
        text: str | None = None,
        this_clip_only: bool = False,
        place: str | None = None,
        font: str | None = None,
        size: int | None = None,
        bold: bool | None = None,
        italic: bool | None = None,
        align: str | None = None,
        width: int | None = None,
        letter_spacing: float | None = None,
        line_spacing: float | None = None,
        color: str | None = None,
        background: str | None = None,
        background_padding: int | None = None,
        background_corner: int | None = None,
        stroke: str | None = None,
        stroke_width: float | None = None,
        border: str | None = None,
        border_width: float | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Change words/style of a text. By default the style is SHARED by every clip using this text
        (returns changed_clip_ids); this_clip_only=true gives this clip its own copy first."""
        sid = ctx.sessions.resolve(session_id)
        opts = dict(
            place=place, font=font, size=size, bold=bold, italic=italic, align=align, width=width,
            letter_spacing=letter_spacing, line_spacing=line_spacing, color=color, background=background,
            background_padding=background_padding, background_corner=background_corner,
            stroke=stroke, stroke_width=stroke_width, border=border, border_width=border_width,
        )
        args = ["text", "set", clip_id] + build_args({"text": text})
        if this_clip_only:
            args.append("--this-clip-only")
        args += style_args(opts)
        cmd, result = await ctx.cli.run(args, session_id=sid)
        return ok("text_set", sid, cmd, result)

    @t("text_list")
    async def text_list(search: str | None = None, session_id: str | None = None) -> dict:
        """List texts in Project Files (optionally filtered by search)."""
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(["text", "list"] + build_args({"search": search}), session_id=sid)
        return ok("text_list", sid, cmd, result)

    @t("text_fonts")
    async def text_fonts(
        search: str | None = None,
        limit: int | None = None,
        offset: int | None = None,
        session_id: str | None = None,
    ) -> dict:
        """List font families installed where the session runs."""
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(
            ["text", "fonts"] + build_args({"search": search, "limit": limit, "offset": offset}),
            session_id=sid,
        )
        return ok("text_fonts", sid, cmd, result)

    @t("text_reset")
    async def text_reset(
        clip_id: str, keyframes_only: bool = False, session_id: str | None = None
    ) -> dict:
        """Return a text clip to the default style (keeps its words); keyframes_only=true only removes
        the clip's own text_* keyframes."""
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(
            ["text", "reset", clip_id] + (["--keyframes-only"] if keyframes_only else []),
            session_id=sid,
        )
        return ok("text_reset", sid, cmd, result)
