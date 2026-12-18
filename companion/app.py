"""Antigravity PC Control — Precision Floating Command Bar & System Tray Companion.

Design Philosophy (Raycast / Linear / Spotlight Aesthetic):
- Native Windows 11 DWM hardware-rounded corners, drop shadow, and 1px hairline border.
- Pure neutral carbon-obsidian palette (zero neon clutter, zero emojis anywhere).
- 4x-supersampled anti-aliased vector iconography + Segoe UI Variable & Cascadia Mono.
- Two-tier Spotlight/Raycast layout: borderless command stage + recessed precision footer.
- Reactive ivory submit pill, in-place Halt/Resume safety state, and tactile keycap hints.
"""

from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import json
import sys
import threading
from pathlib import Path
from typing import Any, Callable, Optional

# Enforce Per-Monitor DPI Awareness v2 on Windows 11 before importing GUI toolkits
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

import customtkinter as ctk  # noqa: E402
import pystray  # noqa: E402

from companion.antigravity_bridge import AntigravityBridge, BridgeStatus  # noqa: E402
from companion.emergency_stop import (  # noqa: E402
    clear_emergency_stop,
    get_stop_flag_path,
    is_emergency_stopped,
    read_recent_audit_logs,
    trigger_emergency_stop,
)
from companion.hotkeys import GlobalHotkeyManager  # noqa: E402
from companion.icon_gen import (  # noqa: E402
    create_badge_image,
    draw_arrow_up_glyph,
    draw_brand_glyph,
    draw_mic_glyph,
    draw_play_glyph,
    draw_plus_glyph,
    draw_status_dot,
    draw_stop_square_glyph,
    draw_waveform_glyph,
    ensure_ico_file,
)
from companion.speech_engine import LocalSpeechEngine  # noqa: E402

SINGLE_INSTANCE_EVENT_NAME = r"Local\AntigravityPCControlCompanionSummon_v1"
ERROR_ALREADY_EXISTS = 183
WAIT_OBJECT_0 = 0x00000000

# Windows 11 DWM Window Attributes
DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWA_BORDER_COLOR = 34
DWMWCP_ROUND = 2


# Semantic Design System Tokens (Neutral Obsidian / Carbon Zinc — 95% Monochrome)
THEME = {
    "bg_shell": "#121216",
    "bg_footer": "#0C0C0F",
    "divider": "#202027",
    "pill_bg": "#1B1B22",
    "pill_hover": "#262630",
    "pill_active_bg": "#272732",
    "pill_border": "#2C2C36",
    "keycap_bg": "#16161C",
    "keycap_border": "#262630",
    "text_primary": "#F4F4F6",
    "text_secondary": "#A1A1AE",
    "text_muted": "#6E6E7C",
    "placeholder": "#6E6E7C",
    # Reactive Primary CTA (Linear / OpenAI monochrome ivory pill)
    "cta_ready_bg": "#F4F4F6",
    "cta_ready_hover": "#FFFFFF",
    "cta_idle_bg": "#1E1E26",
    "cta_idle_hover": "#282832",
    # Semantic Micro-Accents
    "rec_bg": "#2A1216",
    "rec_hover": "#3B161C",
    "rec_border": "#7F1D1D",
    "halt_bg": "#1D1316",
    "halt_hover": "#3B151A",
    "halt_border": "#451E24",
    "halt_text": "#FCA5A5",
    "resume_bg": "#0F241C",
    "resume_hover": "#14382A",
    "resume_border": "#166534",
    "resume_text": "#6EE7B7",
    # Win32 BGR COLORREF values (0x00BBGGRR) for native 1px DWM rim border
    "dwm_border_normal": 0x00443A3A,  # RGB(58, 58, 68) — crisp floating rim over dark apps
    "dwm_border_halted": 0x002626DC,  # RGB(220, 38, 38)
}


def _pick_font(candidates: tuple[str, ...], fallback: str = "Segoe UI") -> str:
    """Pick the highest-craft installed Windows 11 font family."""
    return candidates[0] if candidates else fallback


UI_FONT = "Segoe UI Variable Text"
MONO_FONT = "Cascadia Mono"


def signal_existing_instance_or_acquire() -> tuple[bool, Optional[int]]:
    """If an instance is already running, signal it to pop up and return (False, None)."""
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


def _apply_win11_dwm_styling(widget: ctk.CTk, border_colorref: int) -> None:
    """Enable native Windows 11 hardware rounded corners, OS elevation shadow, and 1px border."""
    try:
        raw_hwnd = widget.winfo_id()
        parent_hwnd = ctypes.windll.user32.GetParent(raw_hwnd)
        hwnd = parent_hwnd if parent_hwnd else raw_hwnd

        dwmapi = ctypes.windll.dwmapi
        dark = ctypes.c_int(1)
        corner = ctypes.c_int(DWMWCP_ROUND)
        border = wintypes.DWORD(border_colorref)

        dwmapi.DwmSetWindowAttribute(
            hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, ctypes.byref(dark), ctypes.sizeof(dark)
        )
        dwmapi.DwmSetWindowAttribute(
            hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, ctypes.byref(corner), ctypes.sizeof(corner)
        )
        dwmapi.DwmSetWindowAttribute(
            hwnd, DWMWA_BORDER_COLOR, ctypes.byref(border), ctypes.sizeof(border)
        )
    except Exception:
        pass


class CompanionCommandBar:
    """Raycast / Spotlight-grade floating command palette & system tray controller."""

    BAR_WIDTH = 680
    BAR_HEIGHT = 104

    def __init__(self, start_minimized: bool = False, smoke_ui_ms: Optional[int] = None) -> None:
        ctk.set_appearance_mode("dark")

        self.root = ctk.CTk()
        self.root.title("Antigravity")
        self.root.configure(fg_color=THEME["bg_shell"])
        self.root.resizable(False, False)
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)

        ico_path = ensure_ico_file()
        try:
            self.root.iconbitmap(str(ico_path))
        except Exception:
            pass

        self._drag_x = 0
        self._drag_y = 0
        self._visible = True
        self._quitting = False
        self._auto_send_voice = False
        self._has_input_text = False
        self._history: list[str] = []
        self._history_idx: int = 0
        self._smoke_ui_ms = smoke_ui_ms
        self._event_handle: Optional[int] = None

        self.bridge = AntigravityBridge()
        self.bridge_status: BridgeStatus = self.bridge.check_connectivity()

        self._init_vector_icons()

        self.speech = LocalSpeechEngine(on_event=self._on_speech_event_threadsafe)
        self.hotkeys = GlobalHotkeyManager(
            on_toggle_bar=lambda: self._ui_call(self.toggle_visibility),
            on_emergency_stop=lambda: self._ui_call(
                lambda: self.engage_emergency_stop(source="global_hotkey_ctrl_shift_f12")
            ),
        )
        self.tray_icon: Optional[pystray.Icon] = None

        self._position_top_center()
        self._build_ui()
        self._bind_shortcuts()

        # Apply native Windows 11 DWM rounded corners, drop shadow & 1px border
        self.root.update_idletasks()
        _apply_win11_dwm_styling(self.root, THEME["dwm_border_normal"])

        self._refresh_stop_ui()
        self._refresh_bridge_badge()
        self._sync_submit_pill_state()

        # Start background services
        self.hotkeys.start(timeout=1.5)
        self._update_hotkey_hint()
        threading.Thread(target=self._init_speech_bg, daemon=True).start()
        self._start_tray_icon()

        if start_minimized and not smoke_ui_ms:
            self.hide_bar()

        self.root.after(1200, self._periodic_poll)

        if self._smoke_ui_ms is not None:
            self.root.after(self._smoke_ui_ms, self.quit_app)

    def _ui_call(self, fn: Callable[[], Any]) -> None:
        if self._quitting:
            return
        try:
            self.root.after(0, fn)
        except RuntimeError:
            pass

    def _init_vector_icons(self) -> None:
        """Pre-render 4x-supersampled anti-aliased vector icons for crisp HiDPI rendering."""
        self.ic_brand = ctk.CTkImage(
            dark_image=draw_brand_glyph(20, (236, 236, 242, 255)), size=(18, 18)
        )
        self.ic_mic = ctk.CTkImage(
            dark_image=draw_mic_glyph(18, (204, 204, 214, 255)), size=(16, 16)
        )
        self.ic_wave = ctk.CTkImage(
            dark_image=draw_waveform_glyph(18, (252, 165, 165, 255)), size=(16, 16)
        )
        self.ic_send_ready = ctk.CTkImage(
            dark_image=draw_arrow_up_glyph(16, (11, 11, 14, 255)), size=(15, 15)
        )
        self.ic_send_idle = ctk.CTkImage(
            dark_image=draw_arrow_up_glyph(16, (110, 110, 122, 255)), size=(15, 15)
        )
        self.ic_stop_sq = ctk.CTkImage(
            dark_image=draw_stop_square_glyph(12, (248, 113, 113, 255)), size=(10, 10)
        )
        self.ic_resume_play = ctk.CTkImage(
            dark_image=draw_play_glyph(12, (110, 231, 183, 255)), size=(10, 10)
        )
        self.ic_plus = ctk.CTkImage(
            dark_image=draw_plus_glyph(12, (158, 158, 169, 255)), size=(11, 11)
        )
        self.dots = {
            "emerald": ctk.CTkImage(dark_image=draw_status_dot(8, (16, 185, 129, 255)), size=(7, 7)),
            "sky": ctk.CTkImage(dark_image=draw_status_dot(8, (228, 228, 235, 255)), size=(7, 7)),
            "amber": ctk.CTkImage(dark_image=draw_status_dot(8, (245, 158, 11, 255)), size=(7, 7)),
            "crimson": ctk.CTkImage(dark_image=draw_status_dot(8, (239, 68, 68, 255)), size=(7, 7)),
            "muted": ctk.CTkImage(dark_image=draw_status_dot(8, (113, 113, 122, 255)), size=(7, 7)),
        }

    def attach_single_instance_watcher(self, event_handle: Optional[int]) -> None:
        """Listen on the Win32 named event so re-launching the Desktop shortcut summons us."""
        if not event_handle:
            return
        self._event_handle = event_handle

        def _watch() -> None:
            kernel32 = ctypes.windll.kernel32
            while not self._quitting:
                res = kernel32.WaitForSingleObject(event_handle, 500)
                if res == WAIT_OBJECT_0 and not self._quitting:
                    self._ui_call(self.show_bar)

        threading.Thread(target=_watch, name="SingleInstanceSummonWatcher", daemon=True).start()

    def _position_top_center(self) -> None:
        try:
            dpi = ctypes.windll.user32.GetDpiForSystem()
            scale = dpi / 96.0 if dpi else 1.0
        except Exception:
            scale = 1.0
        sw = ctypes.windll.user32.GetSystemMetrics(0) or self.root.winfo_screenwidth()
        sh = ctypes.windll.user32.GetSystemMetrics(1) or self.root.winfo_screenheight()
        phys_w = int(self.BAR_WIDTH * scale)
        x = max(24, (sw - phys_w) // 2)
        # Spotlight / Raycast upper-third optical anchor (~16% from top)
        y = max(64, int(sh * 0.16))
        self.root.geometry(f"{self.BAR_WIDTH}x{self.BAR_HEIGHT}+{x}+{y}")

    def _build_ui(self) -> None:
        # Edge-to-edge shell (DWM provides the native Win11 rounded corners, shadow & 1px border)
        self.shell = ctk.CTkFrame(
            self.root,
            fg_color=THEME["bg_shell"],
            corner_radius=0,
            border_width=0,
        )
        self.shell.pack(fill="both", expand=True)

        # ── Tier 1: Spotlight / Raycast Command Stage (64px, dead-center optical alignment) ──
        self.stage = ctk.CTkFrame(
            self.shell,
            fg_color=THEME["bg_shell"],
            height=64,
            corner_radius=0,
        )
        self.stage.pack(fill="x", padx=18)
        self.stage.pack_propagate(False)

        self.stage_row = ctk.CTkFrame(self.stage, fg_color="transparent")
        self.stage_row.pack(fill="x", expand=True)

        # Left minimal geometric brand anchor (draggable)
        self.brand_lbl = ctk.CTkLabel(
            self.stage_row,
            text="",
            image=self.ic_brand,
            width=24,
            height=34,
        )
        self.brand_lbl.pack(side="left", padx=(0, 12))

        # Right-side action cluster inside stage (packed right-to-left so entry fills middle)
        self.send_btn = ctk.CTkButton(
            self.stage_row,
            text="",
            image=self.ic_send_idle,
            width=34,
            height=34,
            corner_radius=9,
            fg_color=THEME["cta_idle_bg"],
            hover_color=THEME["cta_idle_hover"],
            border_width=0,
            command=self.submit_command,
        )
        self.send_btn.pack(side="right", padx=(6, 0))

        self.mic_btn = ctk.CTkButton(
            self.stage_row,
            text="",
            image=self.ic_mic,
            width=34,
            height=34,
            corner_radius=9,
            fg_color=THEME["pill_bg"],
            hover_color=THEME["pill_hover"],
            border_color=THEME["pill_border"],
            border_width=1,
            command=self.toggle_voice_capture,
        )
        self.mic_btn.pack(side="right", padx=(6, 0))

        # Seamless borderless command input
        self.cmd_entry = ctk.CTkEntry(
            self.stage_row,
            height=34,
            corner_radius=0,
            border_width=0,
            fg_color=THEME["bg_shell"],
            text_color=THEME["text_primary"],
            placeholder_text_color=THEME["placeholder"],
            font=ctk.CTkFont(family=UI_FONT, size=15),
            placeholder_text="Ask Antigravity to control your PC…",
        )
        self.cmd_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.cmd_entry.bind("<KeyRelease>", self._on_entry_changed)

        # ── 1px Precision Hairline Divider ──
        self.divider = ctk.CTkFrame(
            self.shell,
            fg_color=THEME["divider"],
            height=1,
            corner_radius=0,
        )
        self.divider.pack(fill="x")

        # ── Tier 2: Recessed Precision Status & Action Footer (39px) ──
        self.footer = ctk.CTkFrame(
            self.shell,
            fg_color=THEME["bg_footer"],
            height=39,
            corner_radius=0,
        )
        self.footer.pack(fill="both", expand=True)
        self.footer.pack_propagate(False)

        self.footer_inner = ctk.CTkFrame(self.footer, fg_color="transparent")
        self.footer_inner.pack(fill="both", expand=True, padx=18)

        # Left: 7px anti-aliased status dot + calm human status + connection pill
        self.status_dot_lbl = ctk.CTkLabel(
            self.footer_inner,
            text="",
            image=self.dots["muted"],
            width=10,
        )
        self.status_dot_lbl.pack(side="left", padx=(0, 7))

        self.status_lbl = ctk.CTkLabel(
            self.footer_inner,
            text="Starting voice…",
            font=ctk.CTkFont(family=UI_FONT, size=11),
            text_color=THEME["text_secondary"],
            anchor="w",
        )
        self.status_lbl.pack(side="left", padx=(0, 8))

        self.mode_badge = ctk.CTkLabel(
            self.footer_inner,
            text="Direct",
            font=ctk.CTkFont(family=MONO_FONT, size=10),
            fg_color=THEME["keycap_bg"],
            text_color=THEME["text_muted"],
            corner_radius=5,
            padx=7,
            pady=0,
            height=19,
        )
        self.mode_badge.pack(side="left")

        # Right-side disciplined Raycast action bar (clean spacing, zero clutter)
        self.hide_btn = ctk.CTkButton(
            self.footer_inner,
            text="Hide",
            width=40,
            height=22,
            corner_radius=6,
            font=ctk.CTkFont(family=UI_FONT, size=11),
            fg_color="transparent",
            hover_color=THEME["pill_bg"],
            text_color=THEME["text_muted"],
            command=self.hide_bar,
        )
        self.hide_btn.pack(side="right", padx=(6, 0))

        # In-place Halt / Resume safety button + paired Esc keycap
        self.esc_keycap = self._make_keycap(self.footer_inner, "Esc")
        self.esc_keycap.pack(side="right", padx=(4, 2))

        self.safety_btn = ctk.CTkButton(
            self.footer_inner,
            text="Halt",
            image=self.ic_stop_sq,
            compound="left",
            width=58,
            height=22,
            corner_radius=6,
            font=ctk.CTkFont(family=UI_FONT, size=11, weight="bold"),
            fg_color=THEME["halt_bg"],
            hover_color=THEME["halt_hover"],
            border_color=THEME["halt_border"],
            border_width=1,
            text_color=THEME["halt_text"],
            command=self._on_safety_btn_clicked,
        )
        self.safety_btn.pack(side="right", padx=(8, 0))

        self.new_chat_btn = ctk.CTkButton(
            self.footer_inner,
            text="New",
            image=self.ic_plus,
            compound="left",
            width=50,
            height=22,
            corner_radius=6,
            font=ctk.CTkFont(family=UI_FONT, size=11),
            fg_color="transparent",
            hover_color=THEME["pill_bg"],
            text_color=THEME["text_secondary"],
            command=self._on_new_chat,
        )
        self.new_chat_btn.pack(side="right", padx=(4, 0))

        self.auto_btn = ctk.CTkButton(
            self.footer_inner,
            text="Auto",
            width=44,
            height=22,
            corner_radius=6,
            font=ctk.CTkFont(family=UI_FONT, size=11),
            fg_color="transparent",
            hover_color=THEME["pill_bg"],
            border_color=THEME["keycap_border"],
            border_width=0,
            text_color=THEME["text_muted"],
            command=self._toggle_auto_send,
        )
        self.auto_btn.pack(side="right", padx=(4, 0))

        self.f2_keycap = self._make_keycap(self.footer_inner, "F2 Voice")
        self.f2_keycap.pack(side="right", padx=(0, 4))

        # Drag window smoothly from brand icon, stage padding, or footer strip
        for drag_widget in (
            self.stage,
            self.stage_row,
            self.brand_lbl,
            self.footer,
            self.footer_inner,
            self.status_lbl,
            self.status_dot_lbl,
        ):
            drag_widget.bind("<ButtonPress-1>", self._start_drag)
            drag_widget.bind("<B1-Motion>", self._on_drag)

    def _make_keycap(self, parent: Any, label: str) -> ctk.CTkLabel:
        """Create a tactile monochrome keycap pill (Raycast / Linear footer style)."""
        return ctk.CTkLabel(
            parent,
            text=label,
            font=ctk.CTkFont(family=MONO_FONT, size=10),
            fg_color=THEME["keycap_bg"],
            text_color=THEME["text_muted"],
            corner_radius=5,
            padx=6,
            pady=0,
            height=19,
        )

    def _bind_shortcuts(self) -> None:
        self.cmd_entry.bind("<Return>", lambda _e: self.submit_command())
        self.cmd_entry.bind("<Up>", self._history_prev)
        self.cmd_entry.bind("<Down>", self._history_next)
        self.root.bind("<Escape>", lambda _e: self.engage_emergency_stop(source="companion_esc_key"))
        self.root.bind("<F2>", lambda _e: self.toggle_voice_capture())
        self.root.bind("<Control-n>", lambda _e: self._on_new_chat())
        self.root.bind("<Control-q>", lambda _e: self.quit_app())

    def _on_entry_changed(self, _event: Any = None) -> None:
        self._sync_submit_pill_state()

    def _sync_submit_pill_state(self) -> None:
        """Light up the submit pill in crisp ivory when input has text; keep muted when empty."""
        has_text = bool(self.cmd_entry.get().strip())
        if has_text == self._has_input_text:
            return
        self._has_input_text = has_text
        if has_text:
            self.send_btn.configure(
                image=self.ic_send_ready,
                fg_color=THEME["cta_ready_bg"],
                hover_color=THEME["cta_ready_hover"],
            )
        else:
            self.send_btn.configure(
                image=self.ic_send_idle,
                fg_color=THEME["cta_idle_bg"],
                hover_color=THEME["cta_idle_hover"],
            )

    def _toggle_auto_send(self) -> None:
        self._auto_send_voice = not self._auto_send_voice
        if self._auto_send_voice:
            self.auto_btn.configure(
                fg_color=THEME["pill_active_bg"],
                border_width=1,
                border_color=THEME["pill_border"],
                text_color=THEME["text_primary"],
            )
            self.set_status("Auto-send enabled for voice dictation", dot="emerald")
        else:
            self.auto_btn.configure(
                fg_color="transparent",
                border_width=0,
                text_color=THEME["text_muted"],
            )
            self.set_status("Auto-send off · review voice text before sending", dot="muted")

    def _on_safety_btn_clicked(self) -> None:
        stopped, _ = is_emergency_stopped()
        if stopped:
            self.resume_from_emergency_stop()
        else:
            self.engage_emergency_stop(source="companion_stop_button")

    def _start_drag(self, event: Any) -> None:
        self._drag_x = event.x_root - self.root.winfo_x()
        self._drag_y = event.y_root - self.root.winfo_y()

    def _on_drag(self, event: Any) -> None:
        nx = event.x_root - self._drag_x
        ny = event.y_root - self._drag_y
        self.root.geometry(f"+{nx}+{ny}")

    def _update_hotkey_hint(self) -> None:
        if self.hotkeys.toggle_registered and self.tray_icon is not None:
            try:
                self.tray_icon.title = f"Antigravity ({self.hotkeys.toggle_label})"
            except Exception:
                pass

    def _init_speech_bg(self) -> None:
        ok = self.speech.start(wait_ready_timeout=5.0)
        self._ui_call(lambda: self._on_speech_ready(ok))

    def _on_speech_ready(self, ok: bool) -> None:
        stopped, _ = is_emergency_stopped()
        if stopped:
            return
        if ok:
            self.set_status("Ready · Offline voice", dot="emerald")
        else:
            self.set_status("Ready · Text input", dot="amber")

    def _on_speech_event_threadsafe(self, evt: dict[str, Any]) -> None:
        self._ui_call(lambda: self._handle_speech_event(evt))

    def _handle_speech_event(self, evt: dict[str, Any]) -> None:
        etype = evt.get("event")
        if etype == "listening":
            self.mic_btn.configure(
                image=self.ic_wave,
                fg_color=THEME["rec_bg"],
                hover_color=THEME["rec_hover"],
                border_color=THEME["rec_border"],
            )
            self.set_status("Listening… speak your command", dot="crimson", color=THEME["text_primary"])
        elif etype == "hypothesis":
            hyp = (evt.get("text") or "").strip()
            if hyp:
                self.set_status(f"“{hyp}…”", dot="crimson", color=THEME["text_primary"])
        elif etype == "result":
            self._reset_mic_button()
            text = (evt.get("text") or "").strip()
            if text:
                self.cmd_entry.delete(0, "end")
                self.cmd_entry.insert(0, text)
                self._sync_submit_pill_state()
                self.cmd_entry.focus_set()
                self.set_status(f"Captured · “{text}”", dot="emerald")
                if self._auto_send_voice:
                    self.submit_command()
        elif etype == "no_mic":
            self._reset_mic_button()
            self.set_status(evt.get("message", "No microphone detected"), dot="amber")
        elif etype == "no_speech":
            self._reset_mic_button()
            self.set_status("No speech heard · press F2 to retry", dot="muted")
        elif etype == "error":
            self._reset_mic_button()
            self.set_status(f"Voice error · {evt.get('message', 'unknown')}", dot="crimson")

    def _reset_mic_button(self) -> None:
        self.mic_btn.configure(
            image=self.ic_mic,
            fg_color=THEME["pill_bg"],
            hover_color=THEME["pill_hover"],
            border_color=THEME["pill_border"],
        )

    def toggle_voice_capture(self) -> None:
        """Start or cancel offline Windows speech capture."""
        if self.speech.listening:
            self.speech.cancel_or_restart()
            self._reset_mic_button()
            self.set_status("Voice capture cancelled", dot="muted")
            return

        stopped, _ = is_emergency_stopped()
        if stopped:
            self.set_status("Halted · click Resume before speaking", dot="crimson", color=THEME["halt_text"])
            return

        self.show_bar()
        if not self.speech.listen_once_async(timeout_seconds=8):
            self.set_status("Offline voice engine unavailable · type below", dot="amber")

    def _on_new_chat(self) -> None:
        self.bridge.reset_conversation()
        self.set_status("New Antigravity session ready", dot="emerald")
        self.cmd_entry.focus_set()

    def _history_prev(self, _event: Any) -> None:
        if not self._history:
            return
        self._history_idx = max(0, self._history_idx - 1)
        self.cmd_entry.delete(0, "end")
        self.cmd_entry.insert(0, self._history[self._history_idx])
        self._sync_submit_pill_state()

    def _history_next(self, _event: Any) -> None:
        if not self._history:
            return
        self._history_idx = min(len(self._history), self._history_idx + 1)
        self.cmd_entry.delete(0, "end")
        if self._history_idx < len(self._history):
            self.cmd_entry.insert(0, self._history[self._history_idx])
        self._sync_submit_pill_state()

    def submit_command(self) -> None:
        """Send user's typed/spoken instruction to Antigravity in a worker thread."""
        text = self.cmd_entry.get().strip()
        if not text:
            self.cmd_entry.focus_set()
            return

        stopped, _ = is_emergency_stopped()
        if stopped:
            self.set_status("Halted · click Resume before sending commands", dot="crimson", color=THEME["halt_text"])
            return

        if not self._history or self._history[-1] != text:
            self._history.append(text)
        self._history_idx = len(self._history)

        self.cmd_entry.delete(0, "end")
        self._sync_submit_pill_state()
        self.send_btn.configure(state="disabled")
        self.set_status(f"Sending · “{text}”", dot="sky", color=THEME["text_primary"])

        def _dispatch() -> None:
            res = self.bridge.send_command(text)
            self._ui_call(lambda: self._on_dispatch_complete(res))

        threading.Thread(target=_dispatch, daemon=True).start()

    def _on_dispatch_complete(self, res: Any) -> None:
        self.send_btn.configure(state="normal")
        self._sync_submit_pill_state()
        self.bridge_status = self.bridge.check_connectivity()
        self._refresh_bridge_badge()
        if res.ok:
            self.set_status(res.message, dot="emerald")
        else:
            self.set_status(res.message, dot="crimson", color=THEME["halt_text"])

    def engage_emergency_stop(self, source: str = "companion_bar") -> None:
        """Trip `EMERGENCY_STOP.flag` immediately to halt all mutating MCP actions."""
        if self.speech.listening:
            self.speech.cancel_or_restart()
            self._reset_mic_button()
        trigger_emergency_stop(
            reason=f"Emergency Stop triggered via {source}",
            source=source,
        )
        self._refresh_stop_ui()
        self.set_status(
            "Halted · All desktop actions paused",
            dot="crimson",
            color=THEME["halt_text"],
        )

    def resume_from_emergency_stop(self) -> None:
        """Clear `EMERGENCY_STOP.flag` so MCP tools can execute again."""
        clear_emergency_stop()
        self._refresh_stop_ui()
        self.set_status("Resumed · Antigravity ready", dot="emerald")
        self.cmd_entry.focus_set()

    def _refresh_stop_ui(self) -> None:
        stopped, _ = is_emergency_stopped()
        if stopped:
            _apply_win11_dwm_styling(self.root, THEME["dwm_border_halted"])
            self.divider.configure(fg_color="#5C191E")
            self.safety_btn.configure(
                text="Resume",
                image=self.ic_resume_play,
                fg_color=THEME["resume_bg"],
                hover_color=THEME["resume_hover"],
                border_color=THEME["resume_border"],
                text_color=THEME["resume_text"],
            )
        else:
            _apply_win11_dwm_styling(self.root, THEME["dwm_border_normal"])
            self.divider.configure(fg_color=THEME["divider"])
            self.safety_btn.configure(
                text="Halt",
                image=self.ic_stop_sq,
                fg_color=THEME["halt_bg"],
                hover_color=THEME["halt_hover"],
                border_color=THEME["halt_border"],
                text_color=THEME["halt_text"],
            )

        if self.tray_icon is not None:
            try:
                self.tray_icon.icon = create_badge_image(stopped=stopped, size=64)
            except Exception:
                pass

    def _refresh_bridge_badge(self) -> None:
        st = self.bridge_status
        if st.mode == "DIRECT_API":
            self.mode_badge.configure(text="Direct", text_color=THEME["text_secondary"])
        elif st.mode == "DEEP_LINK":
            self.mode_badge.configure(text="Clipboard", text_color=THEME["text_secondary"])
        else:
            self.mode_badge.configure(text="Offline", text_color=THEME["text_muted"])

    def set_status(
        self,
        message: str,
        color: str = THEME["text_secondary"],
        dot: Optional[str] = None,
    ) -> None:
        clipped = message if len(message) <= 62 else message[:59] + "…"
        self.status_lbl.configure(text=clipped, text_color=color)
        if dot and dot in self.dots:
            self.status_dot_lbl.configure(image=self.dots[dot])

    def _periodic_poll(self) -> None:
        if self._quitting:
            return
        try:
            self._refresh_stop_ui()

            if self._visible and not self.speech.listening:
                stopped, _ = is_emergency_stopped()
                if not stopped and self.bridge.active_conversation_id and self.bridge_status.mode == "DIRECT_API":
                    conv = self.bridge.get_conversation_state()
                    state = (conv or {}).get("state") or {}
                    run_state = state.get("runState")
                    if run_state == "RUN_STATE_RUNNING":
                        logs = read_recent_audit_logs(limit=1)
                        if logs:
                            last_tool = logs[-1].get("tool", "working")
                            self.set_status(
                                f"Running · {last_tool}",
                                color=THEME["text_primary"],
                                dot="sky",
                            )
        except Exception:
            pass
        self.root.after(1500, self._periodic_poll)

    def show_bar(self) -> None:
        """Show and focus the floating command palette."""
        self.root.deiconify()
        self.root.lift()
        self.root.attributes("-topmost", True)
        self._visible = True
        stopped, _ = is_emergency_stopped()
        _apply_win11_dwm_styling(
            self.root,
            THEME["dwm_border_halted"] if stopped else THEME["dwm_border_normal"],
        )
        try:
            hwnd = self.root.winfo_id()
            ctypes.windll.user32.SetForegroundWindow(hwnd)
        except Exception:
            pass
        self.cmd_entry.focus_force()

    def hide_bar(self) -> None:
        """Minimize floating bar to the Windows system tray."""
        self.root.withdraw()
        self._visible = False

    def toggle_visibility(self) -> None:
        if self._visible:
            self.hide_bar()
        else:
            self.show_bar()

    def _start_tray_icon(self) -> None:
        stopped, _ = is_emergency_stopped()
        icon_img = create_badge_image(stopped=stopped, size=64)

        menu = pystray.Menu(
            pystray.MenuItem(
                "Toggle Command Bar",
                lambda _icon, _item: self._ui_call(self.toggle_visibility),
                default=True,
            ),
            pystray.MenuItem(
                "Dictate Command",
                lambda _icon, _item: self._ui_call(self.toggle_voice_capture),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Halt Desktop Actions",
                lambda _icon, _item: self._ui_call(
                    lambda: self.engage_emergency_stop(source="system_tray")
                ),
            ),
            pystray.MenuItem(
                "Resume Desktop Actions",
                lambda _icon, _item: self._ui_call(self.resume_from_emergency_stop),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Quit",
                lambda _icon, _item: self._ui_call(self.quit_app),
            ),
        )
        self.tray_icon = pystray.Icon(
            "antigravity_pc_control",
            icon_img,
            "Antigravity (Ctrl+Shift+Space)",
            menu,
        )
        threading.Thread(target=self.tray_icon.run, name="SystemTrayThread", daemon=True).start()

    def quit_app(self) -> None:
        """Cleanly release global hotkeys, speech worker, tray icon, and exit."""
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
            self.root.quit()
            self.root.destroy()
        except Exception:
            pass

    def run(self) -> None:
        self.root.mainloop()


def run_health_check() -> int:
    """Run non-interactive JSON diagnostic check for automated verification."""
    ico = ensure_ico_file()
    bridge = AntigravityBridge()
    b_status = bridge.check_connectivity()

    speech = LocalSpeechEngine()
    stt_ok = speech.start(wait_ready_timeout=5.0)
    rec_id = speech.recognizer_id
    stt_err = speech.last_error
    speech.stop()

    stopped, stop_payload = is_emergency_stopped()

    report = {
        "ok": b_status.healthy and stt_ok and ico.exists(),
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
            "error": stt_err,
        },
        "emergency_stop": {
            "flag_path": str(get_stop_flag_path()),
            "currently_stopped": stopped,
            "payload": stop_payload,
        },
        "icon_path": str(ico),
    }
    print(json.dumps(report, indent=2))
    return 0 if report["ok"] else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Antigravity PC Control Companion Bar")
    parser.add_argument(
        "--minimized",
        action="store_true",
        help="Start hidden in the system tray until Ctrl+Shift+Space is pressed.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Run offline STT + Antigravity bridge + Emergency Stop health check and exit.",
    )
    parser.add_argument(
        "--smoke-ui",
        type=int,
        default=None,
        metavar="MS",
        help="Launch the full GUI + tray + hotkeys for MS milliseconds and exit cleanly.",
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
