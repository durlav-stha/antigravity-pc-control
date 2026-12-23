"""Kumari — Artisanal Apple-Siri × Sacred Nepali Living Light Floating Command Capsule.

Powered by native Windows 11 Edge WebView2 (`pywebview`) + DWM hardware-rounded chrome,
60 FPS HTML5 Canvas Silk-Aurora & Filigree Lotus Mandala Orb (`companion/ui/index.html`),
and zero-GPU neural offline `faster-whisper` INT8 speech recognition.
"""

from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import json
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any, Optional

# Guard windowless `pythonw.exe` where stdout/stderr are None (required by pywebview/clr)
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115

# Enforce Per-Monitor DPI Awareness v2 on Windows 11 before GUI initialization
try:
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
except Exception:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

# Ensure package imports work whether launched via `-m companion.app` or `python companion/app.py`
if __package__ is None or __package__ == "":
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pystray  # noqa: E402
import webview  # noqa: E402

from companion.antigravity_bridge import AntigravityBridge, BridgeStatus  # noqa: E402
from companion.emergency_stop import (  # noqa: E402
    clear_emergency_stop,
    get_stop_flag_path,
    is_emergency_stopped,
    read_recent_audit_logs,
    trigger_emergency_stop,
)
from companion.hotkeys import GlobalHotkeyManager  # noqa: E402
from companion.icon_gen import create_badge_image, ensure_ico_file  # noqa: E402
from companion.speech_engine import LocalSpeechEngine  # noqa: E402

SINGLE_INSTANCE_EVENT_NAME = r"Local\KumariVoiceCommandBarSummon_v2"
ERROR_ALREADY_EXISTS = 183
WAIT_OBJECT_0 = 0x00000000

# Windows 11 DWM Window Attributes
DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWA_BORDER_COLOR = 34
DWMWCP_ROUND = 2

# Win32 BGR COLORREF (0x00BBGGRR) for subtle 1px DWM rim
DWM_BORDER_NORMAL = 0x00283652   # Warm antique bronze-gold hairline
DWM_BORDER_HALTED = 0x003826DC   # Ruby warning border

HWND_TOPMOST = -1
SWP_NOSIZE = 0x0001
SWP_NOACTIVATE = 0x0010

UI_HTML_PATH = Path(__file__).resolve().parent / "ui" / "index.html"


def signal_existing_instance_or_acquire() -> tuple[bool, Optional[int]]:
    """If a Kumari instance is already running, signal it to summon and return (False, None)."""
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.CreateEventW(None, False, False, SINGLE_INSTANCE_EVENT_NAME)
    if not handle:
        return True, None
    last_err = kernel32.GetLastError()
    if last_err == ERROR_ALREADY_EXISTS:
        kernel32.SetEvent(handle)
        kernel32.CloseHandle(handle)
        return False, None
    return True, int(handle)


def _find_window_hwnd_by_pid_and_title(title: str) -> int:
    """Locate our process's top-level WinForms/WebView2 HWND."""
    user32 = ctypes.windll.user32
    my_pid = ctypes.windll.kernel32.GetCurrentProcessId()
    found: list[int] = []
    CB = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def _cb(hwnd: int, _lp: int) -> bool:
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == my_pid:
            buf = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(hwnd, buf, 256)
            if buf.value == title:
                found.append(int(hwnd))
        return True

    user32.EnumWindows(CB(_cb), 0)
    return found[0] if found else 0


def _apply_dwm_attributes(hwnd: int, halted: bool = False) -> None:
    """Enable native Windows 11 rounded corners, elevation drop shadow, and 1px rim."""
    if not hwnd:
        return
    try:
        dwmapi = ctypes.windll.dwmapi
        dark = ctypes.c_int(1)
        corner = ctypes.c_int(DWMWCP_ROUND)
        border = wintypes.DWORD(DWM_BORDER_HALTED if halted else DWM_BORDER_NORMAL)
        dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, ctypes.byref(dark), 4)
        dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, ctypes.byref(corner), 4)
        dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_BORDER_COLOR, ctypes.byref(border), 4)
    except Exception:
        pass


def _center_hwnd_top_third(hwnd: int) -> None:
    """Center the window horizontally to the exact physical pixel on the primary monitor."""
    if not hwnd:
        return
    try:
        user32 = ctypes.windll.user32
        sw = user32.GetSystemMetrics(0)
        sh = user32.GetSystemMetrics(1)
        rect = wintypes.RECT()
        if sw and sh and user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            ww = rect.right - rect.left
            x = max(20, (sw - ww) // 2)
            y = max(56, int(sh * 0.15))
            user32.SetWindowPos(hwnd, HWND_TOPMOST, x, y, 0, 0, SWP_NOSIZE | SWP_NOACTIVATE)
    except Exception:
        pass


def _format_ready_status(speech: Any) -> str:
    backend = str(getattr(speech, "backend_name", "") or "").lower()
    if "whisper" in backend:
        return "Ready · Whisper"
    return "Ready · Voice"


_CONTROLLERS: dict[int, "CompanionCommandBar"] = {}


class _KumariJsApi:
    """Clean JS -> Python RPC surface exposed as `window.pywebview.api` (zero instance __dict__ state so pywebview's bridge serializer never walks internal handles)."""

    def __init__(self, ctrl_id: int) -> None:
        self._id = ctrl_id  # simple int is trivially JSON-safe

    def _c(self) -> Optional["CompanionCommandBar"]:
        return _CONTROLLERS.get(self._id)

    def ready(self) -> None:
        c = self._c()
        if c:
            c.on_dom_ready()

    def submit(self, text: str) -> None:
        c = self._c()
        if c:
            c.submit_command(str(text or ""))

    def toggle_voice(self) -> None:
        c = self._c()
        if c:
            c.toggle_voice_capture()

    def set_auto(self, value: bool) -> None:
        c = self._c()
        if c:
            c.set_auto_send(bool(value))

    def new_chat(self) -> None:
        c = self._c()
        if c:
            c.new_chat()

    def halt_toggle(self) -> None:
        c = self._c()
        if c:
            c.toggle_emergency_stop()

    def hide(self) -> None:
        c = self._c()
        if c:
            c.hide_bar()


class CompanionCommandBar:
    """Kumari — WebView2 + Win11 DWM Floating Command Capsule & System Tray Controller."""

    BAR_WIDTH = 640
    BAR_HEIGHT = 126

    def __init__(self, start_minimized: bool = False, smoke_ui_ms: Optional[int] = None) -> None:
        ensure_ico_file()

        self._start_minimized = start_minimized and (smoke_ui_ms is None)
        self._smoke_ui_ms = smoke_ui_ms
        self._visible = not self._start_minimized
        self._quitting = False
        self._auto_send_voice = False
        self._speech_ready_ok: Optional[bool] = None
        self._hwnd: int = 0
        self._event_handle: Optional[int] = None
        self._dom_ready = threading.Event()

        self.bridge = AntigravityBridge()
        self.bridge_status: BridgeStatus = self.bridge.check_connectivity()
        self.speech = LocalSpeechEngine(on_event=self._on_speech_event)
        self.hotkeys = GlobalHotkeyManager(
            on_toggle_bar=self.toggle_visibility,
            on_emergency_stop=lambda: self.engage_emergency_stop(source="global_hotkey_ctrl_shift_f12"),
        )
        self.tray_icon: Optional[pystray.Icon] = None
        _CONTROLLERS[id(self)] = self
        self._js_api = _KumariJsApi(id(self))

        html_source = UI_HTML_PATH.read_text(encoding="utf-8")

        try:
            dpi = ctypes.windll.user32.GetDpiForSystem() or 96
            scale = dpi / 96.0
        except Exception:
            scale = 1.0
        sw_logical = int((ctypes.windll.user32.GetSystemMetrics(0) or 1920) / scale)
        sh_logical = int((ctypes.windll.user32.GetSystemMetrics(1) or 1080) / scale)
        init_x = max(24, (sw_logical - self.BAR_WIDTH) // 2)
        init_y = max(48, int(sh_logical * 0.15))

        self.window = webview.create_window(
            "Kumari",
            html=html_source,
            js_api=self._js_api,
            width=self.BAR_WIDTH,
            height=self.BAR_HEIGHT,
            x=init_x,
            y=init_y,
            resizable=False,
            frameless=True,
            easy_drag=False,
            on_top=True,
            hidden=self._start_minimized,
            background_color="#090506",
        )

    def attach_single_instance_watcher(self, event_handle: Optional[int]) -> None:
        if not event_handle:
            return
        self._event_handle = event_handle

        def _watch() -> None:
            kernel32 = ctypes.windll.kernel32
            while not self._quitting:
                res = kernel32.WaitForSingleObject(event_handle, 500)
                if res == WAIT_OBJECT_0 and not self._quitting:
                    self.show_bar()

        threading.Thread(target=_watch, name="SingleInstanceSummonWatcher", daemon=True).start()

    def _push(self, payload: dict[str, Any]) -> None:
        if self._quitting or not self._dom_ready.is_set():
            return
        script = f"window.kumari && window.kumari.dispatch({json.dumps(payload, ensure_ascii=False)});"
        try:
            self.window.evaluate_js(script)
        except Exception:
            pass

    def on_dom_ready(self) -> None:
        self._dom_ready.set()
        stopped, _ = is_emergency_stopped()
        if self._speech_ready_ok is True:
            status_txt, tone = _format_ready_status(self.speech), "ok"
        elif self._speech_ready_ok is False:
            status_txt, tone = "Ready · Text input", "warn"
        else:
            status_txt, tone = "Warming neural voice…", "info"

        self._push(
            {
                "type": "boot",
                "auto": self._auto_send_voice,
                "mode": self.bridge_status.mode,
                "halted": stopped,
                "status": status_txt,
                "tone": tone,
            }
        )

    def _on_webview_started(self) -> None:
        # Locate HWND and apply native Windows 11 DWM rounded corners immediately
        for _ in range(40):
            if self._quitting:
                return
            self._hwnd = _find_window_hwnd_by_pid_and_title("Kumari")
            if self._hwnd:
                break
            time.sleep(0.05)

        stopped, _ = is_emergency_stopped()
        if self._hwnd:
            _apply_dwm_attributes(self._hwnd, halted=stopped)

        # Wait for WebView2 surface + HTML/Canvas to finish initial paint before background hooks
        self.window.events.loaded.wait(5.0)
        if self._hwnd:
            _apply_dwm_attributes(self._hwnd, halted=stopped)

        # Start background services
        self.hotkeys.start(timeout=1.5)
        self._start_tray_icon()
        threading.Thread(target=self._init_speech_bg, name="SpeechInitThread", daemon=True).start()
        threading.Thread(target=self._periodic_poll_loop, name="KumariPollThread", daemon=True).start()

        if self._smoke_ui_ms is not None:
            # Wait for WebView2 DOM ready (up to 4s) plus requested smoke duration, then exit cleanly
            self._dom_ready.wait(timeout=4.0)
            time.sleep(max(0.2, self._smoke_ui_ms / 1000.0))
            self.quit_app()

    def _init_speech_bg(self) -> None:
        ok = self.speech.start(wait_ready_timeout=15.0)
        self._speech_ready_ok = ok
        stopped, _ = is_emergency_stopped()
        if stopped:
            return
        if ok:
            self._push({"type": "status", "text": _format_ready_status(self.speech), "tone": "ok"})
        else:
            self._push({"type": "status", "text": "Ready · Text input", "tone": "warn"})

    def _on_speech_event(self, evt: dict[str, Any]) -> None:
        if self._quitting:
            return
        etype = evt.get("event")
        stopped, _ = is_emergency_stopped()

        if etype == "ready":
            self._speech_ready_ok = True
            if not stopped:
                self._push({"type": "status", "text": _format_ready_status(self.speech), "tone": "ok"})
        elif etype == "listening":
            self._push({"type": "state", "state": "listening"})
            self._push({"type": "status", "text": "Listening… press F2 when done", "tone": "err", "strong": True})
        elif etype == "level":
            try:
                lvl = float(evt.get("rms", 0.0))
            except (TypeError, ValueError):
                lvl = 0.0
            self._push({"type": "level", "rms": max(0.0, min(1.0, lvl))})
        elif etype == "transcribing":
            self._push({"type": "state", "state": "transcribing"})
            self._push({"type": "status", "text": "Transcribing…", "tone": "info", "strong": True})
        elif etype == "hypothesis":
            hyp = (evt.get("text") or "").strip()
            if hyp:
                self._push({"type": "hypothesis", "text": hyp})
        elif etype == "result":
            text = (evt.get("text") or "").strip()
            if text:
                self._push({"type": "result", "text": text})
                self._push({"type": "pulse"})
                self._push({"type": "status", "text": f"Captured · “{text[:38]}”", "tone": "ok"})
                if self._auto_send_voice and not stopped:
                    self.submit_command(text)
            else:
                self._push({"type": "state", "state": "halted" if stopped else "idle"})
                self._push({"type": "status", "text": "No speech heard · press F2 to retry", "tone": "warn"})
        elif etype == "no_mic":
            self._push({"type": "state", "state": "halted" if stopped else "idle"})
            self._push({"type": "status", "text": evt.get("message", "No microphone detected"), "tone": "warn"})
        elif etype == "no_speech":
            self._push({"type": "state", "state": "halted" if stopped else "idle"})
            self._push({"type": "status", "text": "No speech heard · press F2 to retry", "tone": "warn"})
        elif etype == "error":
            self._push({"type": "state", "state": "halted" if stopped else "idle"})
            self._push({"type": "status", "text": f"Voice error · {evt.get('message', 'unknown')}", "tone": "err"})

    def toggle_voice_capture(self) -> None:
        if self.speech.listening:
            stop_fn = getattr(self.speech, "stop_capture", None)
            if callable(stop_fn):
                stop_fn()
                self._push({"type": "state", "state": "transcribing"})
                self._push({"type": "status", "text": "Transcribing…", "tone": "info", "strong": True})
            else:
                self.speech.cancel_or_restart()
                self._push({"type": "state", "state": "idle"})
                self._push({"type": "status", "text": "Voice cancelled", "tone": "warn"})
            return

        stopped, _ = is_emergency_stopped()
        if stopped:
            self.show_bar()
            self._push({"type": "status", "text": "Paused · click Resume before speaking", "tone": "err", "strong": True})
            return

        self.show_bar()
        if not self.speech.listen_once_async(timeout_seconds=10):
            self._push({"type": "status", "text": "Voice engine busy · type below", "tone": "warn"})

    def set_auto_send(self, enabled: bool) -> None:
        self._auto_send_voice = enabled
        self._push({"type": "auto", "value": enabled})
        if enabled:
            self._push({"type": "status", "text": "Auto-send on for voice", "tone": "ok"})
        else:
            self._push({"type": "status", "text": "Auto-send off · review before sending", "tone": "info"})

    def new_chat(self) -> None:
        self.bridge.reset_conversation()
        self._push({"type": "pulse"})
        self._push({"type": "status", "text": "New conversation ready", "tone": "ok"})

    def submit_command(self, text: str) -> None:
        cleaned = text.strip()
        if not cleaned:
            return
        stopped, _ = is_emergency_stopped()
        if stopped:
            self._push({"type": "status", "text": "Paused · click Resume to continue", "tone": "err", "strong": True})
            return

        self._push({"type": "clear"})
        self._push({"type": "state", "state": "sending"})
        self._push({"type": "status", "text": f"Sending · “{cleaned[:36]}”", "tone": "info", "strong": True})

        def _dispatch() -> None:
            res = self.bridge.send_command(cleaned)
            self.bridge_status = self.bridge.check_connectivity()
            now_stopped, _ = is_emergency_stopped()
            self._push({"type": "mode", "mode": self.bridge_status.mode})
            self._push({"type": "state", "state": "halted" if now_stopped else "idle"})
            if res.ok:
                self._push({"type": "pulse"})
                self._push({"type": "status", "text": res.message, "tone": "ok"})
            else:
                self._push({"type": "status", "text": res.message, "tone": "err", "strong": True})

        threading.Thread(target=_dispatch, name="KumariDispatchThread", daemon=True).start()

    def toggle_emergency_stop(self) -> None:
        stopped, _ = is_emergency_stopped()
        if stopped:
            self.resume_from_emergency_stop()
        else:
            self.engage_emergency_stop(source="kumari_bar")

    def engage_emergency_stop(self, source: str = "kumari_bar") -> None:
        if self.speech.listening:
            self.speech.cancel_or_restart()
        trigger_emergency_stop(reason=f"Emergency Stop triggered via {source}", source=source)
        self._sync_stop_state(True)

    def resume_from_emergency_stop(self) -> None:
        clear_emergency_stop()
        self._sync_stop_state(False)
        self._push({"type": "pulse"})
        self._push({"type": "status", "text": _format_ready_status(self.speech), "tone": "ok"})

    def _sync_stop_state(self, stopped: bool) -> None:
        if self._hwnd:
            _apply_dwm_attributes(self._hwnd, halted=stopped)
        self._push({"type": "halted", "value": stopped})
        if self.tray_icon is not None:
            try:
                self.tray_icon.icon = create_badge_image(stopped=stopped, size=64)
            except Exception:
                pass

    def _periodic_poll_loop(self) -> None:
        last_stopped: Optional[bool] = None
        while not self._quitting:
            time.sleep(1.4)
            if self._quitting:
                break
            try:
                stopped, _ = is_emergency_stopped()
                if stopped != last_stopped:
                    last_stopped = stopped
                    self._sync_stop_state(stopped)

                if (
                    self._visible
                    and not stopped
                    and not self.speech.listening
                    and self.bridge.active_conversation_id
                    and self.bridge_status.mode == "DIRECT_API"
                ):
                    conv = self.bridge.get_conversation_state()
                    state = (conv or {}).get("state") or {}
                    if state.get("runState") == "RUN_STATE_RUNNING":
                        logs = read_recent_audit_logs(limit=1)
                        if logs:
                            last_tool = logs[-1].get("tool", "working")
                            self._push(
                                {
                                    "type": "status",
                                    "text": f"Running · {last_tool}",
                                    "tone": "info",
                                    "strong": True,
                                }
                            )
            except Exception:
                pass

    def show_bar(self) -> None:
        if self._quitting:
            return
        self._visible = True
        try:
            self.window.show()
        except Exception:
            pass
        if not self._hwnd:
            self._hwnd = _find_window_hwnd_by_pid_and_title("Kumari")
        stopped, _ = is_emergency_stopped()
        if self._hwnd:
            _apply_dwm_attributes(self._hwnd, halted=stopped)
            try:
                ctypes.windll.user32.SetForegroundWindow(self._hwnd)
            except Exception:
                pass
        self._push({"type": "show"})

    def hide_bar(self) -> None:
        if self._quitting:
            return
        self._visible = False
        self._push({"type": "hide"})
        try:
            self.window.hide()
        except Exception:
            pass

    def toggle_visibility(self) -> None:
        if self._visible:
            self.hide_bar()
        else:
            self.show_bar()

    def _start_tray_icon(self) -> None:
        stopped, _ = is_emergency_stopped()
        icon_img = create_badge_image(stopped=stopped, size=64)
        hk_label = self.hotkeys.toggle_label if self.hotkeys.toggle_registered else "Ctrl+Shift+Space"

        menu = pystray.Menu(
            pystray.MenuItem("Toggle Kumari", lambda _i, _m: self.toggle_visibility(), default=True),
            pystray.MenuItem("Voice Command (F2)", lambda _i, _m: self.toggle_voice_capture()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Halt Desktop Actions",
                lambda _i, _m: self.engage_emergency_stop(source="system_tray"),
            ),
            pystray.MenuItem("Resume Desktop Actions", lambda _i, _m: self.resume_from_emergency_stop()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit Kumari", lambda _i, _m: self.quit_app()),
        )
        self.tray_icon = pystray.Icon(
            "kumari_voice_bar",
            icon_img,
            f"Kumari ({hk_label})",
            menu,
        )
        threading.Thread(target=self.tray_icon.run, name="SystemTrayThread", daemon=True).start()

    def quit_app(self) -> None:
        if self._quitting:
            return
        self._quitting = True
        try:
            self.hotkeys.stop()
        except Exception:
            pass
        try:
            self.speech.stop()
        except Exception:
            pass
        try:
            if self.tray_icon is not None:
                self.tray_icon.stop()
        except Exception:
            pass
        try:
            if self._event_handle:
                ctypes.windll.kernel32.CloseHandle(self._event_handle)
                self._event_handle = None
        except Exception:
            pass
        try:
            self.window.destroy()
        except Exception:
            pass

    def run(self) -> None:
        webview.start(self._on_webview_started, gui="edgechromium", private_mode=True)


def run_health_check() -> int:
    """Run non-interactive JSON diagnostic check for automated verification."""
    ico = ensure_ico_file()
    ui_ok = UI_HTML_PATH.exists()
    bridge = AntigravityBridge()
    b_status = bridge.check_connectivity()

    speech = LocalSpeechEngine()
    stt_ok = speech.start(wait_ready_timeout=15.0)
    rec_id = speech.recognizer_id
    stt_err = speech.last_error
    backend = str(getattr(speech, "backend_name", "unknown"))
    speech.stop()

    stopped, stop_payload = is_emergency_stopped()

    report = {
        "ok": b_status.healthy and stt_ok and ico.exists() and ui_ok,
        "bridge": {
            "mode": b_status.mode,
            "healthy": b_status.healthy,
            "detail": b_status.detail,
            "protocol_registered": b_status.protocol_registered,
            "app_installed": b_status.app_installed,
        },
        "speech": {
            "offline_ready": stt_ok,
            "recognizer_id": rec_id,
            "backend": backend,
            "error": stt_err,
        },
        "emergency_stop": {
            "flag_path": str(get_stop_flag_path()),
            "currently_stopped": stopped,
            "payload": stop_payload,
        },
        "icon_path": str(ico),
        "ui_engine": "webview2",
    }
    print(json.dumps(report, indent=2))
    return 0 if report["ok"] else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Kumari — Artisanal Siri Aura Voice Command Bar")
    parser.add_argument(
        "--minimized",
        action="store_true",
        help="Start hidden in the system tray until Ctrl+Shift+Space is pressed.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Run offline voice + bridge + Emergency Stop health check and exit.",
    )
    parser.add_argument(
        "--smoke-ui",
        type=int,
        default=None,
        metavar="MS",
        help="Launch the full Kumari WebView2 GUI + tray + hotkeys for MS ms and exit cleanly.",
    )
    args = parser.parse_args()

    if args.check:
        return run_health_check()

    if args.smoke_ui is None:
        acquired, evt_handle = signal_existing_instance_or_acquire()
        if not acquired:
            return 0
    else:
        evt_handle = None

    app = CompanionCommandBar(start_minimized=args.minimized, smoke_ui_ms=args.smoke_ui)
    app.attach_single_instance_watcher(evt_handle)
    app.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
