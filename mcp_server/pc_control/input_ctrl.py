"""DPI-clamped mouse and layout-independent Unicode keyboard control with PyAutoGUI failsafe integration."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import time
from typing import Any

import pyautogui

from pc_control.dpi import clamp_mouse_target, get_virtual_screen_bounds
from pc_control.safety import EmergencyStopError, SafetyGuard, normalize_key_name, parse_hotkey_tokens

# Enforce PyAutoGUI emergency corner failsafe and stable inter-event pacing.
pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.05

WHEEL_DELTA = 120
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_HWHEEL = 0x01000

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

ULONG_PTR = ctypes.c_size_t


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class _HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", _MOUSEINPUT),
        ("ki", _KEYBDINPUT),
        ("hi", _HARDWAREINPUT),
    ]


class _INPUT(ctypes.Structure):
    _fields_ = [
        ("type", wintypes.DWORD),
        ("union", _INPUT_UNION),
    ]


# Map normalized key tokens to PyAutoGUI key names
_PYAUTOGUI_KEY_MAP: dict[str, str] = {
    "win": "winleft",
    "ctrl": "ctrl",
    "alt": "alt",
    "shift": "shift",
    "esc": "esc",
    "enter": "enter",
    "delete": "delete",
    "pageup": "pageup",
    "pgup": "pageup",
    "pagedown": "pagedown",
    "pgdn": "pagedown",
    "arrowup": "up",
    "arrowdown": "down",
    "arrowleft": "left",
    "arrowright": "right",
    "spacebar": "space",
}


def _to_pyautogui_key(token: str) -> str:
    norm = normalize_key_name(token)
    key = _PYAUTOGUI_KEY_MAP.get(norm, norm)
    if key not in pyautogui.KEYBOARD_KEYS:
        raise ValueError(
            f"Unsupported key name {token!r} (normalized: {key!r}). "
            "Use standard names like 'enter', 'tab', 'esc', 'backspace', 'delete', 'up', 'down', 'f1'..'f12', 'ctrl', 'alt', 'shift', 'win'."
        )
    return key


def _send_unicode_text(text: str, interval: float = 0.005) -> int:
    """Inject arbitrary Unicode text via Win32 `SendInput(KEYEVENTF_UNICODE)` without touching the clipboard."""
    send_input = ctypes.windll.user32.SendInput
    send_input.argtypes = [wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int]
    send_input.restype = wintypes.UINT

    normalized_text = text.replace("\r\n", "\n").replace("\r", "\n")
    sent_chars = 0
    delay = max(0.0, min(float(interval), 0.2))

    for ch in normalized_text:
        if ch == "\n":
            pyautogui.press("enter")
            sent_chars += 1
        elif ch == "\t":
            pyautogui.press("tab")
            sent_chars += 1
        else:
            # Encode to UTF-16LE code units so BMP characters and emoji surrogate pairs both send cleanly
            utf16_bytes = ch.encode("utf-16-le")
            code_units = [
                int.from_bytes(utf16_bytes[i : i + 2], "little")
                for i in range(0, len(utf16_bytes), 2)
            ]
            events = (_INPUT * (len(code_units) * 2))()
            idx = 0
            for unit in code_units:
                events[idx].type = INPUT_KEYBOARD
                events[idx].union.ki = _KEYBDINPUT(0, unit, KEYEVENTF_UNICODE, 0, 0)
                idx += 1
            for unit in code_units:
                events[idx].type = INPUT_KEYBOARD
                events[idx].union.ki = _KEYBDINPUT(0, unit, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, 0)
                idx += 1

            dispatched = send_input(len(events), events, ctypes.sizeof(_INPUT))
            if dispatched == 0:
                raise OSError(f"Win32 SendInput failed while typing character U+{ord(ch):04X}.")
            sent_chars += 1

        if delay > 0:
            time.sleep(delay)

    return sent_chars


def _wrap_failsafe(exc: pyautogui.FailSafeException, safety_guard: SafetyGuard | None) -> EmergencyStopError:
    if safety_guard is not None:
        safety_guard.trigger_emergency_stop(
            source="pyautogui_corner_failsafe",
            reason=f"PyAutoGUI corner failsafe triggered: {exc}",
        )
    return EmergencyStopError(
        "PyAutoGUI screen-corner failsafe triggered! Emergency stop flag has been activated. "
        "Clear via safety_control(action='clear_stop') when ready to resume."
    )


def execute_mouse_action(
    action: str,
    x: int | None = None,
    y: int | None = None,
    end_x: int | None = None,
    end_y: int | None = None,
    button: str = "left",
    scroll_amount: int = 0,
    scroll_direction: str = "vertical",
    duration: float = 0.12,
    safety_guard: SafetyGuard | None = None,
) -> dict[str, Any]:
    """Execute a DPI-accurate, virtual-screen-clamped mouse operation."""
    norm_action = (action or "").strip().lower()
    valid_actions = ("move", "click", "double_click", "right_click", "middle_click", "drag", "scroll")
    if norm_action not in valid_actions:
        raise ValueError(
            f"Unsupported mouse_action {action!r}. Expected one of: {', '.join(valid_actions)}"
        )

    norm_btn = (button or "left").strip().lower()
    if norm_btn not in ("left", "right", "middle"):
        raise ValueError(f"Invalid mouse button {button!r}. Expected 'left', 'right', or 'middle'.")

    move_dur = max(0.0, min(float(duration), 3.0))
    vs = get_virtual_screen_bounds()

    target_xy: tuple[int, int] | None = None
    was_clamped = False
    if x is not None or y is not None:
        if x is None or y is None:
            raise ValueError("Both `x` and `y` must be provided together when specifying mouse coordinates.")
        cx, cy = clamp_mouse_target(int(x), int(y), vs)
        was_clamped = (cx != int(x)) or (cy != int(y))
        target_xy = (cx, cy)
    elif norm_action == "move":
        raise ValueError("mouse_action(action='move') requires `x` and `y` coordinates.")

    try:
        if norm_action == "move":
            assert target_xy is not None
            pyautogui.moveTo(target_xy[0], target_xy[1], duration=move_dur)

        elif norm_action == "click":
            if target_xy is not None:
                pyautogui.click(x=target_xy[0], y=target_xy[1], button=norm_btn, duration=move_dur)
            else:
                pyautogui.click(button=norm_btn)

        elif norm_action == "double_click":
            if target_xy is not None:
                pyautogui.doubleClick(x=target_xy[0], y=target_xy[1], button=norm_btn, duration=move_dur)
            else:
                pyautogui.doubleClick(button=norm_btn)

        elif norm_action == "right_click":
            if target_xy is not None:
                pyautogui.rightClick(x=target_xy[0], y=target_xy[1], duration=move_dur)
            else:
                pyautogui.rightClick()

        elif norm_action == "middle_click":
            if target_xy is not None:
                pyautogui.middleClick(x=target_xy[0], y=target_xy[1], duration=move_dur)
            else:
                pyautogui.middleClick()

        elif norm_action == "drag":
            if end_x is None or end_y is None:
                raise ValueError("mouse_action(action='drag') requires `end_x` and `end_y` destination coordinates.")
            end_cx, end_cy = clamp_mouse_target(int(end_x), int(end_y), vs)
            end_clamped = (end_cx != int(end_x)) or (end_cy != int(end_y))
            if target_xy is not None:
                pyautogui.moveTo(target_xy[0], target_xy[1], duration=min(0.1, move_dur))
            pyautogui.dragTo(end_cx, end_cy, duration=max(0.15, move_dur), button=norm_btn)
            cur_x, cur_y = pyautogui.position()
            return {
                "action": "drag",
                "button": norm_btn,
                "start": {"x": target_xy[0], "y": target_xy[1]} if target_xy else None,
                "end": {"x": end_cx, "y": end_cy},
                "clamped": was_clamped or end_clamped,
                "cursor": {"x": int(cur_x), "y": int(cur_y)},
            }

        elif norm_action == "scroll":
            if scroll_amount == 0:
                raise ValueError("mouse_action(action='scroll') requires a non-zero `scroll_amount` (positive=up/right, negative=down/left).")
            direction = (scroll_direction or "vertical").strip().lower()
            if direction not in ("vertical", "horizontal"):
                raise ValueError(f"Invalid scroll_direction {scroll_direction!r}. Expected 'vertical' or 'horizontal'.")

            if target_xy is not None:
                pyautogui.moveTo(target_xy[0], target_xy[1], duration=min(0.1, move_dur))

            # Check corner failsafe right before raw Win32 mouse_event wheel dispatch
            pyautogui._failSafeCheck()
            amt = int(scroll_amount)
            wheel_delta = amt * WHEEL_DELTA if abs(amt) < WHEEL_DELTA else amt
            flag = MOUSEEVENTF_WHEEL if direction == "vertical" else MOUSEEVENTF_HWHEEL
            ctypes.windll.user32.mouse_event(flag, 0, 0, ctypes.c_ulong(wheel_delta & 0xFFFFFFFF), 0)
            cur_x, cur_y = pyautogui.position()
            return {
                "action": "scroll",
                "scroll_direction": direction,
                "scroll_amount": amt,
                "win32_wheel_delta": wheel_delta,
                "clamped": was_clamped,
                "cursor": {"x": int(cur_x), "y": int(cur_y)},
            }

    except pyautogui.FailSafeException as exc:
        raise _wrap_failsafe(exc, safety_guard) from exc

    cur_x, cur_y = pyautogui.position()
    return {
        "action": norm_action,
        "button": norm_btn,
        "requested": {"x": x, "y": y} if x is not None and y is not None else None,
        "target": {"x": target_xy[0], "y": target_xy[1]} if target_xy else None,
        "clamped": was_clamped,
        "cursor": {"x": int(cur_x), "y": int(cur_y)},
    }


def execute_keyboard_action(
    action: str,
    text: str | None = None,
    key: str | None = None,
    keys: list[str] | str | None = None,
    presses: int = 1,
    interval: float = 0.01,
    press_enter: bool = False,
    safety_guard: SafetyGuard | None = None,
) -> dict[str, Any]:
    """Execute Unicode text typing, single key presses, or multi-key hotkeys."""
    norm_action = (action or "").strip().lower()
    valid_actions = ("type_text", "press_key", "hotkey")
    if norm_action not in valid_actions:
        raise ValueError(
            f"Unsupported keyboard_action {action!r}. Expected one of: {', '.join(valid_actions)}"
        )

    try:
        if norm_action == "type_text":
            if text is None or text == "":
                raise ValueError("keyboard_action(action='type_text') requires a non-empty `text` string.")
            pyautogui._failSafeCheck()
            count = _send_unicode_text(text, interval=interval)
            if press_enter:
                pyautogui.press("enter")
            return {
                "action": "type_text",
                "characters_typed": count,
                "press_enter": bool(press_enter),
            }

        if norm_action == "press_key":
            target_key = key or (keys if isinstance(keys, str) else None)
            if not target_key:
                raise ValueError("keyboard_action(action='press_key') requires `key` (e.g. 'enter', 'tab', 'esc').")
            mapped = _to_pyautogui_key(target_key)
            clamped_presses = max(1, min(int(presses), 50))
            pyautogui.press(mapped, presses=clamped_presses, interval=max(0.01, min(float(interval), 0.5)))
            return {
                "action": "press_key",
                "key": mapped,
                "presses": clamped_presses,
            }

        # norm_action == "hotkey"
        raw_hotkey = keys if keys is not None else key
        if not raw_hotkey:
            raise ValueError("keyboard_action(action='hotkey') requires `keys` (e.g. ['ctrl', 'c'] or 'ctrl+s').")
        tokens = parse_hotkey_tokens(raw_hotkey)
        if not tokens:
            raise ValueError("keyboard_action(action='hotkey') received empty key sequence.")
        mapped_keys = [_to_pyautogui_key(tok) for tok in tokens]
        pyautogui.hotkey(*mapped_keys, interval=0.02)
        return {
            "action": "hotkey",
            "keys": mapped_keys,
        }

    except pyautogui.FailSafeException as exc:
        raise _wrap_failsafe(exc, safety_guard) from exc
