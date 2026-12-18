"""Windows 11 Per-Monitor DPI V2 awareness, monitor geometry, and coordinate clamping.

IMPORTANT: `enable_dpi_awareness()` MUST be called before importing GUI/screen
libraries (`pyautogui`, `mss`, `uiautomation`, `PIL.ImageGrab`) so that all
coordinates across screenshots, UI Automation trees, Win32 windows, and mouse
events share a 1:1 physical-pixel coordinate space on scaled laptop displays.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import asdict, dataclass
from typing import Any

SM_CXSCREEN = 0
SM_CYSCREEN = 1
SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79

# DPI_AWARENESS_CONTEXT pseudo-handles
DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE = -3
DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
PROCESS_PER_MONITOR_DPI_AWARE = 2
MDT_EFFECTIVE_DPI = 0

_DPI_INITIALIZED = False
_DPI_METHOD = "uninitialized"


@dataclass(frozen=True)
class VirtualScreenBounds:
    """Physical-pixel bounding rectangle of the Win32 virtual desktop."""

    left: int
    top: int
    width: int
    height: int

    @property
    def right(self) -> int:
        """Exclusive right edge (valid X range is [left, right - 1])."""
        return self.left + self.width

    @property
    def bottom(self) -> int:
        """Exclusive bottom edge (valid Y range is [top, bottom - 1])."""
        return self.top + self.height

    def contains(self, x: int, y: int) -> bool:
        """Return True if (x, y) lies inside the virtual screen."""
        return self.left <= x < self.right and self.top <= y < self.bottom

    def to_dict(self) -> dict[str, int]:
        data = asdict(self)
        data["right"] = self.right
        data["bottom"] = self.bottom
        return data


@dataclass(frozen=True)
class MonitorInfo:
    """Physical-pixel geometry and DPI scale for a single display monitor."""

    index: int
    device: str
    left: int
    top: int
    width: int
    height: int
    dpi_x: int
    dpi_y: int
    scale_percent: int
    is_primary: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def enable_dpi_awareness() -> str:
    """Enable Windows Per-Monitor DPI Awareness V2 with safe fallbacks.

    Returns a short identifier describing the active DPI awareness mechanism.
    Safe and idempotent to call multiple times.
    """
    global _DPI_INITIALIZED, _DPI_METHOD
    if _DPI_INITIALIZED:
        return _DPI_METHOD

    user32 = ctypes.windll.user32

    for ctx_val, label in (
        (DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2, "per_monitor_v2"),
        (DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE, "per_monitor_v1"),
    ):
        try:
            fn = user32.SetProcessDpiAwarenessContext
            fn.argtypes = [ctypes.c_void_p]
            fn.restype = wintypes.BOOL
            if fn(ctypes.c_void_p(ctx_val)):
                _DPI_INITIALIZED = True
                _DPI_METHOD = label
                return _DPI_METHOD
        except AttributeError:
            break

    try:
        hr = ctypes.windll.shcore.SetProcessDpiAwareness(PROCESS_PER_MONITOR_DPI_AWARE)
        # S_OK == 0, E_ACCESSDENIED == -2147024891 (already set higher/equal)
        if hr == 0:
            _DPI_INITIALIZED = True
            _DPI_METHOD = "shcore_per_monitor"
            return _DPI_METHOD
    except (AttributeError, OSError):
        pass

    try:
        if user32.SetProcessDPIAware():
            _DPI_INITIALIZED = True
            _DPI_METHOD = "system_dpi_aware"
            return _DPI_METHOD
    except (AttributeError, OSError):
        pass

    _DPI_INITIALIZED = True
    _DPI_METHOD = "already_set_or_default"
    return _DPI_METHOD


def get_dpi_method() -> str:
    """Return the active DPI awareness mode label."""
    return _DPI_METHOD


def get_system_dpi() -> int:
    """Return the primary system DPI (96 = 100%, 120 = 125%, 144 = 150%, etc.)."""
    try:
        dpi = int(ctypes.windll.user32.GetDpiForSystem())
        if dpi > 0:
            return dpi
    except (AttributeError, OSError):
        pass
    return 96


def get_virtual_screen_bounds() -> VirtualScreenBounds:
    """Query Win32 virtual screen bounds across all connected monitors."""
    user32 = ctypes.windll.user32
    width = int(user32.GetSystemMetrics(SM_CXVIRTUALSCREEN))
    height = int(user32.GetSystemMetrics(SM_CYVIRTUALSCREEN))
    left = int(user32.GetSystemMetrics(SM_XVIRTUALSCREEN))
    top = int(user32.GetSystemMetrics(SM_YVIRTUALSCREEN))

    if width <= 0 or height <= 0:
        left = 0
        top = 0
        width = max(1, int(user32.GetSystemMetrics(SM_CXSCREEN)))
        height = max(1, int(user32.GetSystemMetrics(SM_CYSCREEN)))

    return VirtualScreenBounds(left=left, top=top, width=width, height=height)


def clamp_point_to_bounds(
    x: int,
    y: int,
    bounds: VirtualScreenBounds | None = None,
) -> tuple[int, int]:
    """Clamp (x, y) strictly into [bounds.left, bounds.right - 1] x [bounds.top, bounds.bottom - 1]."""
    b = bounds or get_virtual_screen_bounds()
    max_x = max(b.left, b.right - 1)
    max_y = max(b.top, b.bottom - 1)
    clamped_x = min(max(int(x), b.left), max_x)
    clamped_y = min(max(int(y), b.top), max_y)
    return clamped_x, clamped_y


def clamp_mouse_target(
    x: int,
    y: int,
    bounds: VirtualScreenBounds | None = None,
) -> tuple[int, int]:
    """Clamp mouse target coordinates to virtual screen while avoiding PyAutoGUI corner failsafe pixels.

    PyAutoGUI's `FAILSAFE = True` aborts if the cursor lands on an exact screen
    corner (e.g. (0, 0) or (width - 1, height - 1)). Nudging exact corner targets
    inward by 1 pixel prevents programmatic clamping from accidentally self-tripping
    the emergency failsafe while keeping physical mouse-to-corner failsafe active.
    """
    b = bounds or get_virtual_screen_bounds()
    cx, cy = clamp_point_to_bounds(x, y, b)
    if b.width < 3 or b.height < 3:
        return cx, cy

    min_x, max_x = b.left, b.right - 1
    min_y, max_y = b.top, b.bottom - 1

    if cx in (min_x, max_x) and cy in (min_y, max_y):
        cx = min_x + 1 if cx == min_x else max_x - 1
        cy = min_y + 1 if cy == min_y else max_y - 1

    return cx, cy


def map_scaled_image_point_to_screen(
    img_x: float,
    img_y: float,
    capture_left: int,
    capture_top: int,
    scale_factor: float,
) -> tuple[int, int]:
    """Convert a pixel position from a downscaled screenshot back to 1:1 physical screen coordinates."""
    if scale_factor <= 0:
        raise ValueError(f"scale_factor must be positive, got {scale_factor}")
    screen_x = round(capture_left + (img_x / scale_factor))
    screen_y = round(capture_top + (img_y / scale_factor))
    return int(screen_x), int(screen_y)


class _MONITORINFOEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
        ("szDevice", wintypes.WCHAR * 32),
    ]


def list_monitors() -> list[MonitorInfo]:
    """Enumerate all connected monitors with physical-pixel bounds and DPI scale."""
    user32 = ctypes.windll.user32
    monitors: list[MonitorInfo] = []

    MonitorEnumProc = ctypes.WINFUNCTYPE(
        wintypes.BOOL,
        wintypes.HMONITOR,
        wintypes.HDC,
        ctypes.POINTER(wintypes.RECT),
        wintypes.LPARAM,
    )

    def _callback(
        hmonitor: int,
        _hdc: int,
        _lprect: Any,
        _lparam: int,
    ) -> int:
        info = _MONITORINFOEXW()
        info.cbSize = ctypes.sizeof(_MONITORINFOEXW)
        if not user32.GetMonitorInfoW(hmonitor, ctypes.byref(info)):
            return 1

        left = int(info.rcMonitor.left)
        top = int(info.rcMonitor.top)
        width = int(info.rcMonitor.right - info.rcMonitor.left)
        height = int(info.rcMonitor.bottom - info.rcMonitor.top)
        is_primary = bool(info.dwFlags & 1)

        dpi_x = ctypes.c_uint(96)
        dpi_y = ctypes.c_uint(96)
        try:
            hr = ctypes.windll.shcore.GetDpiForMonitor(
                wintypes.HMONITOR(hmonitor),
                MDT_EFFECTIVE_DPI,
                ctypes.byref(dpi_x),
                ctypes.byref(dpi_y),
            )
            if hr != 0:
                sys_dpi = get_system_dpi()
                dpi_x.value = sys_dpi
                dpi_y.value = sys_dpi
        except (AttributeError, OSError):
            sys_dpi = get_system_dpi()
            dpi_x.value = sys_dpi
            dpi_y.value = sys_dpi

        scale_percent = round((dpi_x.value / 96.0) * 100)
        monitors.append(
            MonitorInfo(
                index=len(monitors) + 1,
                device=info.szDevice,
                left=left,
                top=top,
                width=width,
                height=height,
                dpi_x=int(dpi_x.value),
                dpi_y=int(dpi_y.value),
                scale_percent=scale_percent,
                is_primary=is_primary,
            )
        )
        return 1

    user32.EnumDisplayMonitors(None, None, MonitorEnumProc(_callback), 0)
    # Sort so primary monitor is index 1 (matches mss convention where monitors[1] is primary)
    monitors.sort(key=lambda m: (not m.is_primary, m.left, m.top))
    return [
        MonitorInfo(
            index=idx,
            device=m.device,
            left=m.left,
            top=m.top,
            width=m.width,
            height=m.height,
            dpi_x=m.dpi_x,
            dpi_y=m.dpi_y,
            scale_percent=m.scale_percent,
            is_primary=m.is_primary,
        )
        for idx, m in enumerate(monitors, start=1)
    ]
