"""Session lifecycle management (Spec 02 §1)."""
from __future__ import annotations

from typing import Any

from .cli import CliRunner
from .config import Config
from .errors import ToolError


class SessionManager:
    def __init__(self, runner: CliRunner, cfg: Config):
        self.runner = runner
        self.cfg = cfg
        self.current: str | None = None

    def resolve(self, session_id: str | None = None) -> str:
        sid = session_id or self.current
        if not sid:
            raise ToolError(
                "session_required",
                "No current session.",
                hint="Call session_start (new headless project) or session_adopt after session_list.",
            )
        return sid

    async def start(self, project: str | None = None) -> Any:
        args = ["session", "start"]
        if project:
            args += ["--project", project]
        _, result = await self.runner.run(args)
        sid = result.get("session_id") if isinstance(result, dict) else None
        if not sid:
            raise ToolError("cli_error", "session start returned no session_id", cli_error={"result": result})
        self.current = sid
        return result

    async def list(self) -> Any:
        _, result = await self.runner.run(["session", "list"])
        return result

    async def adopt(self, session_id: str) -> Any:
        # Verify the session is reachable before making it current.
        _, status = await self.runner.run(["session", "status"], session_id=session_id)
        self.current = session_id
        return status

    async def status(self, session_id: str | None = None) -> Any:
        sid = self.resolve(session_id)
        _, result = await self.runner.run(["session", "status"], session_id=sid)
        return result

    async def stop(self, session_id: str | None = None, discard: bool = False) -> Any:
        sid = self.resolve(session_id)
        args = ["session", "stop"] + (["--discard"] if discard else [])
        _, result = await self.runner.run(args, session_id=sid)
        if self.current == sid:
            self.current = None
        return result
