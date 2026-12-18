"""Laptop telemetry (battery/CPU/RAM/display), CoreAudio volume (pycaw), media keys, Unicode clipboard, and screen lock."""

from __future__ import annotations

import ctypes
import time
from typing import Any

import comtypes
from comtypes import CLSCTX_ALL
import psutil
from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
import win32clipboard
import win32con

from pc_control.dpi import (
    get_dpi_method,
    get_system_dpi,
    get_virtual_screen_bounds,
    list_monitors,
)
from pc_control.windows import get_active_window_info

READ_ONLY_SYSTEM_ACTIONS = frozenset({"status", "get_status", "get_volume", "get_clipboard"})

_MEDIA_VK_MAP: dict[str, int] = {
    "play_pause": 0xB3,       # VK_MEDIA_PLAY_PAUSE
    "media_play_pause": 0xB3,
    "next": 0xB0,             # VK_MEDIA_NEXT_TRACK
    "media_next": 0xB0,
    "prev": 0xB1,             # VK_MEDIA_PREV_TRACK
    "previous": 0xB1,
    "media_prev": 0xB1,
    "stop": 0xB2,             # VK_MEDIA_STOP
    "media_stop": 0xB2,
    "volume_up": 0xAF,        # VK_VOLUME_UP
    "volume_down": 0xAE,      # VK_VOLUME_DOWN
    "volume_mute": 0xAD,      # VK_VOLUME_MUTE
}


def _with_endpoint_volume(callback: Any) -> dict[str, Any]:
    """Execute `callback(endpoint_volume, friendly_name)` inside a thread-scoped COM apartment."""
    comtypes.CoInitialize()
    try:
        speakers = AudioUtilities.GetSpeakers()
        if speakers is None:
            raise RuntimeError("No default Windows audio playback endpoint found.")

        friendly_name = getattr(speakers, "FriendlyName", None) or "Default Audio Output"
        if hasattr(speakers, "EndpointVolume"):
            endpoint = speakers.EndpointVolume
        else:
            interface = speakers.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            endpoint = ctypes.cast(interface, ctypes.POINTER(IAudioEndpointVolume))

        return callback(endpoint, str(friendly_name))
    finally:
        try:
            comtypes.CoUninitialize()
        except Exception:
            pass


def get_audio_state() -> dict[str, Any]:
    """Read current master speaker volume percentage and mute state."""
    def _read(ep: Any, device_name: str) -> dict[str, Any]:
        scalar = float(ep.GetMasterVolumeLevelScalar())
        muted = bool(ep.GetMute())
        return {
            "available": True,
            "device": device_name,
            "volume_percent": round(scalar * 100),
            "muted": muted,
        }

    try:
        return _with_endpoint_volume(_read)
    except Exception as exc:
        return {
            "available": False,
            "error": str(exc),
        }


def set_audio_volume(volume_level: int) -> dict[str, Any]:
    """Set master speaker volume to `volume_level` (clamped 0..100)."""
    clamped = max(0, min(int(volume_level), 100))
    scalar = clamped / 100.0

    def _write(ep: Any, device_name: str) -> dict[str, Any]:
        ep.SetMasterVolumeLevelScalar(scalar, None)
        muted = bool(ep.GetMute())
        return {
            "device": device_name,
            "volume_percent": round(float(ep.GetMasterVolumeLevelScalar()) * 100),
            "muted": muted,
        }

    return _with_endpoint_volume(_write)


def set_audio_mute(mute: bool | None = None, toggle: bool = False) -> dict[str, Any]:
    """Mute, unmute, or toggle master speaker mute state."""
    def _write(ep: Any, device_name: str) -> dict[str, Any]:
        current = bool(ep.GetMute())
        target_mute = (not current) if (toggle or mute is None) else bool(mute)
        ep.SetMute(1 if target_mute else 0, None)
        return {
            "device": device_name,
            "volume_percent": round(float(ep.GetMasterVolumeLevelScalar()) * 100),
            "muted": bool(ep.GetMute()),
        }

    return _with_endpoint_volume(_write)


def send_media_key(command: str) -> dict[str, Any]:
    """Tap a Windows hardware media virtual-key (`play_pause`, `next`, `prev`, `stop`, `volume_up`, `volume_down`)."""
    norm = (command or "").strip().lower()
    if norm not in _MEDIA_VK_MAP:
        valid = ("play_pause", "next", "prev", "stop", "volume_up", "volume_down", "volume_mute")
        raise ValueError(f"Unsupported media key {command!r}. Expected one of: {', '.join(valid)}")

    vk = _MEDIA_VK_MAP[norm]
    user32 = ctypes.windll.user32
    user32.keybd_event(vk, 0, 0, 0)
    user32.keybd_event(vk, 0, 0x0002, 0)
    return {"media_command": norm, "virtual_key": hex(vk), "sent": True}


def get_clipboard_text(max_chars: int = 16000) -> dict[str, Any]:
    """Read UTF-16 Unicode text from the Windows clipboard safely."""
    last_err: Exception | None = None
    for _ in range(4):
        try:
            win32clipboard.OpenClipboard()
            try:
                if not win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
                    return {"has_text": False, "text": "", "length": 0, "truncated": False}
                raw = win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT) or ""
                text = str(raw)
                limit = max(100, min(int(max_chars), 100_000))
                truncated = len(text) > limit
                return {
                    "has_text": True,
                    "text": text[:limit] if truncated else text,
                    "length": len(text),
                    "truncated": truncated,
                }
            finally:
                win32clipboard.CloseClipboard()
        except Exception as exc:
            last_err = exc
            time.sleep(0.03)
    raise RuntimeError(f"Could not open Windows clipboard: {last_err}")


def set_clipboard_text(text: str) -> dict[str, Any]:
    """Write UTF-16 Unicode text into the Windows clipboard safely."""
    payload = "" if text is None else str(text)
    last_err: Exception | None = None
    for _ in range(4):
        try:
            win32clipboard.OpenClipboard()
            try:
                win32clipboard.EmptyClipboard()
                win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, payload)
                return {"written": True, "length": len(payload)}
            finally:
                win32clipboard.CloseClipboard()
        except Exception as exc:
            last_err = exc
            time.sleep(0.03)
    raise RuntimeError(f"Could not write Windows clipboard: {last_err}")


def get_system_status() -> dict[str, Any]:
    """Collect laptop battery, CPU, RAM, disk, audio, display DPI, and active window status."""
    batt = psutil.sensors_battery()
    battery_info: dict[str, Any] | None = None
    if batt is not None:
        secs = int(batt.secsleft) if batt.secsleft not in (psutil.POWER_TIME_UNLIMITED, psutil.POWER_TIME_UNKNOWN) else None
        battery_info = {
            "percent": round(float(batt.percent), 1),
            "power_plugged": bool(batt.power_plugged),
            "seconds_remaining": secs,
        }

    vm = psutil.virtual_memory()
    disk = psutil.disk_usage("C:\\")

    return {
        "cpu": {
            "usage_percent": psutil.cpu_percent(interval=0.1),
            "logical_cores": psutil.cpu_count(logical=True),
            "physical_cores": psutil.cpu_count(logical=False),
        },
        "memory": {
            "total_gb": round(vm.total / (1024**3), 2),
            "used_gb": round(vm.used / (1024**3), 2),
            "available_gb": round(vm.available / (1024**3), 2),
            "percent": float(vm.percent),
        },
        "disk_c": {
            "total_gb": round(disk.total / (1024**3), 2),
            "free_gb": round(disk.free / (1024**3), 2),
            "percent": float(disk.percent),
        },
        "battery": battery_info,
        "audio": get_audio_state(),
        "display": {
            "dpi_awareness": get_dpi_method(),
            "system_dpi": get_system_dpi(),
            "virtual_screen": get_virtual_screen_bounds().to_dict(),
            "monitors": [m.to_dict() for m in list_monitors()],
        },
        "active_window": get_active_window_info(),
    }


def execute_system_control(
    action: str,
    volume_level: int | None = None,
    mute: bool | None = None,
    media_command: str | None = None,
    clipboard_text: str | None = None,
) -> dict[str, Any]:
    """Dispatch a `system_control` operation."""
    norm = (action or "").strip().lower()

    if norm in ("status", "get_status"):
        return {"action": "get_status", "status": get_system_status()}

    if norm == "get_volume":
        return {"action": "get_volume", "audio": get_audio_state()}

    if norm == "set_volume":
        if volume_level is None:
            raise ValueError("system_control(action='set_volume') requires `volume_level` (0..100).")
        return {"action": "set_volume", "audio": set_audio_volume(int(volume_level))}

    if norm in ("mute", "unmute", "toggle_mute", "set_mute"):
        if norm == "mute":
            audio = set_audio_mute(mute=True)
        elif norm == "unmute":
            audio = set_audio_mute(mute=False)
        elif norm == "toggle_mute":
            audio = set_audio_mute(toggle=True)
        else:
            audio = set_audio_mute(mute=mute, toggle=(mute is None))
        return {"action": norm, "audio": audio}

    if norm == "media_key" or norm in _MEDIA_VK_MAP:
        cmd = media_command if norm == "media_key" else norm
        if not cmd:
            raise ValueError(
                "system_control(action='media_key') requires `media_command` (e.g. 'play_pause', 'next', 'prev', 'stop')."
            )
        return {"action": "media_key", **send_media_key(cmd)}

    if norm == "get_clipboard":
        return {"action": "get_clipboard", "clipboard": get_clipboard_text()}

    if norm == "set_clipboard":
        if clipboard_text is None:
            raise ValueError("system_control(action='set_clipboard') requires `clipboard_text`.")
        return {"action": "set_clipboard", "clipboard": set_clipboard_text(clipboard_text)}

    if norm == "lock_screen":
        ok = bool(ctypes.windll.user32.LockWorkStation())
        if not ok:
            raise OSError("Win32 LockWorkStation() returned False.")
        return {"action": "lock_screen", "locked": True}

    valid_actions = (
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
    )
    raise ValueError(
        f"Unsupported system_control action {action!r}. Expected one of: {', '.join(valid_actions)}"
    )
