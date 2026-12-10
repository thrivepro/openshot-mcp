"""Path safety: allowlist enforcement + no-overwrite rules (Spec 06 §4, Spec 04 §1)."""
from __future__ import annotations

from pathlib import Path

from .config import Config
from .errors import ToolError


def resolve_path(cfg: Config, path: str) -> Path:
    p = Path(path).expanduser()
    if not p.is_absolute():
        p = Path.cwd() / p
    p = p.resolve()
    if cfg.allowed_paths:
        if not any(p == allowed or allowed in p.parents for allowed in cfg.allowed_paths):
            raise ToolError(
                "path_not_allowed",
                f"Path is outside OPENSHOT_MCP_ALLOWED_PATHS: {p}",
            )
    return p


def require_existing(cfg: Config, path: str, kind: str = "file") -> Path:
    p = resolve_path(cfg, path)
    if not p.exists():
        raise ToolError("not_found", f"{kind.capitalize()} not found: {p}")
    return p


def require_fresh(cfg: Config, path: str) -> Path:
    """Destination must not exist yet and its parent directory must exist."""
    p = resolve_path(cfg, path)
    if p.exists():
        raise ToolError(
            "output_exists",
            f"Output already exists: {p} (exports/outputs never overwrite)",
            hint="Choose a new output path.",
        )
    if not p.parent.is_dir():
        raise ToolError("not_found", f"Destination directory does not exist: {p.parent}")
    return p
