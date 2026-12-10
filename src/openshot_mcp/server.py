"""FastMCP server entrypoint (Spec 00). stdio transport for v1."""
from __future__ import annotations

import logging
import sys

from fastmcp import FastMCP

from . import __version__
from .cli import CliRunner
from .config import Config
from .sessions import SessionManager
from .tools import register_all

INSTRUCTIONS = """openshot-mcp: programmatic video editing with OpenShot 4.1+ via openshot-cli.

Recommended flow:
1. server_info — check versions (version_match) and reachable sessions.
2. session_start (new headless project) or session_adopt after session_list.
3. project_get — read profile, layer NUMBERS and the current revision. Inspect before editing.
4. file_import media, then clip_add / text_add / effects_add / keyframe_set, or edit_apply for
   atomic multi-step batches (dry_run first, expect_revision from project_get/timeline_overview).
5. project_save the .osp AND export_start the video — exporting does not save the project.

Rules: use IDs returned by create/list calls; a timeout does NOT mean a mutation failed (check
operation_get / export_status before retrying); exports never overwrite existing files; frames are
1-based at project FPS, seconds start at 0 and snap to frames; keyframe --space clip|timeline|native.
"""

mcp = FastMCP("openshot-mcp", version=__version__, instructions=INSTRUCTIONS)


class Context:
    def __init__(self, config: Config):
        self.config = config
        self.cli = CliRunner(config)
        self.sessions = SessionManager(self.cli, config)


ctx = Context(Config.from_env())
register_all(mcp, ctx)


def main() -> None:
    logging.basicConfig(
        level=getattr(logging, ctx.config.log_level, logging.INFO),
        stream=sys.stderr,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
