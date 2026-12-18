"""Unit tests for SafetyGuard modes, emergency stop flag, confirm=True checks, launch_app hardening, and JSONL audit log."""

from __future__ import annotations

import json
from pathlib import Path
import pytest

from pc_control.safety import (
    ConfirmationRequiredError,
    EmergencyStopError,
    ReadOnlyModeError,
    SafetyGuard,
    UnsafeCommandError,
    check_sensitive_hotkey,
    validate_launch_target,
)


@pytest.fixture()
def isolated_guard(tmp_path: Path) -> SafetyGuard:
    return SafetyGuard(
        initial_mode="standard",
        stop_flag_path=tmp_path / "EMERGENCY_STOP.flag",
        audit_log_path=tmp_path / "logs" / "actions.jsonl",
        enable_esc_poll=False,
    )


def test_read_only_mode_blocks_mutations_and_allows_reads(isolated_guard: SafetyGuard) -> None:
    isolated_guard.set_mode("read_only")
    assert isolated_guard.mode == "read_only"

    # Read-only operations succeed
    isolated_guard.authorize("window_manage", {"action": "list"}, is_mutation=False)

    # Mutations are rejected and logged
    with pytest.raises(ReadOnlyModeError, match="read_only"):
        isolated_guard.authorize("mouse_action", {"action": "click", "x": 100, "y": 100}, is_mutation=True)

    logs = isolated_guard.read_recent_logs(limit=10)
    assert len(logs) == 1
    assert logs[0]["status"] == "blocked_read_only"
    assert logs[0]["tool"] == "mouse_action"


def test_standard_mode_requires_confirm_for_sensitive_actions(isolated_guard: SafetyGuard) -> None:
    assert isolated_guard.mode == "standard"

    # Non-sensitive mutations pass without confirm
    isolated_guard.authorize("mouse_action", {"action": "move", "x": 200, "y": 200}, is_mutation=True)

    # Sensitive mutations fail without confirm=True
    with pytest.raises(ConfirmationRequiredError, match="confirm=True"):
        isolated_guard.authorize(
            "window_manage",
            {"action": "close", "title": "Notepad"},
            is_mutation=True,
            is_sensitive=True,
            sensitive_reason="Closing window",
            confirm=False,
        )

    # Sensitive mutations succeed when confirm=True
    isolated_guard.authorize(
        "window_manage",
        {"action": "close", "title": "Notepad"},
        is_mutation=True,
        is_sensitive=True,
        sensitive_reason="Closing window",
        confirm=True,
    )


def test_permissive_mode_skips_confirm_but_enforces_emergency_stop(isolated_guard: SafetyGuard) -> None:
    isolated_guard.set_mode("permissive")
    # Sensitive action allowed without confirm=True in permissive mode
    isolated_guard.authorize(
        "system_control",
        {"action": "lock_screen"},
        is_mutation=True,
        is_sensitive=True,
        confirm=False,
    )

    # Emergency stop still blocks permissive mode immediately
    isolated_guard.trigger_emergency_stop(source="companion_bar", reason="User clicked STOP")
    assert isolated_guard.get_stop_status()["active"] is True

    with pytest.raises(EmergencyStopError, match="EMERGENCY STOP IS ACTIVE"):
        isolated_guard.authorize("mouse_action", {"action": "click"}, is_mutation=True)

    # Read-only queries continue working during emergency stop
    isolated_guard.authorize("inspect_ui", {}, is_mutation=False)

    # Clearing stop restores normal execution
    cleared = isolated_guard.clear_emergency_stop()
    assert cleared["active"] is False
    assert cleared["was_active"] is True
    isolated_guard.authorize("mouse_action", {"action": "click"}, is_mutation=True)


def test_external_plain_text_stop_flag_is_respected(tmp_path: Path) -> None:
    flag = tmp_path / "EMERGENCY_STOP.flag"
    flag.write_text("STOPPED_BY_USER", encoding="utf-8")
    guard = SafetyGuard(
        initial_mode="standard",
        stop_flag_path=flag,
        audit_log_path=tmp_path / "actions.jsonl",
        enable_esc_poll=False,
    )
    status = guard.get_stop_status()
    assert status["active"] is True
    assert status["details"]["raw"] == "STOPPED_BY_USER"

    with pytest.raises(EmergencyStopError):
        guard.authorize("keyboard_action", {"action": "press_key", "key": "a"}, is_mutation=True)


@pytest.mark.parametrize(
    "hotkey",
    [
        "alt+f4",
        "Alt + F4",
        ["alt", "f4"],
        "ctrl+w",
        ["control", "shift", "w"],
        "win+r",
        "winleft+l",
        "ctrl+alt+del",
        "shift+delete",
    ],
)
def test_sensitive_hotkeys_detected(hotkey: str | list[str]) -> None:
    is_sens, reason = check_sensitive_hotkey(hotkey)
    assert is_sens is True
    assert len(reason) > 5


@pytest.mark.parametrize("hotkey", ["ctrl+c", "ctrl+v", "ctrl+s", ["alt", "tab"], "ctrl+shift+t"])
def test_benign_hotkeys_allowed(hotkey: str | list[str]) -> None:
    is_sens, _ = check_sensitive_hotkey(hotkey)
    assert is_sens is False


@pytest.mark.parametrize(
    ("bad_target", "bad_args"),
    [
        ("cmd /c whoami", None),
        ("cmd.exe", ["/c", "del *.*"]),
        ("powershell -enc ZQBjAGgAbwA=", None),
        ("pwsh", ["-Command", "Get-Process"]),
        ("shutdown /s /t 0", None),
        ("reg delete HKCU\\Software\\Test", None),
        ("C:\\temp\\payload.bat", None),
        ("C:\\temp\\dropper.vbs", None),
        ("C:\\temp\\setup.msi", None),
        ("notepad && calc", None),
        ("notepad", ["file.txt; calc"]),
        ("", None),
    ],
)
def test_validate_launch_target_blocks_shell_injection(bad_target: str, bad_args: list[str] | None) -> None:
    with pytest.raises(UnsafeCommandError):
        validate_launch_target(bad_target, bad_args)


@pytest.mark.parametrize(
    "good_target",
    [
        "notepad",
        "calc.exe",
        "https://www.google.com/search?q=a&b=c",
        "ms-settings:display",
    ],
)
def test_validate_launch_target_allows_safe_targets(good_target: str) -> None:
    validate_launch_target(good_target)


def test_audit_log_truncation_and_invalid_mode(isolated_guard: SafetyGuard) -> None:
    huge = "X" * 1000
    isolated_guard.log_action("keyboard_action", {"text": huge}, status="ok", detail="Typed long string")
    entries = isolated_guard.read_recent_logs(limit=5)
    assert len(entries) == 1
    assert "truncated:1000 chars" in entries[0]["args"]["text"]

    # Verify valid JSONL on disk
    raw_lines = isolated_guard.audit_log_path.read_text(encoding="utf-8").splitlines()
    parsed = json.loads(raw_lines[0])
    assert parsed["tool"] == "keyboard_action"

    with pytest.raises(ValueError, match="Invalid safety mode"):
        isolated_guard.set_mode("reckless")
