"""Automated verification suite for Kumari 2.0 Companion App."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
COMPANION_DIR = PROJECT_ROOT / "companion"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from companion.antigravity_bridge import (  # noqa: E402
    AntigravityBridge,
    is_antigravity_protocol_registered,
)
from companion.emergency_stop import (  # noqa: E402
    EMERGENCY_STOP_FLAG,
    clear_emergency_stop,
    get_stop_flag_path,
    is_emergency_stopped,
    read_recent_audit_logs,
    trigger_emergency_stop,
)
from companion.hotkeys import GlobalHotkeyManager  # noqa: E402
from companion.icon_gen import ensure_ico_file  # noqa: E402
from companion.speech_engine import LocalSpeechEngine  # noqa: E402


def test_default_stop_flag_contract_path(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify default stop flag matches the exact shared contract with mcp_server."""
    monkeypatch.delenv("PC_CONTROL_STOP_FLAG", raising=False)
    assert get_stop_flag_path() == EMERGENCY_STOP_FLAG
    assert EMERGENCY_STOP_FLAG == PROJECT_ROOT / "EMERGENCY_STOP.flag"


def test_emergency_stop_lifecycle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify triggering, inspecting JSON payload, and clearing Emergency Stop."""
    test_flag = tmp_path / "EMERGENCY_STOP.flag"
    monkeypatch.setenv("PC_CONTROL_STOP_FLAG", str(test_flag))

    stopped, payload = is_emergency_stopped()
    assert stopped is False
    assert payload is None

    written = trigger_emergency_stop(reason="Unit test stop", source="pytest")
    assert written == test_flag
    assert test_flag.exists()

    stopped, payload = is_emergency_stopped()
    assert stopped is True
    assert payload is not None
    assert payload["source"] == "pytest"
    assert payload["reason"] == "Unit test stop"
    assert "timestamp" in payload

    cleared = clear_emergency_stop()
    assert cleared is True
    assert not test_flag.exists()
    assert is_emergency_stopped() == (False, None)


def test_audit_log_reader_graceful() -> None:
    """Verify recent audit log reader returns a list cleanly."""
    entries = read_recent_audit_logs(limit=3)
    assert isinstance(entries, list)


def test_bridge_direct_api_and_deeplink_fallback() -> None:
    """Verify both Direct API connectivity (when LS env set) and Deep-Link fallback."""
    # 1. Standalone mode (without LS env vars -> falls back to DEEP_LINK)
    standalone_bridge = AntigravityBridge(ls_address="", csrf_token="")
    # Force empty even if os.environ has it by clearing instance attributes
    standalone_bridge.ls_address = ""
    standalone_bridge.csrf_token = ""
    st_fallback = standalone_bridge.check_connectivity()
    assert st_fallback.healthy is True
    assert st_fallback.mode == "DEEP_LINK"
    assert is_antigravity_protocol_registered() is True

    dry = standalone_bridge.send_command("Open Notepad and type hello", dry_run=True)
    assert dry.ok is True
    assert dry.mode == "DEEP_LINK"

    # 2. If running inside Antigravity agent shell, verify live DIRECT_API connectivity too
    if os.environ.get("ANTIGRAVITY_LS_ADDRESS") and os.environ.get("ANTIGRAVITY_CSRF_TOKEN"):
        live_bridge = AntigravityBridge()
        st_live = live_bridge.check_connectivity()
        assert st_live.healthy is True
        assert st_live.mode == "DIRECT_API"


def test_offline_windows_speech_engine_startup() -> None:
    """Verify 100% local offline recognizer (`faster-whisper` or Windows SAPI fallback) starts cleanly."""
    events: list[dict] = []
    engine = LocalSpeechEngine(on_event=events.append)
    try:
        ok = engine.start(wait_ready_timeout=15.0)
        assert ok is True, f"Offline STT failed to start: {engine.last_error}"
        assert engine.recognizer_id is not None
        rid = engine.recognizer_id.lower()
        assert "faster-whisper" in rid or "1033" in rid or "en" in rid, (
            f"Unexpected recognizer_id: {engine.recognizer_id!r}"
        )
    finally:
        engine.stop()


def test_win32_global_hotkey_lifecycle() -> None:
    """Verify Win32 RegisterHotKey pump starts and unregisters cleanly."""
    mgr = GlobalHotkeyManager(on_toggle_bar=lambda: None, on_emergency_stop=lambda: None)
    try:
        mgr.start(timeout=2.0)
        assert isinstance(mgr.toggle_registered, bool)
    finally:
        mgr.stop()
        assert mgr.toggle_registered is False


def test_icon_and_cli_check_and_ui_smoke() -> None:
    """Verify `kumari.ico` generation, `Kumari.lnk` shortcut, `--check` JSON report, and `--smoke-ui`."""
    ico = ensure_ico_file()
    assert ico.name == "kumari.ico"
    assert ico.exists() and ico.stat().st_size > 500
    assert (COMPANION_DIR / "assets" / "app_icon.ico").exists()

    # Verify Desktop shortcut `Kumari.lnk` (created without hardcoded username)
    sc_proc = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "$d = (New-Object -ComObject WScript.Shell).SpecialFolders('Desktop'); "
            "Write-Output (Join-Path $d 'Kumari.lnk'); "
            "Write-Output (Join-Path $d 'Antigravity PC Control.lnk')",
        ],
        capture_output=True,
        text=True,
        timeout=10,
        check=True,
    )
    sc_lines = [line.strip() for line in sc_proc.stdout.splitlines() if line.strip()]
    assert len(sc_lines) == 2
    kumari_lnk, legacy_lnk = Path(sc_lines[0]), Path(sc_lines[1])
    assert kumari_lnk.exists(), f"Missing Desktop shortcut: {kumari_lnk}"
    assert not legacy_lnk.exists(), f"Legacy shortcut should be removed: {legacy_lnk}"

    py_exe = COMPANION_DIR / ".venv" / "Scripts" / "python.exe"
    app_py = COMPANION_DIR / "app.py"

    # 1. Health check CLI
    chk = subprocess.run(
        [str(py_exe), str(app_py), "--check"],
        capture_output=True,
        text=True,
        timeout=20,
        check=True,
    )
    report = json.loads(chk.stdout)
    assert report["ok"] is True
    assert report["bridge"]["healthy"] is True
    assert report["speech"]["offline_ready"] is True

    # 2. Live Kumari Siri Aura UI + pystray + hotkey + STT GUI startup smoke test
    ui = subprocess.run(
        [str(py_exe), str(app_py), "--smoke-ui", "1500"],
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert ui.returncode == 0, f"UI smoke test failed: stderr={ui.stderr}\nstdout={ui.stdout}"
