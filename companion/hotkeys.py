"""Native Win32 Global Hotkey Listener (`user32.RegisterHotKey`).

Zero external keyboard hooks, zero admin elevation, zero antivirus false-positives.
Registers:
- `Ctrl+Shift+Space` (ID 1): Summon / Toggle the Companion Command Bar
- `Ctrl+Shift+F12`   (ID 2): Global Emergency Stop from any window
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import threading
from typing import Callable, Optional

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

WM_HOTKEY = 0x0312
WM_QUIT = 0x0012

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

VK_SPACE = 0x20
VK_F12 = 0x7B

HOTKEY_ID_TOGGLE = 1
HOTKEY_ID_EMERGENCY_STOP = 2


class GlobalHotkeyManager:
    """Dedicated Win32 thread message loop managing global hotkeys."""

    def __init__(
        self,
        on_toggle_bar: Callable[[], None],
        on_emergency_stop: Optional[Callable[[], None]] = None,
    ) -> None:
        self.on_toggle_bar = on_toggle_bar
        self.on_emergency_stop = on_emergency_stop
        self._thread: Optional[threading.Thread] = None
        self._thread_id: Optional[int] = None
        self._ready = threading.Event()
        self.toggle_registered = False
        self.stop_registered = False
        self.toggle_label = "Ctrl+Shift+Space"
        self.stop_label = "Ctrl+Shift+F12"

    def start(self, timeout: float = 2.0) -> bool:
        """Start the Win32 `GetMessageW` pump and register hotkeys."""
        if self._thread is not None and self._thread.is_alive():
            return self.toggle_registered

        self._ready.clear()
        self._thread = threading.Thread(
            target=self._run_loop, name="Win32GlobalHotkeyLoop", daemon=True
        )
        self._thread.start()
        self._ready.wait(timeout=timeout)
        return self.toggle_registered

    def _run_loop(self) -> None:
        self._thread_id = kernel32.GetCurrentThreadId()

        # Register Ctrl+Shift+Space (fallback to Ctrl+Alt+Space if occupied)
        if user32.RegisterHotKey(
            None, HOTKEY_ID_TOGGLE, MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, VK_SPACE
        ):
            self.toggle_registered = True
            self.toggle_label = "Ctrl+Shift+Space"
        elif user32.RegisterHotKey(
            None, HOTKEY_ID_TOGGLE, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK_SPACE
        ):
            self.toggle_registered = True
            self.toggle_label = "Ctrl+Alt+Space"

        # Register Ctrl+Shift+F12 global emergency stop
        if user32.RegisterHotKey(
            None, HOTKEY_ID_EMERGENCY_STOP, MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, VK_F12
        ):
            self.stop_registered = True
            self.stop_label = "Ctrl+Shift+F12"

        self._ready.set()

        msg = wintypes.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
                if msg.message == WM_HOTKEY:
                    hk_id = msg.wParam
                    if hk_id == HOTKEY_ID_TOGGLE:
                        try:
                            self.on_toggle_bar()
                        except Exception:
                            pass
                    elif hk_id == HOTKEY_ID_EMERGENCY_STOP and self.on_emergency_stop:
                        try:
                            self.on_emergency_stop()
                        except Exception:
                            pass
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            if self.toggle_registered:
                user32.UnregisterHotKey(None, HOTKEY_ID_TOGGLE)
                self.toggle_registered = False
            if self.stop_registered:
                user32.UnregisterHotKey(None, HOTKEY_ID_EMERGENCY_STOP)
                self.stop_registered = False

    def stop(self) -> None:
        """Post `WM_QUIT` to terminate the message loop and unregister hotkeys."""
        tid = self._thread_id
        if tid is not None:
            user32.PostThreadMessageW(tid, WM_QUIT, 0, 0)
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None
        self._thread_id = None
