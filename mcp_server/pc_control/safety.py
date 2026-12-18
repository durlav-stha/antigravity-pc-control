"""Safety guardrails, emergency stop flag management, sensitive-action checks, and JSONL audit logging."""

from __future__ import annotations

import ctypes
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import threading
from typing import Any, Literal

SafetyMode = Literal["read_only", "standard", "permissive"]
VALID_SAFETY_MODES: tuple[SafetyMode, ...] = ("read_only", "standard", "permissive")
_MODE_RANK: dict[str, int] = {"read_only": 0, "standard": 1, "permissive": 2}

VK_ESCAPE = 0x1B

def _resolve_state_root() -> Path:
    """Use repo root when running inside a source checkout; use %LOCALAPPDATA%\\antigravity-pc-control when installed via pip/uvx."""
    candidate = Path(__file__).resolve().parent.parent.parent
    if (candidate / "mcp_server").is_dir() or (candidate / ".git").exists():
        return candidate
    base = Path(os.environ.get("LOCALAPPDATA", str(Path.home())))
    return base / "antigravity-pc-control"


PROJECT_ROOT = _resolve_state_root()
DEFAULT_STOP_FLAG_PATH = PROJECT_ROOT / "EMERGENCY_STOP.flag"
DEFAULT_AUDIT_LOG_PATH = PROJECT_ROOT / "logs" / "actions.jsonl"


class SafetyError(RuntimeError):
    """Base exception raised when a safety guardrail blocks an action."""


class EmergencyStopError(SafetyError):
    """Raised when the emergency stop flag is active or hardware failsafe trips."""


class ReadOnlyModeError(SafetyError):
    """Raised when a mutating tool is invoked while safety mode is `read_only`."""


class ConfirmationRequiredError(SafetyError):
    """Raised when a sensitive action is invoked in `standard` mode without `confirm=True`."""


class UnsafeCommandError(SafetyError):
    """Raised when `launch_app` receives a shell-injection or destructive system target."""


_KEY_ALIASES: dict[str, str] = {
    "control": "ctrl",
    "ctl": "ctrl",
    "lctrl": "ctrl",
    "rctrl": "ctrl",
    "menu": "alt",
    "lalt": "alt",
    "ralt": "alt",
    "option": "alt",
    "windows": "win",
    "winleft": "win",
    "winright": "win",
    "super": "win",
    "cmd": "win",
    "command": "win",
    "lshift": "shift",
    "rshift": "shift",
    "del": "delete",
    "escape": "esc",
    "return": "enter",
}

# Canonical frozensets of modifier+key combinations considered sensitive in `standard` mode
_SENSITIVE_HOTKEY_SETS: dict[frozenset[str], str] = {
    frozenset({"alt", "f4"}): "Alt+F4 closes the active application",
    frozenset({"ctrl", "w"}): "Ctrl+W closes the active tab or document",
    frozenset({"ctrl", "shift", "w"}): "Ctrl+Shift+W closes the entire browser/editor window",
    frozenset({"ctrl", "f4"}): "Ctrl+F4 closes the active document/tab",
    frozenset({"ctrl", "q"}): "Ctrl+Q quits applications",
    frozenset({"win", "r"}): "Win+R opens the arbitrary command Run dialog",
    frozenset({"win", "x"}): "Win+X opens the privileged power-user menu",
    frozenset({"win", "l"}): "Win+L locks the workstation",
    frozenset({"ctrl", "alt", "delete"}): "Ctrl+Alt+Delete invokes Windows security screen",
    frozenset({"shift", "delete"}): "Shift+Delete permanently deletes items bypassing Recycle Bin",
}

# Dangerous CLI / shell-injection / system-modification patterns blocked in `launch_app`
_BLOCKED_LAUNCH_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(r"(?:^|[\\/])(cmd|powershell|pwsh|wscript|cscript|mshta|rundll32|regsvr32|certutil|bitsadmin|wmic|schtasks|msiexec)(?:\.exe)?(?:\s|$)", re.IGNORECASE),
        "Direct shell/script interpreter execution is blocked in launch_app",
    ),
    (
        re.compile(r"(?:^|[\\/])(shutdown|logoff|bcdedit|diskpart|format|vssadmin|wbadmin|takeown|icacls|taskkill|reg|sc|net|net1|cipher)(?:\.exe)?(?:\s|$)", re.IGNORECASE),
        "Destructive or administrative system utility is blocked in launch_app",
    ),
    (
        re.compile(r"\b(-enc|-encodedcommand|invoke-expression|iex|downloadstring|frombase64string|rm\s+-rf|rmdir\s+/s|rd\s+/s|del\s+/[fsq])\b", re.IGNORECASE),
        "Shell payload or recursive deletion flags are blocked in launch_app",
    ),
    (
        re.compile(r"\.(bat|cmd|ps1|vbs|vbe|js|jse|wsf|wsh|hta|scr|reg|msi|pif|jar|com|docm|appref-ms|url|lnk)(?:\s|$|\"|')", re.IGNORECASE),
        "Executable script/installer file extensions are blocked in launch_app",
    ),
)

_SHELL_METACHAR_RE = re.compile(r"(&&|\|\||[;|`]|\$\()")


def normalize_key_name(key: str) -> str:
    """Normalize a single key token into canonical lowercase form."""
    cleaned = key.strip().lower()
    return _KEY_ALIASES.get(cleaned, cleaned)


def parse_hotkey_tokens(keys: str | list[str] | tuple[str, ...]) -> list[str]:
    """Split a hotkey string like 'Alt+F4' or list ['alt', 'f4'] into normalized tokens."""
    if isinstance(keys, str):
        raw_parts = [part for part in re.split(r"[+\s]+", keys.strip()) if part]
    else:
        raw_parts = []
        for item in keys:
            raw_parts.extend(part for part in re.split(r"[+\s]+", str(item).strip()) if part)
    return [normalize_key_name(part) for part in raw_parts]


def check_sensitive_hotkey(keys: str | list[str] | tuple[str, ...]) -> tuple[bool, str]:
    """Return (is_sensitive, reason) if the given key sequence is destructive or privileged."""
    tokens = parse_hotkey_tokens(keys)
    if not tokens:
        return False, ""
    token_set = frozenset(tokens)
    if token_set in _SENSITIVE_HOTKEY_SETS:
        return True, _SENSITIVE_HOTKEY_SETS[token_set]
    for sens_set, reason in _SENSITIVE_HOTKEY_SETS.items():
        if sens_set.issubset(token_set):
            return True, reason
    return False, ""


def validate_launch_target(target: str, args: list[str] | None = None) -> None:
    """Validate `launch_app` target and arguments against shell injection and dangerous binaries.

    Raises `UnsafeCommandError` if blocked.
    """
    cleaned = (target or "").strip()
    if not cleaned:
        raise UnsafeCommandError("launch_app target cannot be empty.")

    combined = cleaned
    if args:
        combined = f"{cleaned} {' '.join(str(a) for a in args)}"

    for pattern, reason in _BLOCKED_LAUNCH_PATTERNS:
        if pattern.search(cleaned) or pattern.search(combined):
            raise UnsafeCommandError(f"{reason}: {cleaned!r}")

    is_http_url = cleaned.lower().startswith(("http://", "https://"))
    if not is_http_url:
        # Allow literal existing paths even if a filename contains ';' or '&',
        # otherwise block shell chaining metacharacters.
        candidate_path = Path(os.path.expandvars(os.path.expanduser(cleaned)))
        if not candidate_path.exists() and _SHELL_METACHAR_RE.search(cleaned):
            raise UnsafeCommandError(
                f"Shell metacharacters are blocked in launch_app target: {cleaned!r}"
            )
        if args:
            for arg in args:
                if _SHELL_METACHAR_RE.search(str(arg)):
                    raise UnsafeCommandError(
                        f"Shell metacharacters are blocked in launch_app args: {arg!r}"
                    )


def _sanitize_value(value: Any, max_len: int = 240) -> Any:
    """Truncate large strings and strip raw bytes for compact, safe JSONL audit logs."""
    if isinstance(value, (bytes, bytearray)):
        return f"<bytes:{len(value)}>"
    if isinstance(value, str):
        if len(value) > max_len:
            return f"{value[:max_len]}...<truncated:{len(value)} chars>"
        return value
    if isinstance(value, dict):
        return {str(k): _sanitize_value(v, max_len=max_len) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_sanitize_value(v, max_len=max_len) for v in value[:50]]
    return value


def _is_physical_esc_pressed() -> bool:
    """Return True if the physical Escape key is currently depressed on Windows."""
    try:
        state = ctypes.windll.user32.GetAsyncKeyState(VK_ESCAPE)
        return bool(state & 0x8000)
    except (AttributeError, OSError):
        return False


class SafetyGuard:
    """Centralized safety state, emergency stop flag monitor, and JSONL audit logger."""

    def __init__(
        self,
        initial_mode: str | None = None,
        stop_flag_path: Path | str | None = None,
        audit_log_path: Path | str | None = None,
        enable_esc_poll: bool = True,
    ) -> None:
        env_mode = (initial_mode or os.environ.get("PC_CONTROL_SAFETY_MODE", "standard")).strip().lower()
        if env_mode not in VALID_SAFETY_MODES:
            env_mode = "standard"
        self._mode: SafetyMode = env_mode  # type: ignore[assignment]
        self._ceiling_mode: SafetyMode = env_mode  # type: ignore[assignment]

        env_stop = os.environ.get("PC_CONTROL_STOP_FLAG")
        self.stop_flag_path = Path(stop_flag_path or env_stop or DEFAULT_STOP_FLAG_PATH).resolve()

        env_log = os.environ.get("PC_CONTROL_AUDIT_LOG")
        self.audit_log_path = Path(audit_log_path or env_log or DEFAULT_AUDIT_LOG_PATH).resolve()

        self.enable_esc_poll = enable_esc_poll
        self._lock = threading.RLock()

    @property
    def mode(self) -> SafetyMode:
        with self._lock:
            return self._mode

    @property
    def ceiling_mode(self) -> SafetyMode:
        with self._lock:
            return self._ceiling_mode

    def set_mode(self, new_mode: str) -> SafetyMode:
        normalized = (new_mode or "").strip().lower()
        if normalized not in VALID_SAFETY_MODES:
            raise ValueError(
                f"Invalid safety mode {new_mode!r}. Expected one of: {', '.join(VALID_SAFETY_MODES)}"
            )
        with self._lock:
            self._mode = normalized  # type: ignore[assignment]
            return self._mode

    def set_mode_from_agent(self, new_mode: str) -> SafetyMode:
        """Change safety mode over MCP without allowing self-escalation above human-configured ceiling."""
        normalized = (new_mode or "").strip().lower()
        if normalized not in VALID_SAFETY_MODES:
            raise ValueError(
                f"Invalid safety mode {new_mode!r}. Expected one of: {', '.join(VALID_SAFETY_MODES)}"
            )
        with self._lock:
            if _MODE_RANK[normalized] > _MODE_RANK[self._ceiling_mode]:
                msg = (
                    f"Cannot escalate safety mode to {normalized!r} via MCP: "
                    f"human-configured ceiling is {self._ceiling_mode!r} (PC_CONTROL_SAFETY_MODE)."
                )
                self.log_action(
                    tool="safety_control",
                    args={"action": "set_mode", "requested_mode": normalized},
                    status="blocked_escalation",
                    detail=msg,
                )
                raise SafetyError(msg)
            self._mode = normalized  # type: ignore[assignment]
            return self._mode

    def get_stop_status(self) -> dict[str, Any]:
        """Inspect whether `EMERGENCY_STOP.flag` is currently active."""
        if not self.stop_flag_path.exists():
            return {
                "active": False,
                "flag_path": str(self.stop_flag_path),
                "details": None,
            }

        details: dict[str, Any]
        try:
            raw = self.stop_flag_path.read_text(encoding="utf-8").strip()
            details = json.loads(raw) if raw else {"raw": ""}
            if not isinstance(details, dict):
                details = {"value": details}
        except Exception:
            try:
                raw_fallback = self.stop_flag_path.read_text(encoding="utf-8", errors="replace").strip()
            except OSError:
                raw_fallback = "unreadable"
            details = {"raw": raw_fallback}

        return {
            "active": True,
            "flag_path": str(self.stop_flag_path),
            "details": details,
        }

    def trigger_emergency_stop(self, source: str = "mcp_server", reason: str = "") -> dict[str, Any]:
        """Trip the shared `EMERGENCY_STOP.flag` immediately to halt all desktop mutations."""
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "source": source,
            "reason": reason or "Emergency stop triggered",
        }
        with self._lock:
            self.stop_flag_path.parent.mkdir(parents=True, exist_ok=True)
            self.stop_flag_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

        self.log_action(
            tool="emergency_stop",
            args={"source": source, "reason": payload["reason"]},
            status="triggered",
            detail=f"Emergency stop tripped at {self.stop_flag_path}",
        )
        return {
            "active": True,
            "flag_path": str(self.stop_flag_path),
            "details": payload,
        }

    def clear_emergency_stop_from_agent(self) -> dict[str, Any]:
        """Clear `EMERGENCY_STOP.flag` via MCP ONLY if the agent itself triggered it (`mcp_safety_control`).

        Human or hardware-initiated emergency stops (Companion Bar, Esc key, external flag)
        cannot be cleared autonomously by the agent.
        """
        status = self.get_stop_status()
        if status["active"]:
            details = status.get("details")
            source = details.get("source") if isinstance(details, dict) else None
            if source != "mcp_safety_control":
                msg = (
                    f"Emergency stop was triggered by user/hardware (source={source!r}) and cannot be cleared "
                    "by the agent. Click 'Resume (Clear Stop)' in the Companion Bar or delete EMERGENCY_STOP.flag."
                )
                self.log_action(
                    tool="safety_control",
                    args={"action": "clear_stop"},
                    status="blocked_human_estop",
                    detail=msg,
                )
                raise SafetyError(msg)
        return self.clear_emergency_stop()

    def clear_emergency_stop(self) -> dict[str, Any]:
        """Clear `EMERGENCY_STOP.flag` so mutating tools can resume."""
        existed = False
        with self._lock:
            if self.stop_flag_path.exists():
                self.stop_flag_path.unlink(missing_ok=True)
                existed = True

        self.log_action(
            tool="safety_control",
            args={"action": "clear_stop"},
            status="ok",
            detail=f"Emergency stop cleared (was_active={existed})",
        )
        return {
            "active": False,
            "was_active": existed,
            "flag_path": str(self.stop_flag_path),
        }

    def authorize(
        self,
        tool: str,
        args: dict[str, Any],
        *,
        is_mutation: bool,
        is_sensitive: bool = False,
        sensitive_reason: str = "",
        confirm: bool = False,
    ) -> None:
        """Enforce emergency stop, safety mode permissions, and sensitive-action confirmation.

        Raises `EmergencyStopError`, `ReadOnlyModeError`, or `ConfirmationRequiredError`
        and writes a `blocked` entry to `logs/actions.jsonl` when rejected.
        """
        if not is_mutation:
            return

        stop_status = self.get_stop_status()
        if stop_status["active"]:
            msg = (
                f"EMERGENCY STOP IS ACTIVE ({self.stop_flag_path}). "
                f"Details: {stop_status['details']}. "
                "All desktop mutations are halted until cleared via safety_control(action='clear_stop') "
                "or the Companion Bar."
            )
            self.log_action(tool=tool, args=args, status="blocked_emergency_stop", detail=msg)
            raise EmergencyStopError(msg)

        if self.enable_esc_poll and _is_physical_esc_pressed():
            tripped = self.trigger_emergency_stop(
                source="keyboard_esc_hold",
                reason=f"Physical Esc key held down before {tool}",
            )
            msg = (
                f"Physical Esc key detected! Emergency stop tripped ({tripped['flag_path']}). "
                "Clear via safety_control(action='clear_stop') when ready to resume."
            )
            self.log_action(tool=tool, args=args, status="blocked_esc_failsafe", detail=msg)
            raise EmergencyStopError(msg)

        current_mode = self.mode
        if current_mode == "read_only":
            msg = (
                f"Blocked {tool}: safety mode is 'read_only'. "
                "Switch to 'standard' via safety_control(action='set_mode', mode='standard') to enable control."
            )
            self.log_action(tool=tool, args=args, status="blocked_read_only", detail=msg)
            raise ReadOnlyModeError(msg)

        if current_mode == "standard" and is_sensitive and not confirm:
            why = f" ({sensitive_reason})" if sensitive_reason else ""
            msg = (
                f"Confirmation required for sensitive action in {tool}{why} while safety mode is 'standard'. "
                "Ask the user for explicit approval first, then retry with confirm=True."
            )
            self.log_action(tool=tool, args=args, status="blocked_confirm_required", detail=msg)
            raise ConfirmationRequiredError(msg)

    def log_action(
        self,
        tool: str,
        args: dict[str, Any] | None,
        status: str,
        detail: str = "",
    ) -> dict[str, Any]:
        """Append a single structured audit record to `logs/actions.jsonl`."""
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "tool": tool,
            "args": _sanitize_value(args or {}),
            "safety_mode": self.mode,
            "status": status,
            "detail": _sanitize_value(detail, max_len=500),
        }
        line = json.dumps(entry, ensure_ascii=False)
        with self._lock:
            self.audit_log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.audit_log_path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        return entry

    def read_recent_logs(self, limit: int = 25) -> list[dict[str, Any]]:
        """Read up to `limit` most recent entries from `logs/actions.jsonl` (newest last)."""
        clamped_limit = max(1, min(int(limit), 200))
        with self._lock:
            if not self.audit_log_path.exists():
                return []
            lines = self.audit_log_path.read_text(encoding="utf-8", errors="replace").splitlines()

        records: list[dict[str, Any]] = []
        for raw_line in lines[-clamped_limit:]:
            stripped = raw_line.strip()
            if not stripped:
                continue
            try:
                parsed = json.loads(stripped)
                if isinstance(parsed, dict):
                    records.append(parsed)
            except json.JSONDecodeError:
                records.append({"raw": stripped})
        return records

    def get_summary(self) -> dict[str, Any]:
        """Return full safety status including mode, stop flag, and audit log path."""
        return {
            "safety_mode": self.mode,
            "valid_modes": list(VALID_SAFETY_MODES),
            "emergency_stop": self.get_stop_status(),
            "audit_log_path": str(self.audit_log_path),
            "pyautogui_corner_failsafe": True,
            "esc_hold_failsafe": self.enable_esc_poll,
        }
