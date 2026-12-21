"""Kumari — Apple Intelligence Siri Aura & Offline Neural Voice Bar for Windows 11.

Design Philosophy (Sacred Kumari Palette x Apple Intelligence Siri):
- Native Windows 11 DWM hardware-rounded corners, OS elevation shadow & borderless edge.
- Flowing 24-frame Siri perimeter aura cycling through Sindoor Crimson (#E11D48),
  Kumkum Vermilion (#F97316), Temple Gold (#FACC15), Lotus Rose (#FB7185),
  and Royal Ruby (#9F1239) around warm velvet-obsidian glass (#11090D / #0B0609).
- Live audio-reactive Apple Siri x Kumari orb with centered sacred Agni Chakshu spark.
- Zero emojis anywhere, zero external API keys, CPU-light (<2% CPU).
"""

from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import json
import math
import sys
import threading
import time
import tkinter as tk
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
from PIL import ImageTk  # noqa: E402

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
    draw_mic_glyph,
    draw_play_glyph,
    draw_plus_glyph,
    draw_status_dot,
    draw_stop_square_glyph,
    draw_waveform_glyph,
    ensure_ico_file,
)
from companion.kumari_visuals import KumariAuraCache, render_siri_orb  # noqa: E402
from companion.speech_engine import LocalSpeechEngine  # noqa: E402

SINGLE_INSTANCE_EVENT_NAME = r"Local\KumariVoiceCommandBarSummon_v2"
ERROR_ALREADY_EXISTS = 183
WAIT_OBJECT_0 = 0x00000000

# Windows 11 DWM Window Attributes
DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWA_BORDER_COLOR = 34
DWMWCP_ROUND = 2
DWMWA_COLOR_NONE = 0xFFFFFFFE

# Sacred Kumari x Velvet Obsidian Design Tokens
THEME = {
    "bg_shell": "#11090D",
    "bg_footer": "#0B0609",
    "divider": "#2C151D",
    "pill_bg": "#1F1117",
    "pill_hover": "#2E1821",
    "pill_active_bg": "#321A24",
    "pill_border": "#3A1F28",
    "keycap_bg": "#170C11",
    "keycap_border": "#2E1922",
    "text_primary": "#FAF5F7",
    "text_secondary": "#C4AFB7",
    "text_muted": "#8A757D",
    "placeholder": "#8A757D",
    # Reactive Temple-Gold / Warm-Ivory submit pill
    "cta_ready_bg": "#FDE68A",
    "cta_ready_hover": "#FEF3C7",
    "cta_idle_bg": "#211319",
    "cta_idle_hover": "#2F1B23",
    # Semantic accents
    "rec_bg": "#331018",
    "rec_hover": "#461520",
    "rec_border": "#E11D48",
    "transcribe_bg": "#2C1F0E",
    "transcribe_border": "#FACC15",
    "halt_bg": "#201016",
    "halt_hover": "#3D151E",
    "halt_border": "#4C1D28",
    "halt_text": "#FDA4AF",
    "resume_bg": "#0F241C",
    "resume_hover": "#14382A",
    "resume_border": "#166534",
    "resume_text": "#6EE7B7",
    # Win32 BGR COLORREF values
    "dwm_border_normal": DWMWA_COLOR_NONE,  # Let Kumari's glowing Siri rim define the edge
    "dwm_border_halted": 0x002626DC,        # RGB(220, 38, 38) crisp ruby warning border
}

UI_FONT = "Segoe UI Variable Text"
MONO_FONT = "Cascadia Mono"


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


def _apply_win11_dwm_styling(widget: ctk.CTk, border_colorref: int) -> None:
    """Enable native Windows 11 hardware rounded corners, OS elevation shadow, and dark mode."""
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


def _format_ready_status(speech: Any) -> str:
    """Return a concise, accurate status label for the active offline voice backend."""
    backend = str(getattr(speech, "backend_name", "") or "").lower()
    if "whisper" in backend:
        return "Ready · Whisper Neural"
    return "Ready · Offline voice"


class CompanionCommandBar:
    """Kumari — Apple Intelligence Siri Aura Floating Capsule & System Tray Controller."""

    BAR_WIDTH = 700
    BAR_HEIGHT = 112
    FOOTER_HEIGHT = 40

    def __init__(self, start_minimized: bool = False, smoke_ui_ms: Optional[int] = None) -> None:
        ctk.set_appearance_mode("dark")

        self.root = ctk.CTk()
        self.root.title("Kumari")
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
        self._orb_press_pos: Optional[tuple[int, int]] = None
        self._visible = True
        self._quitting = False
        self._auto_send_voice = False
        self._has_input_text = False
        self._history: list[str] = []
        self._history_idx: int = 0
        self._smoke_ui_ms = smoke_ui_ms
        self._event_handle: Optional[int] = None

        # Animation state (Siri aura + audio-reactive orb)
        self._aura_state = "idle"  # "idle" | "listening" | "transcribing" | "halted"
        self._aura_frame_idx = 0
        self._aura_phase_acc = 0.0
        self._orb_phase = 0.0
        self._current_rms = 0.0
        self._display_rms = 0.0
        self._current_orb_tk: Optional[ImageTk.PhotoImage] = None
        self._last_anim_ts = time.perf_counter()
        self._anim_job: Optional[str] = None

        self.bridge = AntigravityBridge()
        self.bridge_status: BridgeStatus = self.bridge.check_connectivity()

        self._position_top_center()
        self.root.update_idletasks()

        # Detect exact CTK DPI scaling for razor-sharp 1:1 physical canvas graphics
        try:
            self._scale = float(ctk.ScalingTracker.get_window_scaling(self.root)) or 1.0
        except Exception:
            self._scale = 1.0
        self._phys_w = max(1, int(round(self.BAR_WIDTH * self._scale)))
        self._phys_h = max(1, int(round(self.BAR_HEIGHT * self._scale)))
        self._footer_phys_h = max(1, int(round(self.FOOTER_HEIGHT * self._scale)))
        self._orb_phys_size = max(24, int(round(36 * self._scale)))
        self._orb_cx = int(round(38 * self._scale))
        self._orb_cy = int(round(36 * self._scale))

        # Pre-cache 24-frame Kumari Siri aura loops once at startup (<2% CPU during playback)
        corner_phys = max(8, int(round(8.5 * self._scale)))
        self.aura_cache = KumariAuraCache(
            width=self._phys_w,
            height=self._phys_h,
            footer_height=self._footer_phys_h,
            corner_radius=corner_phys,
            scale=self._scale,
            frame_count=24,
        )
        self.aura_cache.build_tk_images()

        self._init_vector_icons()

        self.speech = LocalSpeechEngine(on_event=self._on_speech_event_threadsafe)
        self.hotkeys = GlobalHotkeyManager(
            on_toggle_bar=lambda: self._ui_call(self.toggle_visibility),
            on_emergency_stop=lambda: self._ui_call(
                lambda: self.engage_emergency_stop(source="global_hotkey_ctrl_shift_f12")
            ),
        )
        self.tray_icon: Optional[pystray.Icon] = None

        self._build_ui()
        self._bind_shortcuts()

        # Apply native Windows 11 DWM rounded corners, drop shadow & borderless dark mode
        self.root.update_idletasks()
        _apply_win11_dwm_styling(self.root, THEME["dwm_border_normal"])

        self._refresh_stop_ui()
        self._refresh_bridge_badge()
        self._sync_submit_pill_state()
        self._render_aura_and_orb(force=True)

        # Start background services
        self.hotkeys.start(timeout=1.5)
        self._update_hotkey_hint()
        threading.Thread(target=self._init_speech_bg, daemon=True).start()
        self._start_tray_icon()

        if start_minimized and not smoke_ui_ms:
            self.hide_bar()

        self._schedule_next_anim_tick()
        self.root.after(1200, self._periodic_poll)

        if self._smoke_ui_ms is not None:
            self.root.after(self._smoke_ui_ms, self.quit_app)

    def _ui_call(self, fn: Callable[[], Any]) -> None:
        if self._quitting:
            return
        try:
            self.root.after(0, fn)
        except (RuntimeError, tk.TclError):
            pass

    def _init_vector_icons(self) -> None:
        """Pre-render 4x-supersampled anti-aliased vector icons for crisp HiDPI rendering."""
        self.ic_mic = ctk.CTkImage(
            dark_image=draw_mic_glyph(18, (232, 214, 222, 255)), size=(16, 16)
        )
        self.ic_wave = ctk.CTkImage(
            dark_image=draw_waveform_glyph(18, (253, 224, 71, 255)), size=(16, 16)
        )
        self.ic_send_ready = ctk.CTkImage(
            dark_image=draw_arrow_up_glyph(16, (20, 6, 10, 255)), size=(15, 15)
        )
        self.ic_send_idle = ctk.CTkImage(
            dark_image=draw_arrow_up_glyph(16, (138, 117, 125, 255)), size=(15, 15)
        )
        self.ic_stop_sq = ctk.CTkImage(
            dark_image=draw_stop_square_glyph(12, (251, 113, 133, 255)), size=(10, 10)
        )
        self.ic_resume_play = ctk.CTkImage(
            dark_image=draw_play_glyph(12, (110, 231, 183, 255)), size=(10, 10)
        )
        self.ic_plus = ctk.CTkImage(
            dark_image=draw_plus_glyph(12, (196, 175, 183, 255)), size=(11, 11)
        )
        self.dots = {
            "emerald": ctk.CTkImage(dark_image=draw_status_dot(8, (16, 185, 129, 255)), size=(7, 7)),
            "gold": ctk.CTkImage(dark_image=draw_status_dot(8, (250, 204, 21, 255)), size=(7, 7)),
            "sky": ctk.CTkImage(dark_image=draw_status_dot(8, (253, 230, 138, 255)), size=(7, 7)),
            "amber": ctk.CTkImage(dark_image=draw_status_dot(8, (249, 115, 22, 255)), size=(7, 7)),
            "crimson": ctk.CTkImage(dark_image=draw_status_dot(8, (225, 29, 72, 255)), size=(7, 7)),
            "muted": ctk.CTkImage(dark_image=draw_status_dot(8, (138, 117, 125, 255)), size=(7, 7)),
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
        y = max(64, int(sh * 0.16))
        self.root.geometry(f"{self.BAR_WIDTH}x{self.BAR_HEIGHT}+{x}+{y}")

    def _s(self, logical_px: float) -> int:
        """Convert logical UI coordinate to physical canvas pixel coordinate."""
        return int(round(logical_px * self._scale))

    def _build_ui(self) -> None:
        # Full-bleed tk.Canvas rendering the animated Kumari Siri Aura backdrop & glowing orb
        self.canvas = tk.Canvas(
            self.root,
            width=self._phys_w,
            height=self._phys_h,
            bg=THEME["bg_shell"],
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack(fill="both", expand=True)

        initial_aura = self.aura_cache.get_tk_frame("idle", 0)
        self._aura_item = self.canvas.create_image(0, 0, anchor="nw", image=initial_aura)

        # Seamless floating Kumari Siri Orb directly on canvas (no clipping box!)
        orb_pil = render_siri_orb(0.0, 0.0, "idle", size=self._orb_phys_size)
        self._current_orb_tk = ImageTk.PhotoImage(orb_pil)
        self._orb_item = self.canvas.create_image(
            self._orb_cx, self._orb_cy, anchor="center", image=self._current_orb_tk
        )

        # ── Tier 1: Command Stage Controls (optical center y = 36) ──
        stage_cy = self._s(36)

        self.cmd_entry = ctk.CTkEntry(
            self.canvas,
            width=516,
            height=34,
            corner_radius=0,
            border_width=0,
            fg_color=THEME["bg_shell"],
            bg_color=THEME["bg_shell"],
            text_color=THEME["text_primary"],
            placeholder_text_color=THEME["placeholder"],
            font=ctk.CTkFont(family=UI_FONT, size=15),
            placeholder_text="Ask Kumari anything…",
        )
        self.canvas.create_window(
            self._s(68), stage_cy, window=self.cmd_entry, anchor="w"
        )
        self.cmd_entry.bind("<KeyRelease>", self._on_entry_changed)

        self.mic_btn = ctk.CTkButton(
            self.canvas,
            text="",
            image=self.ic_mic,
            width=36,
            height=36,
            corner_radius=10,
            fg_color=THEME["pill_bg"],
            hover_color=THEME["pill_hover"],
            bg_color=THEME["bg_shell"],
            border_color=THEME["pill_border"],
            border_width=1,
            command=self.toggle_voice_capture,
        )
        self.canvas.create_window(
            self._s(620), stage_cy, window=self.mic_btn, anchor="center"
        )

        self.send_btn = ctk.CTkButton(
            self.canvas,
            text="",
            image=self.ic_send_idle,
            width=36,
            height=36,
            corner_radius=10,
            fg_color=THEME["cta_idle_bg"],
            hover_color=THEME["cta_idle_hover"],
            bg_color=THEME["bg_shell"],
            border_width=0,
            command=self.submit_command,
        )
        self.canvas.create_window(
            self._s(664), stage_cy, window=self.send_btn, anchor="center"
        )

        # ── Tier 2: Whisper-Quiet Precision Footer (optical center y = 92) ──
        footer_cy = self._s(92)

        self.footer_left = ctk.CTkFrame(
            self.canvas,
            fg_color=THEME["bg_footer"],
            bg_color=THEME["bg_footer"],
            corner_radius=0,
            height=26,
        )
        self.canvas.create_window(
            self._s(18), footer_cy, window=self.footer_left, anchor="w"
        )

        self.status_dot_lbl = ctk.CTkLabel(
            self.footer_left,
            text="",
            image=self.dots["muted"],
            width=10,
            fg_color=THEME["bg_footer"],
        )
        self.status_dot_lbl.pack(side="left", padx=(0, 7))

        self.status_lbl = ctk.CTkLabel(
            self.footer_left,
            text="Starting voice…",
            font=ctk.CTkFont(family=UI_FONT, size=11),
            text_color=THEME["text_secondary"],
            fg_color=THEME["bg_footer"],
            anchor="w",
        )
        self.status_lbl.pack(side="left", padx=(0, 8))

        self.mode_badge = ctk.CTkLabel(
            self.footer_left,
            text="Direct",
            font=ctk.CTkFont(family=MONO_FONT, size=10),
            fg_color=THEME["keycap_bg"],
            bg_color=THEME["bg_footer"],
            text_color=THEME["text_muted"],
            corner_radius=5,
            padx=7,
            pady=0,
            height=19,
        )
        self.mode_badge.pack(side="left")

        # Right-side action cluster inside footer
        self.footer_right = ctk.CTkFrame(
            self.canvas,
            fg_color=THEME["bg_footer"],
            bg_color=THEME["bg_footer"],
            corner_radius=0,
            height=26,
        )
        self.canvas.create_window(
            self._s(self.BAR_WIDTH - 18), footer_cy, window=self.footer_right, anchor="e"
        )

        self.hide_btn = ctk.CTkButton(
            self.footer_right,
            text="Hide",
            width=38,
            height=22,
            corner_radius=6,
            font=ctk.CTkFont(family=UI_FONT, size=11),
            fg_color="transparent",
            hover_color=THEME["pill_bg"],
            bg_color=THEME["bg_footer"],
            text_color=THEME["text_muted"],
            command=self.hide_bar,
        )
        self.hide_btn.pack(side="right", padx=(5, 0))

        self.esc_keycap = self._make_keycap(self.footer_right, "Esc")
        self.esc_keycap.pack(side="right", padx=(4, 2))

        self.safety_btn = ctk.CTkButton(
            self.footer_right,
            text="Halt",
            image=self.ic_stop_sq,
            compound="left",
            width=58,
            height=22,
            corner_radius=6,
            font=ctk.CTkFont(family=UI_FONT, size=11, weight="bold"),
            fg_color=THEME["halt_bg"],
            hover_color=THEME["halt_hover"],
            bg_color=THEME["bg_footer"],
            border_color=THEME["halt_border"],
            border_width=1,
            text_color=THEME["halt_text"],
            command=self._on_safety_btn_clicked,
        )
        self.safety_btn.pack(side="right", padx=(6, 0))

        self.new_chat_btn = ctk.CTkButton(
            self.footer_right,
            text="New",
            image=self.ic_plus,
            compound="left",
            width=48,
            height=22,
            corner_radius=6,
            font=ctk.CTkFont(family=UI_FONT, size=11),
            fg_color="transparent",
            hover_color=THEME["pill_bg"],
            bg_color=THEME["bg_footer"],
            text_color=THEME["text_secondary"],
            command=self._on_new_chat,
        )
        self.new_chat_btn.pack(side="right", padx=(4, 0))

        self.auto_btn = ctk.CTkButton(
            self.footer_right,
            text="Auto",
            width=42,
            height=22,
            corner_radius=6,
            font=ctk.CTkFont(family=UI_FONT, size=11),
            fg_color="transparent",
            hover_color=THEME["pill_bg"],
            bg_color=THEME["bg_footer"],
            border_color=THEME["keycap_border"],
            border_width=0,
            text_color=THEME["text_muted"],
            command=self._toggle_auto_send,
        )
        self.auto_btn.pack(side="right", padx=(4, 0))

        self.f2_keycap = self._make_keycap(self.footer_right, "F2 Voice")
        self.f2_keycap.pack(side="right", padx=(0, 4))

        # Bind canvas drag + clickable Siri orb (short click toggles voice, drag moves window)
        self.canvas.bind("<ButtonPress-1>", self._on_canvas_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_canvas_release)

        for drag_widget in (self.footer_left, self.status_lbl, self.status_dot_lbl, self.footer_right):
            drag_widget.bind("<ButtonPress-1>", self._start_drag)
            drag_widget.bind("<B1-Motion>", self._on_drag)

    def _make_keycap(self, parent: Any, label: str) -> ctk.CTkLabel:
        """Create a tactile velvet-obsidian keycap pill."""
        return ctk.CTkLabel(
            parent,
            text=label,
            font=ctk.CTkFont(family=MONO_FONT, size=10),
            fg_color=THEME["keycap_bg"],
            bg_color=THEME["bg_footer"],
            text_color=THEME["text_muted"],
            corner_radius=5,
            padx=6,
            pady=0,
            height=19,
        )

    def _is_over_orb(self, x: int, y: int) -> bool:
        dx = x - self._orb_cx
        dy = y - self._orb_cy
        hit_r = self._orb_phys_size * 0.62
        return (dx * dx + dy * dy) <= (hit_r * hit_r)

    def _on_canvas_press(self, event: Any) -> None:
        self._start_drag(event)
        if self._is_over_orb(event.x, event.y):
            self._orb_press_pos = (event.x_root, event.y_root)
        else:
            self._orb_press_pos = None

    def _on_canvas_release(self, event: Any) -> None:
        if self._orb_press_pos is not None:
            px, py = self._orb_press_pos
            self._orb_press_pos = None
            if abs(event.x_root - px) <= 5 and abs(event.y_root - py) <= 5:
                self.toggle_voice_capture()

    def _bind_shortcuts(self) -> None:
        self.cmd_entry.bind("<Return>", lambda _e: self.submit_command())
        self.cmd_entry.bind("<Up>", self._history_prev)
        self.cmd_entry.bind("<Down>", self._history_next)
        self.root.bind("<Escape>", lambda _e: self.engage_emergency_stop(source="kumari_esc_key"))
        self.root.bind("<F2>", lambda _e: self.toggle_voice_capture())
        self.root.bind("<Control-n>", lambda _e: self._on_new_chat())
        self.root.bind("<Control-q>", lambda _e: self.quit_app())

    def _on_entry_changed(self, _event: Any = None) -> None:
        self._sync_submit_pill_state()

    def _sync_submit_pill_state(self) -> None:
        """Illuminate submit pill in Temple Gold when input has text; mute when empty."""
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
            self.set_status("Auto-send enabled for voice", dot="emerald")
        else:
            self.auto_btn.configure(
                fg_color="transparent",
                border_width=0,
                text_color=THEME["text_muted"],
            )
            self.set_status("Auto-send off · review before sending", dot="muted")

    def _on_safety_btn_clicked(self) -> None:
        stopped, _ = is_emergency_stopped()
        if stopped:
            self.resume_from_emergency_stop()
        else:
            self.engage_emergency_stop(source="kumari_stop_button")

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
                self.tray_icon.title = f"Kumari ({self.hotkeys.toggle_label})"
            except Exception:
                pass

    # ── Siri Aura & Audio-Reactive Orb Animation Loop ──

    def _set_aura_state(self, state: str) -> None:
        if state == self._aura_state:
            return
        self._aura_state = state
        if state not in ("listening",):
            self._current_rms = 0.0
        self._render_aura_and_orb(force=True)

    def _render_aura_and_orb(self, force: bool = False) -> None:
        if self._quitting:
            return
        mode_map = {
            "idle": "idle",
            "listening": "active",
            "transcribing": "thinking",
            "halted": "halted",
        }
        aura_mode = mode_map.get(self._aura_state, "idle")
        frame = self.aura_cache.get_tk_frame(aura_mode, self._aura_frame_idx)
        if frame is not None:
            self.canvas.itemconfigure(self._aura_item, image=frame)

        orb_pil = render_siri_orb(
            phase=self._orb_phase,
            rms_level=self._display_rms,
            state=self._aura_state,
            size=self._orb_phys_size,
        )
        new_orb_tk = ImageTk.PhotoImage(orb_pil)
        self.canvas.itemconfigure(self._orb_item, image=new_orb_tk)
        self._current_orb_tk = new_orb_tk

    def _schedule_next_anim_tick(self) -> None:
        if self._quitting:
            return
        if not self._visible:
            delay_ms = 250
        elif self._aura_state == "halted":
            delay_ms = 250
        elif self._aura_state in ("listening", "transcribing"):
            delay_ms = 33  # ~30 FPS vibrant Siri aura & audio-reactive orb
        else:
            delay_ms = 66  # ~15 FPS calm breathing aura (<1% CPU)
        self._anim_job = self.root.after(delay_ms, self._tick_animation)

    def _tick_animation(self) -> None:
        if self._quitting:
            return
        now = time.perf_counter()
        dt = min(0.12, max(0.01, now - self._last_anim_ts))
        self._last_anim_ts = now

        if self._visible and self._aura_state != "halted":
            if self._aura_state == "listening":
                # Audio-reactive smoothing + accelerated luminous aura swirl
                self._display_rms += (self._current_rms - self._display_rms) * 0.45
                aura_fps = 14.0 + 14.0 * self._display_rms
                self._orb_phase = (self._orb_phase + dt * (2.6 + 2.8 * self._display_rms)) % (2.0 * math.pi * 100.0)
            elif self._aura_state == "transcribing":
                self._display_rms *= 0.72
                aura_fps = 22.0
                self._orb_phase = (self._orb_phase + dt * 4.4) % (2.0 * math.pi * 100.0)
            else:
                self._display_rms *= 0.6
                aura_fps = 4.2
                self._orb_phase = (self._orb_phase + dt * 1.1) % (2.0 * math.pi * 100.0)

            self._aura_phase_acc += dt * aura_fps
            self._aura_frame_idx = int(self._aura_phase_acc) % self.aura_cache.frame_count
            self._render_aura_and_orb()

        self._schedule_next_anim_tick()

    # ── Voice Engine Lifecycle & Events ──

    def _init_speech_bg(self) -> None:
        ok = self.speech.start(wait_ready_timeout=15.0)
        self._ui_call(lambda: self._on_speech_ready(ok))

    def _on_speech_ready(self, ok: bool) -> None:
        stopped, _ = is_emergency_stopped()
        if stopped:
            return
        if ok:
            self.set_status(_format_ready_status(self.speech), dot="emerald")
        else:
            self.set_status("Ready · Text input", dot="amber")

    def _on_speech_event_threadsafe(self, evt: dict[str, Any]) -> None:
        self._ui_call(lambda: self._handle_speech_event(evt))

    def _handle_speech_event(self, evt: dict[str, Any]) -> None:
        etype = evt.get("event")
        stopped, _ = is_emergency_stopped()

        if etype == "ready":
            if not stopped:
                self.set_status(_format_ready_status(self.speech), dot="emerald")
        elif etype == "listening":
            self._current_rms = 0.08
            self._set_aura_state("listening")
            self.mic_btn.configure(
                image=self.ic_wave,
                fg_color=THEME["rec_bg"],
                hover_color=THEME["rec_hover"],
                border_color=THEME["rec_border"],
            )
            self.set_status("Listening… press F2 when done", dot="crimson", color=THEME["text_primary"])
        elif etype == "level":
            try:
                lvl = float(evt.get("rms", 0.0))
            except (TypeError, ValueError):
                lvl = 0.0
            self._current_rms = max(0.0, min(1.0, lvl))
        elif etype == "transcribing":
            self._current_rms = 0.0
            self._reset_mic_button(transcribing=True)
            self._set_aura_state("transcribing")
            self.set_status("Transcribing…", dot="gold", color=THEME["text_primary"])
        elif etype == "hypothesis":
            hyp = (evt.get("text") or "").strip()
            if hyp:
                self.set_status(f"“{hyp}…”", dot="crimson", color=THEME["text_primary"])
        elif etype == "result":
            self._reset_mic_button()
            self._set_aura_state("halted" if stopped else "idle")
            text = (evt.get("text") or "").strip()
            if text:
                self.cmd_entry.delete(0, "end")
                self.cmd_entry.insert(0, text)
                self._sync_submit_pill_state()
                self.cmd_entry.focus_set()
                self.set_status(f"Captured · “{text}”", dot="emerald")
                if self._auto_send_voice:
                    self.submit_command()
            else:
                self.set_status("No clear speech · press F2 to retry", dot="muted")
        elif etype == "no_mic":
            self._reset_mic_button()
            self._set_aura_state("halted" if stopped else "idle")
            self.set_status(evt.get("message", "No microphone detected"), dot="amber")
        elif etype == "no_speech":
            self._reset_mic_button()
            self._set_aura_state("halted" if stopped else "idle")
            self.set_status("No speech heard · press F2 to retry", dot="muted")
        elif etype == "error":
            self._reset_mic_button()
            self._set_aura_state("halted" if stopped else "idle")
            self.set_status(f"Voice error · {evt.get('message', 'unknown')}", dot="crimson")

    def _reset_mic_button(self, transcribing: bool = False) -> None:
        if transcribing:
            self.mic_btn.configure(
                image=self.ic_wave,
                fg_color=THEME["transcribe_bg"],
                hover_color=THEME["transcribe_bg"],
                border_color=THEME["transcribe_border"],
            )
        else:
            self.mic_btn.configure(
                image=self.ic_mic,
                fg_color=THEME["pill_bg"],
                hover_color=THEME["pill_hover"],
                border_color=THEME["pill_border"],
            )

    def toggle_voice_capture(self) -> None:
        """Start voice capture, or finalize & transcribe immediately when already listening."""
        if self.speech.listening:
            stop_fn = getattr(self.speech, "stop_capture", None)
            if callable(stop_fn):
                stop_fn()
                self._reset_mic_button(transcribing=True)
                self._set_aura_state("transcribing")
                self.set_status("Transcribing…", dot="gold", color=THEME["text_primary"])
            else:
                self.speech.cancel_or_restart()
                self._reset_mic_button()
                self._set_aura_state("idle")
                self.set_status("Voice capture cancelled", dot="muted")
            return

        stopped, _ = is_emergency_stopped()
        if stopped:
            self.set_status("Halted · click Resume before speaking", dot="crimson", color=THEME["halt_text"])
            return

        self.show_bar()
        if not self.speech.listen_once_async(timeout_seconds=10):
            self.set_status("Voice engine unavailable · type below", dot="amber")

    def _on_new_chat(self) -> None:
        self.bridge.reset_conversation()
        self.set_status("New session ready", dot="emerald")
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
        """Send user's typed or spoken command through the local bridge."""
        text = self.cmd_entry.get().strip()
        if not text:
            self.cmd_entry.focus_set()
            return

        stopped, _ = is_emergency_stopped()
        if stopped:
            self.set_status("Halted · click Resume to continue", dot="crimson", color=THEME["halt_text"])
            return

        if not self._history or self._history[-1] != text:
            self._history.append(text)
        self._history_idx = len(self._history)

        self.cmd_entry.delete(0, "end")
        self._sync_submit_pill_state()
        self.send_btn.configure(state="disabled")
        self._set_aura_state("transcribing")
        self.set_status(f"Sending · “{text}”", dot="gold", color=THEME["text_primary"])

        def _dispatch() -> None:
            res = self.bridge.send_command(text)
            self._ui_call(lambda: self._on_dispatch_complete(res))

        threading.Thread(target=_dispatch, daemon=True).start()

    def _on_dispatch_complete(self, res: Any) -> None:
        self.send_btn.configure(state="normal")
        self._sync_submit_pill_state()
        stopped, _ = is_emergency_stopped()
        self._set_aura_state("halted" if stopped else "idle")
        self.bridge_status = self.bridge.check_connectivity()
        self._refresh_bridge_badge()
        if res.ok:
            self.set_status(res.message, dot="emerald")
        else:
            self.set_status(res.message, dot="crimson", color=THEME["halt_text"])

    def engage_emergency_stop(self, source: str = "kumari_bar") -> None:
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
        self.set_status("Resumed · Kumari ready", dot="emerald")
        self.cmd_entry.focus_set()

    def _refresh_stop_ui(self) -> None:
        stopped, _ = is_emergency_stopped()
        if stopped:
            _apply_win11_dwm_styling(self.root, THEME["dwm_border_halted"])
            self._set_aura_state("halted")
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
            if self._aura_state == "halted":
                self._set_aura_state("idle")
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
        # Keep concise so left status never collides with right action controls
        clipped = message if len(message) <= 44 else message[:41] + "…"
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
        """Show and focus the Kumari floating command capsule."""
        self.root.deiconify()
        self.root.lift()
        self.root.attributes("-topmost", True)
        self._visible = True
        stopped, _ = is_emergency_stopped()
        _apply_win11_dwm_styling(
            self.root,
            THEME["dwm_border_halted"] if stopped else THEME["dwm_border_normal"],
        )
        self._render_aura_and_orb(force=True)
        try:
            hwnd = self.root.winfo_id()
            ctypes.windll.user32.SetForegroundWindow(hwnd)
        except Exception:
            pass
        self.cmd_entry.focus_force()

    def hide_bar(self) -> None:
        """Minimize floating capsule to the Windows system tray."""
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
                "Toggle Kumari",
                lambda _icon, _item: self._ui_call(self.toggle_visibility),
                default=True,
            ),
            pystray.MenuItem(
                "Voice Command",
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
                "Quit Kumari",
                lambda _icon, _item: self._ui_call(self.quit_app),
            ),
        )
        self.tray_icon = pystray.Icon(
            "kumari_voice_bar",
            icon_img,
            "Kumari (Ctrl+Shift+Space)",
            menu,
        )
        threading.Thread(target=self.tray_icon.run, name="SystemTrayThread", daemon=True).start()

    def quit_app(self) -> None:
        """Cleanly release animation timer, global hotkeys, speech worker, tray icon, and exit."""
        if self._quitting:
            return
        self._quitting = True
        if self._anim_job is not None:
            try:
                self.root.after_cancel(self._anim_job)
            except Exception:
                pass
            self._anim_job = None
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
    stt_ok = speech.start(wait_ready_timeout=15.0)
    rec_id = speech.recognizer_id
    stt_err = speech.last_error
    backend = str(getattr(speech, "backend_name", "unknown"))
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
            "backend": backend,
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
    parser = argparse.ArgumentParser(description="Kumari — Siri Aura Voice Command Bar")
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
        help="Launch the full Kumari GUI + aura + tray + hotkeys for MS ms and exit cleanly.",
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
