"""Schema validation and tool-level guardrail dispatch tests against `server.mcp`."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
import pytest

from mcp.server.fastmcp.exceptions import ToolError
import server
from pc_control.safety import SafetyGuard


EXPECTED_TOOLS = {
    "take_screenshot",
    "inspect_ui",
    "mouse_action",
    "keyboard_action",
    "window_manage",
    "launch_app",
    "system_control",
    "safety_control",
}


def test_all_eight_tools_registered_with_valid_json_schemas() -> None:
    tools = asyncio.run(server.mcp.list_tools())
    names = {t.name for t in tools}
    assert names == EXPECTED_TOOLS

    by_name = {t.name: t for t in tools}
    assert "action" in by_name["mouse_action"].inputSchema["properties"]
    assert "action" in by_name["mouse_action"].inputSchema["required"]
    assert "target" in by_name["launch_app"].inputSchema["required"]
    assert "annotate_ui" in by_name["take_screenshot"].inputSchema["properties"]
    assert "confirm" in by_name["keyboard_action"].inputSchema["properties"]
    assert "confirm" in by_name["window_manage"].inputSchema["properties"]
    assert "confirm" in by_name["system_control"].inputSchema["properties"]


def test_invalid_schema_arguments_rejected(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    guard = SafetyGuard(
        initial_mode="standard",
        stop_flag_path=tmp_path / "STOP.flag",
        audit_log_path=tmp_path / "actions.jsonl",
        enable_esc_poll=False,
    )
    monkeypatch.setattr(server, "safety_guard", guard)

    # Invalid literal action rejected by Pydantic schema validation
    with pytest.raises(ToolError):
        asyncio.run(server.mcp.call_tool("mouse_action", {"action": "teleport", "x": 10, "y": 10}))

    # Missing required `target` on launch_app rejected
    with pytest.raises(ToolError):
        asyncio.run(server.mcp.call_tool("launch_app", {}))


def test_tool_level_sensitive_confirm_and_emergency_stop(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    guard = SafetyGuard(
        initial_mode="standard",
        stop_flag_path=tmp_path / "STOP.flag",
        audit_log_path=tmp_path / "actions.jsonl",
        enable_esc_poll=False,
    )
    monkeypatch.setattr(server, "safety_guard", guard)

    # Destructive Alt+F4 blocked without confirm=True before touching keyboard
    with pytest.raises(ToolError, match="confirm=True"):
        asyncio.run(server.mcp.call_tool("keyboard_action", {"action": "hotkey", "keys": "alt+f4"}))

    # Closing window blocked without confirm=True before touching Win32
    with pytest.raises(ToolError, match="confirm=True"):
        asyncio.run(server.mcp.call_tool("window_manage", {"action": "close", "title": "NonExistent"}))

    # Locking screen blocked without confirm=True
    with pytest.raises(ToolError, match="confirm=True"):
        asyncio.run(server.mcp.call_tool("system_control", {"action": "lock_screen"}))

    # Shell injection in launch_app blocked
    with pytest.raises(ToolError, match="blocked"):
        asyncio.run(server.mcp.call_tool("launch_app", {"target": "powershell -enc AAA"}))

    # Trigger emergency stop via safety_control tool and verify mouse_action is halted
    res_stop = asyncio.run(server.mcp.call_tool("safety_control", {"action": "trigger_stop", "reason": "unit_test"}))
    stop_payload = json.loads(res_stop[0].text)
    assert stop_payload["emergency_stop"]["active"] is True

    with pytest.raises(ToolError, match="EMERGENCY STOP IS ACTIVE"):
        asyncio.run(server.mcp.call_tool("mouse_action", {"action": "move", "x": 300, "y": 300}))

    res_clear = asyncio.run(server.mcp.call_tool("safety_control", {"action": "clear_stop"}))
    clear_payload = json.loads(res_clear[0].text)
    assert clear_payload["emergency_stop"]["active"] is False

    # Agent CANNOT self-escalate safety mode above ceiling ('standard' -> 'permissive')
    with pytest.raises(ToolError, match="Cannot escalate safety mode"):
        asyncio.run(server.mcp.call_tool("safety_control", {"action": "set_mode", "mode": "permissive"}))

    # Agent CAN tighten to 'read_only' and restore back to 'standard' ceiling
    res_ro = asyncio.run(server.mcp.call_tool("safety_control", {"action": "set_mode", "mode": "read_only"}))
    assert json.loads(res_ro[0].text)["safety_mode"] == "read_only"
    res_std = asyncio.run(server.mcp.call_tool("safety_control", {"action": "set_mode", "mode": "standard"}))
    assert json.loads(res_std[0].text)["safety_mode"] == "standard"

    # Agent CANNOT clear a user/companion-initiated emergency stop
    guard.trigger_emergency_stop(source="companion_bar", reason="User pressed STOP")
    with pytest.raises(ToolError, match="cannot be cleared by the agent"):
        asyncio.run(server.mcp.call_tool("safety_control", {"action": "clear_stop"}))
    guard.clear_emergency_stop()

    # Superset destructive hotkeys (e.g., alt+shift+f4) are still gated by confirm=True
    with pytest.raises(ToolError, match="confirm=True"):
        asyncio.run(server.mcp.call_tool("keyboard_action", {"action": "hotkey", "keys": "alt+shift+f4"}))
