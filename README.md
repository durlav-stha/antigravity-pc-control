<div align="center">

# Antigravity PC Control

**Give Google Antigravity full voice & vision control over your Windows 11 PC — with zero external API keys.**

[![Platform](https://img.shields.io/badge/Windows-11-0078D6?style=flat-square&logo=windows11&logoColor=white)](https://github.com/durlav-stha/antigravity-pc-control)
[![Python](https://img.shields.io/badge/Python-3.10--3.13-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![MCP](https://img.shields.io/badge/Protocol-MCP_stdio-111114?style=flat-square)](https://modelcontextprotocol.io/)
[![Zero API Keys](https://img.shields.io/badge/External_API_Keys-None-10B981?style=flat-square)](#why-antigravity-pc-control)
[![License: MIT](https://img.shields.io/badge/License-MIT-A1A1AA?style=flat-square)](LICENSE)

<br />

![Antigravity PC Control Floating Command Bar](docs/command-bar-preview.png)

*Native Windows 11 DWM rounded command bar · 100% offline Windows speech recognition · Direct Antigravity dispatch · Instant physical & UI Emergency Stop*

</div>

---

## Why Antigravity PC Control?

Most desktop AI agents force you to pay for separate LLM API keys, run heavy Electron wrappers, or blindly guess screen coordinates on scaled laptop displays.

**Antigravity PC Control** connects **directly to your existing Google Antigravity instance** as a native **Model Context Protocol (MCP) server** paired with a lightweight, Spotlight/Raycast-style Windows 11 floating command bar:

- **Zero External API Keys** — Antigravity's own model is the brain. Voice dictation runs 100% locally via Windows' built-in `.NET System.Speech` offline recognizer.
- **UI Automation First, Vision When Needed** — Uses native Windows UI Automation (`uiautomation`) to return exact interactive element trees and physical pixel centers before falling back to numbered-badge screenshots (`mss` + `Pillow`).
- **DPI-Locked Accuracy (`PER_MONITOR_AWARE_V2`)** — Eliminates coordinate drift on 125% / 150% / 200% scaled Windows 11 displays and multi-monitor setups.
- **Human-in-the-Loop Safety Architecture** — Hardware `Esc` & corner failsafes, shared `EMERGENCY_STOP.flag`, `confirm=True` gates on destructive actions, shell-injection blocking, and a strict safety ceiling so the agent can **never** self-escalate permissions or clear a user-triggered stop.
- **Featherweight Native UI** — Boots in ~200 ms using ~30 MB RAM with native Windows 11 DWM rounded corners, drop shadow, 4x-supersampled vector icons, and zero Electron bloat.

---

## Architecture

```mermaid
flowchart LR
    U["You (Voice F2 / Text / Ctrl+Shift+Space)"] --> BAR["Companion Command Bar\n(Offline Windows STT + Win11 DWM UI)"]
    BAR -- "Direct ConversationService API\n(or Clipboard + Focus fallback)" --> AGY["Google Antigravity\n(Brain & Multimodal Reasoning)"]
    AGY -- "MCP stdio (JSON-RPC)" --> MCP["pc-control MCP Server\n(8 DPI-Aware Windows Tools)"]
    MCP --> WIN["Windows 11 Desktop\n(UIA Tree · mss · SendInput · pycaw)"]
    BAR -. "Halt / Esc / Ctrl+Shift+F12" .-> FLAG["EMERGENCY_STOP.flag\n(Hard-halts all mutations)"]
    FLAG -. "Checked before every mutation" .-> MCP
```

---

## Quick Start (Windows 11)

### Prerequisites
- **Windows 11** (64-bit)
- **Google Antigravity** installed
- **Python 3.10–3.13** (64-bit; **Python 3.12 recommended** for prebuilt `pywin32`/`pycaw` wheels)

### 1-Command Install

```powershell
git clone https://github.com/durlav-stha/antigravity-pc-control.git
cd antigravity-pc-control
.\install.ps1 -Launch
```

What `install.ps1` does automatically:
1. Creates isolated `.venv` environments in `mcp_server/` and `companion/` and installs all dependencies.
2. Backs up `~/.gemini/config/mcp_config.json` to `mcp_config.json.bak` and registers the `pc-control` MCP server (preserving all your existing MCP servers).
3. Installs the [`pc-control` Antigravity skill](skills/pc-control/SKILL.md) to `~/.gemini/config/skills/pc-control/SKILL.md`.
4. Creates the **Antigravity PC Control** Desktop shortcut and runs a health check (`--check`).

**Final step:** Reload or restart **Antigravity** so the 8 `pc-control` MCP tools appear, then start talking to Antigravity in chat or via **`Ctrl + Shift + Space`**!

---

## MCP Tool Reference (8 Native Tools)

All coordinates returned and accepted are **1:1 physical screen pixels** (`PER_MONITOR_AWARE_V2`).

| Tool | Capabilities | Safety Notes |
| :--- | :--- | :--- |
| **`take_screenshot`** | Capture `full_screen`, `monitor`, `window`, or `active_window` with optional downscale metadata & `annotate_ui=True` numbered badge overlay (`1..N`) | Read-only |
| **`inspect_ui`** | Traverse Windows UI Automation tree (WinUI 3, WPF, Chromium, Electron) returning interactive controls, states, bounds, and exact click centers | Read-only |
| **`mouse_action`** | `move`, `click`, `double_click`, `right_click`, `middle_click`, `drag`, `scroll` (`WHEEL_DELTA` scaled) with virtual-screen clamping | Halted by E-Stop & corner failsafe |
| **`keyboard_action`** | Layout-independent Unicode `type_text` (`SendInput`), `press_key`, and `hotkey` | Destructive hotkeys (`Alt+F4`, `Ctrl+W`, `Win+R`, `Win+L`, `Shift+Delete`, and supersets) require `confirm=True` |
| **`window_manage`** | `list` (filters Win11 cloaked ghost windows), `focus` (`AttachThreadInput`), `minimize`, `maximize`, `restore`, `move_resize`, `close` | `close` requires `confirm=True` |
| **`launch_app`** | Safely open installed apps (PATH / Registry App Paths / Start Menu), existing files/folders, `http(s)://` URLs, or `ms-settings:` URIs | `shell=False`; blocks `cmd`, `powershell`, `wmic`, `schtasks`, script extensions (`.bat`, `.ps1`, `.vbs`, `.msi`, `.lnk`, etc.) & shell metacharacters |
| **`system_control`** | Battery/CPU/RAM/disk/display/active-window telemetry (`get_status`), `pycaw` speaker volume & mute, media keys, Unicode clipboard, `lock_screen` | `lock_screen` requires `confirm=True` |
| **`safety_control`** | Inspect mode (`get_status`), tighten mode (`set_mode`), read JSONL audit log (`get_audit_log`), check/trigger Emergency Stop | Enforces `PC_CONTROL_SAFETY_MODE` ceiling; agent cannot self-escalate or clear a human-triggered E-Stop |

---

## Companion Command Bar Shortcuts

| Shortcut / Control | Action |
| :--- | :--- |
| **`Ctrl + Shift + Space`** | Summon or hide the floating command bar from anywhere |
| **`F2`** (or Mic button) | Start / cancel 100% offline Windows voice dictation |
| **`Enter`** (or `↑` button) | Send command directly to Antigravity |
| **`↑` / `↓`** | Browse previous command history |
| **`Ctrl + N`** (or `+ New`) | Start a fresh Antigravity PC Control conversation |
| **`Esc`** / **`Ctrl + Shift + F12`** / **`Halt`** | Immediately trip `EMERGENCY_STOP.flag` and freeze all mutating tools |
| **`Auto`** | Toggle auto-sending dictated voice commands immediately |

---

## Safety & Security Model

1. **Human-Configured Safety Ceiling (`PC_CONTROL_SAFETY_MODE`)** — Defaults to `standard` in `mcp_config.json`. Over MCP, an agent can tighten safety (e.g., `standard` → `read_only`) but can **never** escalate to `permissive`.
2. **Human-Only Emergency Stop Clearance** — Tripping Emergency Stop via `Halt`, `Esc`, `Ctrl+Shift+F12`, or the System Tray writes `EMERGENCY_STOP.flag`. Every mutating tool checks this flag before acting, and the agent is blocked from clearing user-triggered stops. Click **Resume** in the Companion Bar (or delete the flag file) when ready.
3. **Multi-Layer Physical Failsafes** — Holding the physical `Esc` key or slamming your cursor into any monitor corner (`PyAutoGUI` failsafe) aborts execution immediately.
4. **Full Audit Trail** — Every tool call (timestamp, tool, sanitized args, safety mode, status) is appended to `logs/actions.jsonl`.

---

## Development & Testing

```powershell
# Run MCP Server unit + live stdio integration tests (44 tests)
.\mcp_server\.venv\Scripts\python.exe -m pytest .\mcp_server\tests -v

# Run Companion Bar contract, STT, hotkey & live UI smoke tests (7 tests)
.\companion\.venv\Scripts\python.exe -m pytest .\companion\tests -v
```

---

## Project Structure

```text
antigravity-pc-control/
├── mcp_server/                  # Python MCP stdio server (8 Windows tools)
│   ├── server.py                # FastMCP entrypoint & tool registrations
│   ├── pc_control/              # dpi, screen, uia, input_ctrl, windows, launcher, system_ctrl, safety
│   └── tests/                   # 44 unit & live MCP stdio integration tests
├── companion/                   # Native Win11 floating voice/hotkey bar & tray app
│   ├── app.py                   # CustomTkinter + Win11 DWM rounded command palette
│   ├── antigravity_bridge.py    # Direct local ConversationService + Clipboard/Focus fallback
│   ├── speech_engine.py         # 100% offline Windows System.Speech recognizer
│   ├── hotkeys.py               # Zero-admin Win32 RegisterHotKey manager
│   ├── emergency_stop.py        # Shared EMERGENCY_STOP.flag & audit log contract
│   ├── icon_gen.py              # 4x-supersampled vector glyph & .ico generator
│   └── tests/                   # 7 automated bridge, STT, hotkey & GUI smoke tests
├── skills/pc-control/SKILL.md   # Antigravity Observe -> Inspect UI -> Act -> Verify skill
├── docs/command-bar-preview.png # Live UI screenshot
├── install.ps1                  # 1-command Windows 11 setup script
├── start_companion.vbs / .bat   # Silent & console Companion launchers
└── LICENSE                      # MIT License
```

---

## Open-Source Acknowledgments

Inspired by and built on top of great open-source Windows automation work:
- [`CursorTouch/Windows-MCP`](https://github.com/CursorTouch/Windows-MCP) — UIA-tree-first + annotated screenshot design pattern
- [`yinkaisheng/Python-UIAutomation-for-Windows`](https://github.com/yinkaisheng/Python-UIAutomation-for-Windows) (`uiautomation`) — Fast native Windows UI Automation bindings
- [`sohelmukadam/mcp-exe-automation`](https://github.com/sohelmukadam/mcp-exe-automation) — Interactive accessibility tree pruning pattern
- [`BoboTiG/python-mss`](https://github.com/BoboTiG/python-mss), [`asweigart/pyautogui`](https://github.com/asweigart/pyautogui), [`AndreMiras/pycaw`](https://github.com/AndreMiras/pycaw), and [`TomSchimansky/CustomTkinter`](https://github.com/TomSchimansky/CustomTkinter)

---

## License

Released under the [MIT License](LICENSE). Built by **[@durlav-stha](https://github.com/durlav-stha)**.
