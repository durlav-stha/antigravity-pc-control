"""Kumari (`pc-control` MCP) — Universal Windows 11 Desktop Control MCP Server (stdio transport).

CLI Entrypoints:
    kumari-mcp
    uvx --from git+https://github.com/durlav-stha/antigravity-pc-control kumari-mcp
    python -m pc_control.mcp_app
    python mcp_server/server.py
"""

from __future__ import annotations

import inspect
import json
import logging
import sys
from typing import Any, Literal

# Route all diagnostics strictly to stderr so MCP JSON-RPC stdout remains pure.
logging.basicConfig(
    level=logging.WARNING,
    stream=sys.stderr,
    format="[pc-control-mcp] %(levelname)s: %(message)s",
)

# CRITICAL: Enable Windows 11 Per-Monitor DPI V2 awareness BEFORE importing GUI/screen libraries.
from pc_control.dpi import enable_dpi_awareness  # noqa: E402

_ACTIVE_DPI_MODE = enable_dpi_awareness()

try:
    from mcp.server.fastmcp import FastMCP  # noqa: E402
except ImportError:  # pragma: no cover - MCP SDK 2.x compatibility fallback
    from mcp.server.mcpserver import MCPServer as FastMCP  # type: ignore[no-redef]  # noqa: E402

from mcp.types import ImageContent, TextContent  # noqa: E402

from pc_control.input_ctrl import execute_keyboard_action, execute_mouse_action  # noqa: E402
from pc_control.launcher import launch_target  # noqa: E402
from pc_control.safety import (  # noqa: E402
    SafetyError,
    SafetyGuard,
    SafetyMode,
    check_sensitive_hotkey,
    validate_launch_target,
)
from pc_control.screen import capture_screenshot, encode_image_base64  # noqa: E402
from pc_control.system_ctrl import (  # noqa: E402
    READ_ONLY_SYSTEM_ACTIONS,
    execute_system_control,
)
from pc_control.uia import inspect_window_ui  # noqa: E402
from pc_control.windows import manage_window  # noqa: E402

mcp = FastMCP(
    "pc-control",
    instructions=(
        "Kumari (pc-control MCP) — DPI-aware Windows 11 desktop control MCP server. "
        "Follow Observe (window_manage/system_control) -> Inspect UI (inspect_ui or take_screenshot) "
        "-> Act (mouse_action/keyboard_action) -> Verify. "
        "All coordinates are 1:1 physical screen pixels. Sensitive actions require confirm=True in standard mode."
    ),
)

safety_guard = SafetyGuard()

_SUPPORTS_STRUCTURED_FLAG = "structured_output" in inspect.signature(mcp.tool).parameters


def _register_tool(**kwargs: Any) -> Any:
    if _SUPPORTS_STRUCTURED_FLAG and "structured_output" not in kwargs:
        kwargs["structured_output"] = False
    return mcp.tool(**kwargs)


def _json_response(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False)


@_register_tool()
def take_screenshot(
    target: Literal["full_screen", "monitor", "window", "active_window"] = "full_screen",
    monitor: int | None = None,
    window_title: str | None = None,
    hwnd: int | None = None,
    max_width: int | None = 1600,
    scale: float | None = None,
    annotate_ui: bool = False,
    max_annotated_elements: int = 50,
    image_format: Literal["png", "jpeg"] = "png",
    save_path: str | None = None,
) -> list[TextContent | ImageContent]:
    """Capture a DPI-aware screenshot of the full desktop, a specific monitor, or a window.

    Returns coordinate metadata (`capture_region`, `scale_factor`, `monitors`) plus the image.
    Set `annotate_ui=True` to overlay numbered badges on interactive controls and receive
    exact 1:1 physical screen click centers (`annotated_elements[*].center`).
    """
    call_args = {
        "target": target,
        "monitor": monitor,
        "window_title": window_title,
        "hwnd": hwnd,
        "max_width": max_width,
        "scale": scale,
        "annotate_ui": annotate_ui,
        "image_format": image_format,
        "save_path": save_path,
    }
    try:
        metadata, image_bytes, mime_type = capture_screenshot(
            target=target,
            monitor=monitor,
            window_title=window_title,
            hwnd=hwnd,
            max_width=max_width,
            scale=scale,
            annotate_ui=annotate_ui,
            max_annotated_elements=max_annotated_elements,
            image_format=image_format,
            save_path=save_path,
        )
        safety_guard.log_action(
            tool="take_screenshot",
            args=call_args,
            status="ok",
            detail=(
                f"Captured {metadata['target']} "
                f"({metadata['capture_region']['width']}x{metadata['capture_region']['height']} -> "
                f"{metadata['image_dimensions']['width']}x{metadata['image_dimensions']['height']})"
            ),
        )
        return [
            TextContent(type="text", text=_json_response(metadata)),
            ImageContent(type="image", data=encode_image_base64(image_bytes), mimeType=mime_type),
        ]
    except Exception as exc:
        safety_guard.log_action(tool="take_screenshot", args=call_args, status="error", detail=str(exc))
        raise


@_register_tool()
def inspect_ui(
    window_title: str | None = None,
    hwnd: int | None = None,
    max_depth: int = 16,
    max_elements: int = 80,
    interactive_only: bool = True,
    filter_text: str | None = None,
) -> str:
    """Inspect the Windows UI Automation tree of the active or named window.

    Returns interactive elements (buttons, inputs, tabs, menus, links) with names, types,
    states, exact physical-pixel bounding boxes, and 1:1 screen click `center` (`x`, `y`).
    Prefer `inspect_ui` before `mouse_action` so clicks hit exact control centers without guessing.
    """
    call_args = {
        "window_title": window_title,
        "hwnd": hwnd,
        "max_depth": max_depth,
        "max_elements": max_elements,
        "interactive_only": interactive_only,
        "filter_text": filter_text,
    }
    try:
        result = inspect_window_ui(
            window_title=window_title,
            hwnd=hwnd,
            max_depth=max_depth,
            max_elements=max_elements,
            interactive_only=interactive_only,
            filter_text=filter_text,
        )
        safety_guard.log_action(
            tool="inspect_ui",
            args=call_args,
            status="ok",
            detail=f"Found {result['element_count']} elements in {result['window']['title']!r}",
        )
        return _json_response(result)
    except Exception as exc:
        safety_guard.log_action(tool="inspect_ui", args=call_args, status="error", detail=str(exc))
        raise


@_register_tool()
def mouse_action(
    action: Literal["move", "click", "double_click", "right_click", "middle_click", "drag", "scroll"],
    x: int | None = None,
    y: int | None = None,
    end_x: int | None = None,
    end_y: int | None = None,
    button: Literal["left", "right", "middle"] = "left",
    scroll_amount: int = 0,
    scroll_direction: Literal["vertical", "horizontal"] = "vertical",
    duration: float = 0.12,
) -> str:
    """Perform a DPI-accurate mouse move, click, double_click, right_click, middle_click, drag, or scroll.

    Coordinates `(x, y)` must be in physical screen pixels (as returned by `inspect_ui` or
    `take_screenshot`) and are automatically clamped to the virtual desktop bounds.
    """
    call_args = {
        "action": action,
        "x": x,
        "y": y,
        "end_x": end_x,
        "end_y": end_y,
        "button": button,
        "scroll_amount": scroll_amount,
        "scroll_direction": scroll_direction,
        "duration": duration,
    }
    safety_guard.authorize("mouse_action", call_args, is_mutation=True)
    try:
        result = execute_mouse_action(
            action=action,
            x=x,
            y=y,
            end_x=end_x,
            end_y=end_y,
            button=button,
            scroll_amount=scroll_amount,
            scroll_direction=scroll_direction,
            duration=duration,
            safety_guard=safety_guard,
        )
        safety_guard.log_action(
            tool="mouse_action",
            args=call_args,
            status="ok",
            detail=f"{action} completed at cursor={result['cursor']}",
        )
        return _json_response(result)
    except SafetyError:
        raise
    except Exception as exc:
        safety_guard.log_action(tool="mouse_action", args=call_args, status="error", detail=str(exc))
        raise


@_register_tool()
def keyboard_action(
    action: Literal["type_text", "press_key", "hotkey"],
    text: str | None = None,
    key: str | None = None,
    keys: list[str] | str | None = None,
    presses: int = 1,
    interval: float = 0.01,
    press_enter: bool = False,
    confirm: bool = False,
) -> str:
    """Type full Unicode text (`type_text`), tap a single key (`press_key`), or press a shortcut (`hotkey`).

    Destructive or privileged hotkeys (e.g., `alt+f4`, `ctrl+w`, `win+r`, `win+l`, `shift+delete`)
    require `confirm=True` when safety mode is `standard`.
    """
    call_args = {
        "action": action,
        "text": text,
        "key": key,
        "keys": keys,
        "presses": presses,
        "press_enter": press_enter,
        "confirm": confirm,
    }
    norm_action = (action or "").strip().lower()
    is_sens = False
    sens_reason = ""
    if norm_action in ("hotkey", "press_key"):
        candidate = keys if keys is not None else (key or "")
        if candidate:
            is_sens, sens_reason = check_sensitive_hotkey(candidate)

    safety_guard.authorize(
        "keyboard_action",
        call_args,
        is_mutation=True,
        is_sensitive=is_sens,
        sensitive_reason=sens_reason,
        confirm=confirm,
    )
    try:
        result = execute_keyboard_action(
            action=action,
            text=text,
            key=key,
            keys=keys,
            presses=presses,
            interval=interval,
            press_enter=press_enter,
            safety_guard=safety_guard,
        )
        safety_guard.log_action(
            tool="keyboard_action",
            args=call_args,
            status="ok",
            detail=f"{action} succeeded",
        )
        return _json_response(result)
    except SafetyError:
        raise
    except Exception as exc:
        safety_guard.log_action(tool="keyboard_action", args=call_args, status="error", detail=str(exc))
        raise


@_register_tool()
def window_manage(
    action: Literal["list", "focus", "minimize", "maximize", "restore", "close", "move_resize"],
    title: str | None = None,
    window_title: str | None = None,
    hwnd: int | None = None,
    x: int | None = None,
    y: int | None = None,
    width: int | None = None,
    height: int | None = None,
    include_minimized: bool = True,
    confirm: bool = False,
) -> str:
    """List open Windows 11 windows or focus, minimize, maximize, restore, close, or move_resize a window.

    Target a window by `hwnd` or case-insensitive `title` / `window_title` substring.
    `action='close'` requires `confirm=True` when safety mode is `standard`.
    """
    effective_title = title if title is not None else window_title
    norm_action = (action or "").strip().lower()
    call_args = {
        "action": action,
        "title": effective_title,
        "hwnd": hwnd,
        "x": x,
        "y": y,
        "width": width,
        "height": height,
        "include_minimized": include_minimized,
        "confirm": confirm,
    }
    is_mutation = norm_action != "list"
    is_sensitive = norm_action == "close"
    sens_reason = "Closing an application window may discard unsaved changes" if is_sensitive else ""

    safety_guard.authorize(
        "window_manage",
        call_args,
        is_mutation=is_mutation,
        is_sensitive=is_sensitive,
        sensitive_reason=sens_reason,
        confirm=confirm,
    )
    try:
        result = manage_window(
            action=action,
            hwnd=hwnd,
            title=effective_title,
            x=x,
            y=y,
            width=width,
            height=height,
            include_minimized=include_minimized,
        )
        safety_guard.log_action(
            tool="window_manage",
            args=call_args,
            status="ok",
            detail=f"window_manage({norm_action}) succeeded",
        )
        return _json_response(result)
    except SafetyError:
        raise
    except Exception as exc:
        safety_guard.log_action(tool="window_manage", args=call_args, status="error", detail=str(exc))
        raise


@_register_tool()
def launch_app(
    target: str,
    args: list[str] | None = None,
    confirm: bool = False,
) -> str:
    """Safely open an installed Windows application, existing file/folder path, or `http(s)://` URL.

    Blocks shell interpreters (`cmd`, `powershell`), script payloads, and destructive utilities.
    Passing custom CLI `args` to an `.exe` requires `confirm=True` in `standard` safety mode.
    """
    call_args = {"target": target, "args": args, "confirm": confirm}
    is_sens = bool(args)
    sens_reason = "Launching an executable with custom CLI arguments" if is_sens else ""

    safety_guard.authorize(
        "launch_app",
        call_args,
        is_mutation=True,
        is_sensitive=is_sens,
        sensitive_reason=sens_reason,
        confirm=confirm,
    )
    try:
        validate_launch_target(target, args)
        result = launch_target(target=target, args=args)
        safety_guard.log_action(
            tool="launch_app",
            args=call_args,
            status="ok",
            detail=f"Launched {result['kind']}: {result['target']}",
        )
        return _json_response(result)
    except SafetyError as exc:
        safety_guard.log_action(tool="launch_app", args=call_args, status="blocked_unsafe_target", detail=str(exc))
        raise
    except Exception as exc:
        safety_guard.log_action(tool="launch_app", args=call_args, status="error", detail=str(exc))
        raise


@_register_tool()
def system_control(
    action: Literal[
        "get_status",
        "status",
        "get_volume",
        "set_volume",
        "mute",
        "unmute",
        "toggle_mute",
        "set_mute",
        "media_key",
        "media_play_pause",
        "media_next",
        "media_prev",
        "media_stop",
        "get_clipboard",
        "set_clipboard",
        "lock_screen",
    ] = "get_status",
    volume_level: int | None = None,
    mute: bool | None = None,
    media_command: str | None = None,
    clipboard_text: str | None = None,
    confirm: bool = False,
) -> str:
    """Query laptop telemetry (battery/CPU/RAM/display/active window) or control audio, media, clipboard, and screen lock.

    `action='lock_screen'` requires `confirm=True` when safety mode is `standard`.
    """
    norm_action = (action or "get_status").strip().lower()
    call_args = {
        "action": action,
        "volume_level": volume_level,
        "mute": mute,
        "media_command": media_command,
        "clipboard_text": clipboard_text,
        "confirm": confirm,
    }
    is_mutation = norm_action not in READ_ONLY_SYSTEM_ACTIONS
    is_sensitive = norm_action == "lock_screen"
    sens_reason = "Locking the Windows workstation interrupts the user session" if is_sensitive else ""

    safety_guard.authorize(
        "system_control",
        call_args,
        is_mutation=is_mutation,
        is_sensitive=is_sensitive,
        sensitive_reason=sens_reason,
        confirm=confirm,
    )
    try:
        result = execute_system_control(
            action=norm_action,
            volume_level=volume_level,
            mute=mute,
            media_command=media_command,
            clipboard_text=clipboard_text,
        )
        if norm_action in ("status", "get_status"):
            result["status"]["safety"] = safety_guard.get_summary()
        safety_guard.log_action(
            tool="system_control",
            args=call_args,
            status="ok",
            detail=f"system_control({norm_action}) succeeded",
        )
        return _json_response(result)
    except SafetyError:
        raise
    except Exception as exc:
        safety_guard.log_action(tool="system_control", args=call_args, status="error", detail=str(exc))
        raise


@_register_tool()
def safety_control(
    action: Literal[
        "get_status",
        "status",
        "set_mode",
        "get_audit_log",
        "audit_log",
        "check_stop",
        "trigger_stop",
        "clear_stop",
    ] = "get_status",
    mode: SafetyMode | None = None,
    limit: int = 25,
    reason: str = "",
) -> str:
    """Manage PC-control safety guardrails: inspect/set safety mode, read JSONL audit logs, or check/trigger/clear emergency stop."""
    norm = (action or "get_status").strip().lower()

    if norm in ("get_status", "status"):
        return _json_response({"action": "get_status", **safety_guard.get_summary()})

    if norm == "set_mode":
        if not mode:
            raise ValueError("safety_control(action='set_mode') requires `mode` ('read_only', 'standard', or 'permissive').")
        prev_mode = safety_guard.mode
        updated = safety_guard.set_mode_from_agent(mode)
        safety_guard.log_action(
            tool="safety_control",
            args={"action": "set_mode", "mode": updated, "previous_mode": prev_mode},
            status="ok",
            detail=f"Safety mode changed {prev_mode} -> {updated}",
        )
        return _json_response(
            {
                "action": "set_mode",
                "previous_mode": prev_mode,
                "safety_mode": updated,
                "emergency_stop": safety_guard.get_stop_status(),
            }
        )

    if norm in ("get_audit_log", "audit_log"):
        entries = safety_guard.read_recent_logs(limit=limit)
        return _json_response(
            {
                "action": "get_audit_log",
                "audit_log_path": str(safety_guard.audit_log_path),
                "count": len(entries),
                "entries": entries,
            }
        )

    if norm == "check_stop":
        return _json_response({"action": "check_stop", "emergency_stop": safety_guard.get_stop_status()})

    if norm == "trigger_stop":
        tripped = safety_guard.trigger_emergency_stop(source="mcp_safety_control", reason=reason)
        return _json_response({"action": "trigger_stop", "emergency_stop": tripped})

    if norm == "clear_stop":
        cleared = safety_guard.clear_emergency_stop_from_agent()
        return _json_response({"action": "clear_stop", "emergency_stop": cleared})

    raise ValueError(
        f"Unsupported safety_control action {action!r}. Expected 'get_status', 'set_mode', "
        "'get_audit_log', 'check_stop', 'trigger_stop', or 'clear_stop'."
    )


def main() -> None:
    """Run the Kumari (`pc-control`) MCP server over stdio transport (supports `--version` / `--help`)."""
    if "--version" in sys.argv:
        print("kumari-mcp 2.0.0 (antigravity-pc-control)")
        return
    if "--help" in sys.argv or "-h" in sys.argv:
        print("Kumari (`pc-control` MCP) — Universal Windows 11 Desktop Control MCP Server (stdio)")
        print("Usage: kumari-mcp  (or: antigravity-pc-control; starts JSON-RPC MCP server over stdio)")
        return
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
