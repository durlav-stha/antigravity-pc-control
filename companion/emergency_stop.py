"""Shared Emergency Stop & Audit Log helpers for Antigravity PC Control.

Implements the shared file contract between `mcp_server/` and `companion/`:
- Stop flag: `<project_root>/EMERGENCY_STOP.flag`
- Audit log: `<project_root>/logs/actions.jsonl`
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

def _resolve_state_root() -> Path:
    """Use repo root when running inside a source checkout; use %LOCALAPPDATA%\\antigravity-pc-control when installed via pip/uvx."""
    candidate = Path(__file__).resolve().parent.parent
    if (candidate / "mcp_server").is_dir() or (candidate / ".git").exists():
        return candidate
    base = Path(os.environ.get("LOCALAPPDATA", str(Path.home())))
    return base / "antigravity-pc-control"


PROJECT_ROOT = _resolve_state_root()
EMERGENCY_STOP_FLAG = PROJECT_ROOT / "EMERGENCY_STOP.flag"
AUDIT_LOG_PATH = PROJECT_ROOT / "logs" / "actions.jsonl"


def get_stop_flag_path() -> Path:
    """Return the canonical emergency stop flag path."""
    env_override = os.environ.get("PC_CONTROL_STOP_FLAG")
    if env_override:
        return Path(env_override)
    return EMERGENCY_STOP_FLAG


def is_emergency_stopped() -> tuple[bool, Optional[dict[str, Any]]]:
    """Check whether the Emergency Stop flag is currently active."""
    flag_path = get_stop_flag_path()
    if not flag_path.exists():
        return False, None
    try:
        raw = flag_path.read_text(encoding="utf-8").strip()
        if raw:
            data = json.loads(raw)
            if isinstance(data, dict):
                return True, data
        return True, {"raw": raw}
    except Exception:
        return True, {"source": "unknown"}


def trigger_emergency_stop(
    reason: str = "User triggered Emergency Stop from Companion Bar",
    source: str = "companion_bar",
) -> Path:
    """Atomically trip the Emergency Stop flag to halt all mutating MCP actions."""
    flag_path = get_stop_flag_path()
    flag_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "source": source,
        "reason": reason,
        "pid": os.getpid(),
    }
    tmp_path = flag_path.with_suffix(".flag.tmp")
    tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    os.replace(tmp_path, flag_path)
    return flag_path


def clear_emergency_stop() -> bool:
    """Clear the Emergency Stop flag if present. Returns True if cleared."""
    flag_path = get_stop_flag_path()
    try:
        if flag_path.exists():
            flag_path.unlink()
            return True
    except OSError:
        if flag_path.exists():
            return False
    return False


def read_recent_audit_logs(limit: int = 5) -> list[dict[str, Any]]:
    """Read the most recent JSONL entries from `logs/actions.jsonl`."""
    if not AUDIT_LOG_PATH.exists():
        return []
    try:
        lines = AUDIT_LOG_PATH.read_text(encoding="utf-8", errors="replace").splitlines()
        entries: list[dict[str, Any]] = []
        for line in reversed(lines):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                parsed = json.loads(stripped)
                if isinstance(parsed, dict):
                    entries.append(parsed)
                    if len(entries) >= limit:
                        break
            except json.JSONDecodeError:
                continue
        entries.reverse()
        return entries
    except OSError:
        return []
