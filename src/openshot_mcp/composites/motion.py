"""Optional motion-graphics sidecar rendering (Spec 05 §7).

The MCP never runs arbitrary commands: OPENSHOT_MCP_MOTION_DIR must contain a
`templates.json` allowlist mapping template name -> argv template with
{output} and {props_file} placeholders, e.g.:

    {"intro": ["npx", "remotion", "render", "src/index.tsx", "{output}", "--props={props_file}"]}
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from ..errors import ToolError


def render_sidecar(motion_dir: Path, template: str, params: dict, output: Path, timeout: float = 600) -> None:
    tpl_file = motion_dir / "templates.json"
    if not tpl_file.is_file():
        raise ToolError(
            "motion_dir_not_configured",
            f"{motion_dir} has no templates.json allowlist",
            hint="Create templates.json mapping template names to argv templates, or use motion_overlay_import with a pre-rendered file.",
        )
    try:
        allow = json.loads(tpl_file.read_text())
    except json.JSONDecodeError as e:
        raise ToolError("motion_dir_not_configured", f"templates.json is not valid JSON: {e}")
    if template not in allow:
        raise ToolError("invalid_params", f"template {template!r} not in allowlist", hint=f"Allowed: {sorted(allow)}")
    cmd_tpl = allow[template]
    if not isinstance(cmd_tpl, list) or not all(isinstance(c, str) for c in cmd_tpl):
        raise ToolError("motion_dir_not_configured", "templates.json entries must be argv lists of strings")
    props_file = motion_dir / ".openshot-mcp-props.json"
    props_file.write_text(json.dumps(params or {}))
    try:
        cmd = [c.replace("{output}", str(output)).replace("{props_file}", str(props_file)) for c in cmd_tpl]
        proc = subprocess.run(cmd, cwd=motion_dir, capture_output=True, text=True, timeout=timeout)
        if proc.returncode != 0:
            raise ToolError(
                "cli_error",
                f"sidecar render failed (exit {proc.returncode})",
                cli_error={"cmd": cmd, "stderr": proc.stderr[-2000:]},
                exit_code=proc.returncode,
            )
        if not output.exists():
            raise ToolError("cli_error", "sidecar render produced no output file", cli_error={"cmd": cmd})
    finally:
        try:
            props_file.unlink()
        except OSError:
            pass
