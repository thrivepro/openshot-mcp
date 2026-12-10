"""CLI -> MCP error classification (Spec 06 §5)."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

_HINTS: dict[str, str] = {
    "session_required": "Run session_list, then session_adopt <id> or session_start. The server never auto-starts a session mid-edit.",
    "revision_mismatch": "Re-run project_get / timeline_overview and re-issue the batch with the new revision (expect_revision).",
    "incompatible_export": "Change the setting named in cli_error.details.cause.path; run export_validate before rendering.",
    "output_exists": "Choose a fresh output path; exports and saves never overwrite.",
    "timeout": "A timeout does NOT mean the mutation failed — check operation_get <operation_id> / export_status <job_id> before retrying.",
    "usage_error": "Argument-parser error (exit 2). Check the tool parameters against the CLI help.",
    "not_found": "Check the ID/path — import files and create objects first; IDs come from create/list calls.",
    "path_not_allowed": "Path is outside OPENSHOT_MCP_ALLOWED_PATHS. Adjust the allowlist or pick an allowed path.",
    "no_display": "Save with project_save and open the .osp in a desktop OpenShot session instead.",
    "contract_drift": "openshot-cli returned an unexpected JSON shape (experimental/daily-build contract drift). Check server_info version_match and upgrade/pin OpenShot.",
    "dependency_missing": "pip install 'openshot-mcp[composites]' for this composite tool.",
}


@dataclass
class ToolError(Exception):
    code: str
    message: str
    hint: str | None = None
    cli_error: dict[str, Any] | None = None
    exit_code: int | None = None
    operation_id: str | None = None
    job_id: str | None = None

    def envelope(self) -> dict[str, Any]:
        err: dict[str, Any] = {"code": self.code, "message": self.message}
        hint = self.hint or _HINTS.get(self.code)
        if hint:
            err["hint"] = hint
        if self.cli_error is not None:
            err["cli_error"] = self.cli_error
        if self.exit_code is not None:
            err["exit_code"] = self.exit_code
        if self.operation_id:
            err["operation_id"] = self.operation_id
        if self.job_id:
            err["job_id"] = self.job_id
        return {"ok": False, "error": err}

    def __str__(self) -> str:  # surfaced to the agent as the MCP error text
        return json.dumps(self.envelope())


def _find_ids(obj: Any) -> tuple[str | None, str | None]:
    op = job = None

    def walk(o: Any) -> None:
        nonlocal op, job
        if isinstance(o, dict):
            for k, v in o.items():
                if isinstance(v, str):
                    if k == "operation_id" and op is None:
                        op = v
                    if k == "job_id" and job is None:
                        job = v
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(obj)
    return op, job


def classify(
    exit_code: int,
    stdout: str,
    stderr: str,
    cmd: list[str],
    forced_code: str | None = None,
) -> ToolError:
    """Map a finished CLI process to a typed ToolError."""
    raw: Any = None
    try:
        raw = json.loads(stderr) if stderr.strip() else None
    except json.JSONDecodeError:
        raw = None
    err_body = raw.get("error") if isinstance(raw, dict) and isinstance(raw.get("error"), dict) else raw
    code: str | None = None
    message = ""
    if isinstance(err_body, dict):
        code = err_body.get("code")
        message = str(err_body.get("message", ""))
    if not message:
        message = (stderr.strip() or stdout.strip() or f"openshot-cli exited with code {exit_code}")[:500]
    low = message.lower()
    if forced_code:
        code = forced_code
    elif exit_code == 2:
        code = code or "usage_error"
    elif code is None:
        if "timeout" in low or "timed out" in low:
            code = "timeout"
        elif "exist" in low:
            code = "output_exists"
        elif "incompatible" in low:
            code = "incompatible_export"
        elif "revision" in low:
            code = "revision_mismatch"
        elif "session" in low and ("required" in low or "select" in low):
            code = "session_required"
        else:
            code = "cli_error"
    op_id, job_id = _find_ids(err_body if err_body is not None else raw)
    if not op_id:
        m = re.search(r"operation[ _-]?id[\"']?\s*[:=]\s*[\"']?([0-9a-fA-F-]{8,})", message)
        op_id = m.group(1) if m else None
    if not job_id:
        m = re.search(r"job[ _-]?id[\"']?\s*[:=]\s*[\"']?([0-9a-fA-F-]{8,})", message)
        job_id = m.group(1) if m else None
    return ToolError(
        code=code,
        message=message,
        cli_error=err_body if isinstance(err_body, dict) else (raw if isinstance(raw, dict) else None),
        exit_code=exit_code,
        operation_id=op_id,
        job_id=job_id,
    )
