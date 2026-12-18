"""Windows 11 top-level window enumeration, lookup, focus, state, and geometry control."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from typing import Any

import psutil
import win32con
import win32gui
import win32process

from pc_control.dpi import clamp_point_to_bounds, get_virtual_screen_bounds

DWMWA_EXTENDED_FRAME_BOUNDS = 9
DWMWA_CLOAKED = 14

_SHELL_IGNORE_CLASSES = frozenset(
    {
        "Progman",
        "WorkerW",
        "Shell_TrayWnd",
        "Shell_SecondaryTrayWnd",
        "Windows.UI.Core.CoreWindow",
    }
)


def _is_window_cloaked(hwnd: int) -> bool:
    """Return True if Desktop Window Manager has cloaked this window (Win11 suspended UWP/shell views)."""
    cloaked = ctypes.c_int(0)
    try:
        hr = ctypes.windll.dwmapi.DwmGetWindowAttribute(
            wintypes.HWND(hwnd),
            ctypes.c_uint(DWMWA_CLOAKED),
            ctypes.byref(cloaked),
            ctypes.sizeof(cloaked),
        )
        return hr == 0 and cloaked.value != 0
    except (AttributeError, OSError):
        return False


def get_visible_window_rect(hwnd: int) -> dict[str, int]:
    """Return true physical-pixel visible bounds of `hwnd` (excluding invisible Win11 DWM drop-shadow margins)."""
    rect = wintypes.RECT()
    try:
        hr = ctypes.windll.dwmapi.DwmGetWindowAttribute(
            wintypes.HWND(hwnd),
            ctypes.c_uint(DWMWA_EXTENDED_FRAME_BOUNDS),
            ctypes.byref(rect),
            ctypes.sizeof(rect),
        )
        if hr == 0:
            left, top, right, bottom = int(rect.left), int(rect.top), int(rect.right), int(rect.bottom)
            return {
                "left": left,
                "top": top,
                "right": right,
                "bottom": bottom,
                "width": max(0, right - left),
                "height": max(0, bottom - top),
            }
    except (AttributeError, OSError):
        pass

    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    return {
        "left": int(left),
        "top": int(top),
        "right": int(right),
        "bottom": int(bottom),
        "width": max(0, int(right - left)),
        "height": max(0, int(bottom - top)),
    }


def _get_window_state(hwnd: int) -> str:
    if win32gui.IsIconic(hwnd):
        return "minimized"
    try:
        placement = win32gui.GetWindowPlacement(hwnd)
        if placement[1] == win32con.SW_SHOWMAXIMIZED:
            return "maximized"
    except Exception:
        pass
    return "normal"


def _get_process_name(pid: int) -> str:
    if pid <= 0:
        return ""
    try:
        return psutil.Process(pid).name()
    except (psutil.NoSuchProcess, psutil.AccessDenied, ValueError):
        return ""


def describe_window(hwnd: int, foreground_hwnd: int | None = None) -> dict[str, Any] | None:
    """Build a structured metadata dictionary for a valid window handle."""
    if not hwnd or not win32gui.IsWindow(hwnd):
        return None
    try:
        title = win32gui.GetWindowText(hwnd) or ""
        class_name = win32gui.GetClassName(hwnd) or ""
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        bounds = get_visible_window_rect(hwnd)
        fg = foreground_hwnd if foreground_hwnd is not None else win32gui.GetForegroundWindow()
        return {
            "hwnd": int(hwnd),
            "title": title,
            "process_name": _get_process_name(pid),
            "pid": int(pid),
            "class_name": class_name,
            "state": _get_window_state(hwnd),
            "is_active": int(hwnd) == int(fg),
            "bounds": bounds,
        }
    except Exception:
        return None


def get_active_window_info() -> dict[str, Any] | None:
    """Return metadata for the currently focused foreground window, or None."""
    fg = win32gui.GetForegroundWindow()
    if not fg:
        return None
    return describe_window(fg, foreground_hwnd=fg)


def list_windows(include_minimized: bool = True, filter_text: str | None = None) -> list[dict[str, Any]]:
    """List visible, non-cloaked top-level user application windows on Windows 11."""
    fg = win32gui.GetForegroundWindow()
    results: list[dict[str, Any]] = []
    needle = (filter_text or "").strip().lower()

    def _enum_cb(hwnd: int, _extra: Any) -> bool:
        if not win32gui.IsWindowVisible(hwnd):
            return True
        if _is_window_cloaked(hwnd):
            return True

        title = (win32gui.GetWindowText(hwnd) or "").strip()
        if not title:
            return True

        class_name = win32gui.GetClassName(hwnd) or ""
        if class_name in _SHELL_IGNORE_CLASSES:
            return True

        ex_style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
        if (ex_style & win32con.WS_EX_TOOLWINDOW) and not (ex_style & win32con.WS_EX_APPWINDOW):
            return True

        is_min = bool(win32gui.IsIconic(hwnd))
        if is_min and not include_minimized:
            return True

        info = describe_window(hwnd, foreground_hwnd=fg)
        if not info:
            return True

        if not is_min and (info["bounds"]["width"] <= 1 or info["bounds"]["height"] <= 1):
            return True

        if needle:
            haystack = f"{info['title']} {info['process_name']} {info['class_name']}".lower()
            if needle not in haystack:
                return True

        results.append(info)
        return True

    win32gui.EnumWindows(_enum_cb, None)
    return results


def resolve_target_window(
    hwnd: int | None = None,
    title: str | None = None,
    fallback_to_active: bool = False,
) -> dict[str, Any]:
    """Resolve a target window by `hwnd` or case-insensitive `title`/`process_name` query."""
    if hwnd is not None:
        info = describe_window(int(hwnd))
        if not info:
            raise ValueError(f"Window handle hwnd={hwnd} does not exist or is no longer valid.")
        return info

    if title and title.strip():
        query = title.strip().lower()
        candidates = list_windows(include_minimized=True)
        # Prefer exact title match, then title prefix, then title substring, then process_name match
        for pred in (
            lambda w: w["title"].lower() == query,
            lambda w: w["title"].lower().startswith(query),
            lambda w: query in w["title"].lower(),
            lambda w: query in w["process_name"].lower(),
        ):
            for win in candidates:
                if pred(win):
                    return win
        raise ValueError(f"No open visible window matched title/process query {title!r}.")

    if fallback_to_active:
        active = get_active_window_info()
        if active:
            return active
        raise ValueError("No active foreground window found.")

    raise ValueError("Specify either `hwnd` or `title` to target a window.")


def focus_window(target_hwnd: int) -> dict[str, Any]:
    """Bring `target_hwnd` to the foreground reliably on Windows 11."""
    if not win32gui.IsWindow(target_hwnd):
        raise ValueError(f"Invalid window handle: {target_hwnd}")

    if win32gui.IsIconic(target_hwnd):
        win32gui.ShowWindow(target_hwnd, win32con.SW_RESTORE)

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    fg_hwnd = win32gui.GetForegroundWindow()
    curr_tid = int(kernel32.GetCurrentThreadId())
    fg_tid = int(user32.GetWindowThreadProcessId(wintypes.HWND(fg_hwnd), None)) if fg_hwnd else 0
    attached = False

    try:
        if fg_tid and fg_tid != curr_tid:
            attached = bool(user32.AttachThreadInput(curr_tid, fg_tid, True))

        user32.BringWindowToTop(wintypes.HWND(target_hwnd))
        user32.ShowWindow(wintypes.HWND(target_hwnd), win32con.SW_SHOW)
        try:
            win32gui.SetForegroundWindow(target_hwnd)
        except Exception:
            # Fallback: brief synthetic Alt tap unlocks SetForegroundWindow restriction
            user32.keybd_event(0x12, 0, 0, 0)
            user32.keybd_event(0x12, 0, 0x0002, 0)
            try:
                win32gui.SetForegroundWindow(target_hwnd)
            except Exception:
                pass
    finally:
        if attached:
            user32.AttachThreadInput(curr_tid, fg_tid, False)

    info = describe_window(target_hwnd)
    if not info:
        raise RuntimeError(f"Window {target_hwnd} disappeared during focus.")
    return info


def manage_window(
    action: str,
    hwnd: int | None = None,
    title: str | None = None,
    x: int | None = None,
    y: int | None = None,
    width: int | None = None,
    height: int | None = None,
    include_minimized: bool = True,
) -> dict[str, Any]:
    """Execute a window management action (`list`, `focus`, `minimize`, `maximize`, `restore`, `close`, `move_resize`)."""
    norm_action = (action or "").strip().lower()
    valid_actions = ("list", "focus", "minimize", "maximize", "restore", "close", "move_resize")
    if norm_action not in valid_actions:
        raise ValueError(
            f"Unsupported window_manage action {action!r}. Expected one of: {', '.join(valid_actions)}"
        )

    if norm_action == "list":
        windows = list_windows(include_minimized=include_minimized, filter_text=title)
        return {
            "action": "list",
            "count": len(windows),
            "active_window": get_active_window_info(),
            "windows": windows,
        }

    target = resolve_target_window(hwnd=hwnd, title=title, fallback_to_active=False)
    target_hwnd = int(target["hwnd"])

    if norm_action == "focus":
        updated = focus_window(target_hwnd)
        return {"action": "focus", "window": updated}

    if norm_action == "minimize":
        win32gui.ShowWindow(target_hwnd, win32con.SW_MINIMIZE)
        return {"action": "minimize", "window": describe_window(target_hwnd)}

    if norm_action == "maximize":
        win32gui.ShowWindow(target_hwnd, win32con.SW_MAXIMIZE)
        return {"action": "maximize", "window": describe_window(target_hwnd)}

    if norm_action == "restore":
        win32gui.ShowWindow(target_hwnd, win32con.SW_RESTORE)
        return {"action": "restore", "window": describe_window(target_hwnd)}

    if norm_action == "close":
        win32gui.PostMessage(target_hwnd, win32con.WM_CLOSE, 0, 0)
        return {
            "action": "close",
            "message": f"Sent WM_CLOSE to window {target['title']!r} (hwnd={target_hwnd}).",
            "target": target,
        }

    # norm_action == "move_resize"
    if win32gui.IsIconic(target_hwnd) or _get_window_state(target_hwnd) == "maximized":
        win32gui.ShowWindow(target_hwnd, win32con.SW_RESTORE)

    raw_left, raw_top, raw_right, raw_bottom = win32gui.GetWindowRect(target_hwnd)
    vs = get_virtual_screen_bounds()

    new_x = raw_left if x is None else clamp_point_to_bounds(x, vs.top, vs)[0]
    new_y = raw_top if y is None else clamp_point_to_bounds(vs.left, y, vs)[1]
    new_w = max(120, int(width) if width is not None else (raw_right - raw_left))
    new_h = max(80, int(height) if height is not None else (raw_bottom - raw_top))
    new_w = min(new_w, vs.width)
    new_h = min(new_h, vs.height)

    win32gui.SetWindowPos(
        target_hwnd,
        0,
        int(new_x),
        int(new_y),
        int(new_w),
        int(new_h),
        win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE,
    )
    return {"action": "move_resize", "window": describe_window(target_hwnd)}
