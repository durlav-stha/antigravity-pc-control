"""Thread-safe Windows UI Automation (UIA) inspector returning interactive controls and physical screen coordinates."""

from __future__ import annotations

import time
from typing import Any

import uiautomation as auto

from pc_control.dpi import get_virtual_screen_bounds
from pc_control.windows import resolve_target_window

# Silence uiautomation file/stdout logging so MCP stdio JSON-RPC is never polluted.
auto.Logger.SetLogFile("")
auto.Logger.Write = lambda *_args, **_kwargs: None  # type: ignore[assignment]
auto.Logger.ColorfullyWrite = lambda *_args, **_kwargs: None  # type: ignore[assignment]

INTERACTIVE_CONTROL_TYPES = frozenset(
    {
        "ButtonControl",
        "CheckBoxControl",
        "ComboBoxControl",
        "DataItemControl",
        "DocumentControl",
        "EditControl",
        "HyperlinkControl",
        "ListItemControl",
        "MenuBarControl",
        "MenuItemControl",
        "RadioButtonControl",
        "SliderControl",
        "SpinnerControl",
        "SplitButtonControl",
        "TabItemControl",
        "TreeItemControl",
    }
)


def _safe_str(getter: Any, max_len: int = 160) -> str:
    try:
        val = getter() if callable(getter) else getter
        if val is None:
            return ""
        text = str(val).strip()
        if len(text) > max_len:
            return f"{text[:max_len]}..."
        return text
    except Exception:
        return ""


def _extract_value_and_states(ctrl: Any, control_type: str) -> tuple[str, list[str]]:
    states: list[str] = []
    value = ""

    try:
        if ctrl.IsEnabled:
            states.append("enabled")
        else:
            states.append("disabled")
    except Exception:
        pass

    try:
        if ctrl.HasKeyboardFocus:
            states.append("focused")
        elif ctrl.IsKeyboardFocusable:
            states.append("focusable")
    except Exception:
        pass

    if control_type in ("CheckBoxControl", "RadioButtonControl", "ButtonControl", "MenuItemControl"):
        try:
            toggle = ctrl.GetTogglePattern()
            if toggle is not None:
                t_state = toggle.ToggleState
                if t_state == 1:
                    states.append("checked")
                elif t_state == 2:
                    states.append("indeterminate")
        except Exception:
            pass

    if control_type in ("RadioButtonControl", "TabItemControl", "ListItemControl", "TreeItemControl"):
        try:
            sel = ctrl.GetSelectionItemPattern()
            if sel is not None and sel.IsSelected:
                states.append("selected")
        except Exception:
            pass

    if control_type in ("EditControl", "ComboBoxControl", "SliderControl", "SpinnerControl", "DocumentControl"):
        try:
            vp = ctrl.GetValuePattern()
            if vp is not None:
                value = _safe_str(lambda: vp.Value, max_len=120)
                if vp.IsReadOnly:
                    states.append("readonly")
        except Exception:
            pass

    if control_type in ("ComboBoxControl", "MenuItemControl", "TreeItemControl"):
        try:
            ec = ctrl.GetExpandCollapsePattern()
            if ec is not None:
                ec_state = ec.ExpandCollapseState
                if ec_state == 1:
                    states.append("expanded")
                elif ec_state == 0:
                    states.append("collapsed")
        except Exception:
            pass

    return value, states


def inspect_window_ui(
    window_title: str | None = None,
    hwnd: int | None = None,
    max_depth: int = 16,
    max_elements: int = 80,
    interactive_only: bool = True,
    filter_text: str | None = None,
    timeout_seconds: float = 4.0,
) -> dict[str, Any]:
    """Inspect the Windows UI Automation tree of the active or specified window.

    Returns compact, DPI-accurate physical-pixel bounding boxes and click centers.
    Thread-safe: initializes COM for the calling worker thread via `UIAutomationInitializerInThread`.
    """
    clamped_depth = max(1, min(int(max_depth), 35))
    clamped_max = max(1, min(int(max_elements), 250))
    needle = (filter_text or "").strip().lower()

    target_win = resolve_target_window(hwnd=hwnd, title=window_title, fallback_to_active=True)
    target_hwnd = int(target_win["hwnd"])
    vs = get_virtual_screen_bounds()

    elements: list[dict[str, Any]] = []
    truncated = False
    timed_out = False
    visited_count = 0
    deadline = time.monotonic() + max(0.5, float(timeout_seconds))

    with auto.UIAutomationInitializerInThread():
        auto.SetGlobalSearchTimeout(1.5)
        root_ctrl = auto.ControlFromHandle(target_hwnd)
        if root_ctrl is None:
            raise RuntimeError(f"Could not bind UIAutomation ControlFromHandle for hwnd={target_hwnd}.")

        # Iterative DFS stack preserving visual top-to-bottom / left-to-right tree order
        stack: list[tuple[Any, int]] = []
        try:
            root_children = root_ctrl.GetChildren() or []
        except Exception:
            root_children = []

        for child in reversed(root_children):
            stack.append((child, 1))

        seen_signatures: set[tuple[str, str, int, int, int, int]] = set()

        while stack:
            if time.monotonic() > deadline:
                timed_out = True
                break
            if len(elements) >= clamped_max:
                truncated = True
                break

            ctrl, depth = stack.pop()
            visited_count += 1

            try:
                control_type = str(ctrl.ControlTypeName or "")
            except Exception:
                continue

            # Enqueue children first if within depth limit (even if container Pane/Group itself isn't interactive)
            if depth < clamped_depth:
                try:
                    children = ctrl.GetChildren()
                    if children:
                        for child in reversed(children):
                            stack.append((child, depth + 1))
                except Exception:
                    pass

            try:
                if ctrl.IsOffscreen:
                    continue
            except Exception:
                pass

            try:
                rect = ctrl.BoundingRectangle
                left = int(rect.left)
                top = int(rect.top)
                right = int(rect.right)
                bottom = int(rect.bottom)
            except Exception:
                continue

            width = right - left
            height = bottom - top
            if width <= 2 or height <= 2:
                continue

            # Reject bogus off-desktop rects
            if right <= vs.left or left >= vs.right or bottom <= vs.top or top >= vs.bottom:
                continue

            name = _safe_str(lambda: ctrl.Name, max_len=140)
            automation_id = _safe_str(lambda: ctrl.AutomationId, max_len=80)

            is_interactive_type = control_type in INTERACTIVE_CONTROL_TYPES
            if interactive_only and not is_interactive_type:
                # Keep custom controls only if keyboard-focusable and named
                is_custom_clickable = False
                if control_type == "CustomControl" and (name or automation_id):
                    try:
                        is_custom_clickable = bool(ctrl.IsKeyboardFocusable)
                    except Exception:
                        is_custom_clickable = False
                if not is_custom_clickable:
                    continue
            elif not interactive_only:
                if not is_interactive_type and not name and not automation_id:
                    continue

            value, states = _extract_value_and_states(ctrl, control_type)

            if needle:
                haystack = f"{name} {control_type} {automation_id} {value}".lower()
                if needle not in haystack:
                    continue

            short_type = control_type[:-7] if control_type.endswith("Control") else control_type
            sig = (short_type, name, left, top, width, height)
            if sig in seen_signatures:
                continue
            seen_signatures.add(sig)

            center_x = left + (width // 2)
            center_y = top + (height // 2)

            elements.append(
                {
                    "id": len(elements) + 1,
                    "name": name,
                    "control_type": short_type,
                    "automation_id": automation_id,
                    "value": value,
                    "states": states,
                    "bounds": {
                        "left": left,
                        "top": top,
                        "right": right,
                        "bottom": bottom,
                        "width": width,
                        "height": height,
                    },
                    "center": {
                        "x": center_x,
                        "y": center_y,
                    },
                    "depth": depth,
                }
            )

    result_payload: dict[str, Any] = {
        "window": target_win,
        "coordinate_space": "physical_screen_pixels",
        "element_count": len(elements),
        "visited_nodes": visited_count,
        "truncated": truncated,
        "timed_out": timed_out,
        "elements": elements,
    }
    if target_win.get("state") == "minimized" and not elements:
        result_payload["note"] = (
            "Target window is currently minimized off-screen. "
            "Restore or focus it first via window_manage(action='focus', ...) to inspect on-screen UI elements."
        )
    return result_payload
