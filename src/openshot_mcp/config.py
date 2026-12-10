"""Env-var configuration (Spec 00 §4)."""
from __future__ import annotations

import os
import shlex
from dataclasses import dataclass, field
from pathlib import Path


def _repo_root() -> Path:
    # src/openshot_mcp/config.py -> repo root
    return Path(__file__).resolve().parents[2]


@dataclass
class Config:
    cli: list[str] = field(default_factory=lambda: shlex.split(os.environ.get("OPENSHOT_CLI", "openshot-cli")))
    session_dir: Path = field(
        default_factory=lambda: Path(os.environ.get("OPENSHOT_SESSION_DIR", "~/.openshot-mcp/sessions")).expanduser()
    )
    call_timeout: float = float(os.environ.get("OPENSHOT_MCP_CALL_TIMEOUT", "120"))
    cli_timeout: int = int(os.environ.get("OPENSHOT_MCP_CLI_TIMEOUT", "30"))
    tool_prefix: str = os.environ.get("OPENSHOT_MCP_TOOL_PREFIX", "")
    max_image_bytes: int = int(os.environ.get("OPENSHOT_MCP_MAX_IMAGE_BYTES", "8000000"))
    allowed_paths: list[Path] | None = None
    whisper_model: str = os.environ.get("OPENSHOT_MCP_WHISPER_MODEL", "base")
    motion_dir: Path | None = (
        Path(os.environ["OPENSHOT_MCP_MOTION_DIR"]).expanduser() if os.environ.get("OPENSHOT_MCP_MOTION_DIR") else None
    )
    log_level: str = os.environ.get("OPENSHOT_MCP_LOG_LEVEL", "INFO").upper()
    versions_lock: Path = field(default_factory=lambda: _repo_root() / "versions.lock")

    @classmethod
    def from_env(cls) -> "Config":
        cfg = cls()
        raw = os.environ.get("OPENSHOT_MCP_ALLOWED_PATHS")
        if raw:
            cfg.allowed_paths = [Path(p).expanduser().resolve() for p in raw.split(":") if p]
        # The session registry holds credentials: private dir, 0700.
        cfg.session_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            os.chmod(cfg.session_dir, 0o700)
        except OSError:
            pass
        return cfg
