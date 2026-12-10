"""Async subprocess runner for openshot-cli (Spec 00 §2).

One short-lived CLI client process per tool call; all heavy state lives in the
persistent session host. Never uses a shell; large JSON goes via temp files.
"""
from __future__ import annotations

import asyncio
import json
import os
import tempfile
from typing import Any

from .config import Config
from .errors import ToolError, classify


def build_args(opts: dict[str, Any] | None = None) -> list[str]:
    """Build CLI flags from a dict. None/False are skipped; True becomes a bare
    store-true flag (--audio-only); anything else becomes `--opt value`."""
    args: list[str] = []
    for key, value in (opts or {}).items():
        if value is None or value is False:
            continue
        flag = f"--{key.replace('_', '-')}"
        if value is True:
            args.append(flag)
        else:
            args += [flag, str(value)]
    return args


class CliRunner:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self._tmpdir = cfg.session_dir / "tmp"
        self._tmpdir.mkdir(parents=True, exist_ok=True, mode=0o700)

    # -- invocation -----------------------------------------------------

    def argv(self, args: list[str], session_id: str | None = None) -> list[str]:
        argv = list(self.cfg.cli)
        if session_id:
            argv += ["--session", session_id]
        argv += ["--timeout", str(self.cfg.cli_timeout)]
        argv += list(args)
        return argv

    def env(self, session_id: str | None = None) -> dict[str, str]:
        env = os.environ.copy()
        env.setdefault("QT_QPA_PLATFORM", "offscreen")  # headless by default
        env["OPENSHOT_SESSION_DIR"] = str(self.cfg.session_dir)
        if session_id:
            env["OPENSHOT_SESSION"] = session_id
        return env

    def temp_json(self, value: Any) -> str:
        """Write JSON to a 0600 temp file; returns its path (pass as '@path')."""
        fd, path = tempfile.mkstemp(prefix="openshot-mcp-", suffix=".json", dir=self._tmpdir)
        with os.fdopen(fd, "w") as f:
            json.dump(value, f)
        os.chmod(path, 0o600)
        return path

    # -- run ------------------------------------------------------------

    async def run(
        self,
        args: list[str],
        *,
        session_id: str | None = None,
        timeout: float | None = None,
        stdin: str | None = None,
    ) -> tuple[list[str], Any]:
        """Run one CLI command. Returns (argv, result). Raises ToolError."""
        argv = self.argv(args, session_id)
        proc = await asyncio.create_subprocess_exec(
            *argv,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            stdin=asyncio.subprocess.PIPE if stdin is not None else asyncio.subprocess.DEVNULL,
            env=self.env(session_id),
        )
        try:
            out, err = await asyncio.wait_for(
                proc.communicate(stdin.encode() if stdin else None),
                timeout or self.cfg.call_timeout,
            )
        except asyncio.TimeoutError:
            proc.kill()
            out, err = await proc.communicate()
            raise classify(
                proc.returncode or 1,
                out.decode(errors="replace"),
                err.decode(errors="replace"),
                argv,
                forced_code="timeout",
            )
        so = out.decode(errors="replace")
        se = err.decode(errors="replace")
        if proc.returncode != 0:
            raise classify(proc.returncode, so, se, argv)
        try:
            payload = json.loads(so) if so.strip() else {"ok": True, "result": None}
        except json.JSONDecodeError:
            payload = {"ok": True, "result": so}
        if isinstance(payload, dict):
            if payload.get("ok") is False:
                raise classify(proc.returncode, so, se, argv)
            if "ok" not in payload:
                # Experimental/daily-build contract drift: fail loudly, keep payload.
                raise ToolError(
                    "contract_drift",
                    f"Unexpected JSON from {' '.join(argv[:4])}…: expected an 'ok' field.",
                    cli_error={"raw_stdout": so[:2000]},
                    exit_code=proc.returncode,
                )
            return argv, payload.get("result", payload)
        return argv, payload
