"""Lifecycle & server tools: server_info, session_* (Spec 01, Spec 02)."""
from __future__ import annotations

import asyncio
import json
import os
import platform
import re
from importlib import metadata as importlib_metadata
from pathlib import Path
from typing import Any

from ..errors import ToolError
from . import make_tool, ok


def register(mcp, ctx) -> None:
    t = make_tool(mcp, ctx)

    @t("server_info")
    async def server_info() -> dict:
        """Server self-check: CLI reachable, detected vs pinned versions (versions.lock),
        reachable sessions, current session, export capabilities and effect catalog summary.
        Call this once at the start of an agent session."""
        runner = ctx.cli
        sessions: Any = []
        cli_alive = False
        try:
            _, sessions = await runner.run(["session", "list"])
            cli_alive = True
        except ToolError:
            sessions = []
        versions = await _probe_versions()
        lock = _load_lock(ctx.config.versions_lock)
        version_match = _compare(versions, lock)
        caps_available = False
        effect_count = None
        try:
            _, caps = await runner.run(["export", "capabilities"])
            caps_available = isinstance(caps, dict)
        except ToolError:
            pass
        try:
            _, eff = await runner.run(["effects", "list"])
            items = eff if isinstance(eff, list) else eff.get("items", []) if isinstance(eff, dict) else []
            effect_count = len(items) if isinstance(items, list) else None
        except ToolError:
            pass
        return {
            "ok": True,
            "tool": "server_info",
            "cli_alive": cli_alive,
            "cli": ctx.config.cli,
            "versions": versions,
            "versions_lock": lock,
            "version_match": version_match,
            "reachable_sessions": sessions,
            "current_session_id": ctx.sessions.current,
            "export_capabilities_available": caps_available,
            "effect_count": effect_count,
        }

    @t("session_start")
    async def session_start(project: str | None = None) -> dict:
        """Start a new headless OpenShot session and make it current.
        Optionally open an existing .osp project at startup. Returns session_id, mode, revision."""
        result = await ctx.sessions.start(project)
        return ok("session_start", ctx.sessions.current, ["session", "start"], result)

    @t("session_list")
    async def session_list() -> dict:
        """List reachable GUI and headless sessions."""
        cmd, result = await ctx.cli.run(["session", "list"])
        return ok("session_list", None, cmd, result)

    @t("session_adopt")
    async def session_adopt(session_id: str) -> dict:
        """Make an existing session (from session_list — e.g. a running GUI editor) the current one."""
        result = await ctx.sessions.adopt(session_id)
        return ok("session_adopt", session_id, ["session", "status"], result)

    @t("session_status")
    async def session_status(session_id: str | None = None) -> dict:
        """Current session's mode, project, revision, dirty flag, undo/redo availability."""
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(["session", "status"], session_id=sid)
        return ok("session_status", sid, cmd, result)

    @t("session_stop")
    async def session_stop(session_id: str | None = None, discard: bool = False) -> dict:
        """Stop a headless session. Refuses unsaved edits/active exports unless discard=true."""
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(
            ["session", "stop"] + (["--discard"] if discard else []), session_id=sid
        )
        if ctx.sessions.current == sid:
            ctx.sessions.current = None
        return ok("session_stop", sid, cmd, result)

    @t("session_show")
    async def session_show(session_id: str | None = None) -> dict:
        """Open/raise the session's desktop editor window with the live project and undo history
        (the human-review hand-off). Requires a display; headless servers should project_save instead."""
        if not os.environ.get("DISPLAY"):
            raise ToolError(
                "no_display",
                "session_show needs a desktop display; this server runs headless (QT_QPA_PLATFORM=offscreen).",
            )
        sid = ctx.sessions.resolve(session_id)
        cmd, result = await ctx.cli.run(["session", "show"], session_id=sid)
        return ok("session_show", sid, cmd, result)


# -- version probing ------------------------------------------------------


async def _probe(cmd: list[str], env: dict | None = None, timeout: float = 15) -> str | None:
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, env=env
        )
        out, _ = await asyncio.wait_for(proc.communicate(), timeout)
        text = out.decode(errors="replace").strip()
        return text or None
    except Exception:
        return None


async def _probe_versions() -> dict[str, str]:
    v: dict[str, str] = {}
    qt = await _probe(["openshot-qt", "--version"])
    if qt:
        v["openshot_qt"] = qt.splitlines()[0].strip()
    ff = await _probe(["ffmpeg", "-version"])
    if ff:
        m = re.search(r"version\s+([0-9][^\s]*)", ff)
        v["ffmpeg"] = m.group(1).split("-")[0] if m else ff.splitlines()[0]
    env = os.environ.copy()
    env["PYTHONPATH"] = "/usr/lib/python3/dist-packages" + (
        os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else ""
    )
    py = "/usr/bin/python3" if Path("/usr/bin/python3").exists() else "python3"
    lo = await _probe([py, "-c", "import openshot; print(openshot.OPENSHOT_VERSION_FULL)"], env=env)
    if lo and "Traceback" not in lo:
        v["libopenshot"] = lo.strip().splitlines()[-1].strip("\",'() ")
    if "libopenshot" not in v:
        dp = await _probe(["dpkg-query", "-W", "-f=${Version}", "libopenshot33"])
        if dp:
            v["libopenshot"] = dp.split("+")[0]
    v["python"] = platform.python_version()
    try:
        v["fastmcp"] = importlib_metadata.version("fastmcp")
    except Exception:
        pass
    return v


def _load_lock(path: Path) -> dict:
    try:
        return json.loads(path.read_text())
    except Exception:
        return {}


def _norm(version: str | None) -> str | None:
    if not version:
        return None
    m = re.match(r"[vV]?(\d+(?:\.\d+)*)", str(version))
    return m.group(1) if m else None


def _compare(versions: dict[str, str], lock: dict) -> dict:
    checks = []
    match = True
    for key, locked in lock.items():
        if key == "comment":
            continue
        lock_n = _norm(locked)
        if lock_n is None:
            continue
        live_parts = (_norm(versions.get(key)) or "").split(".")
        lock_parts = lock_n.split(".")
        same = live_parts[: len(lock_parts)] == lock_parts
        checks.append(
            {"component": key, "locked": locked, "detected": versions.get(key), "match": same}
        )
        if not same:
            match = False
    return {
        "match": match,
        "checks": checks,
        "note": "Local install may be a daily build and the CLI contract is experimental: mismatches are warnings, not failures. Unexpected JSON shapes raise contract_drift.",
    }
