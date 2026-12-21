<div align="center">

# Kumari 2.0

**Apple Siri-style Windows 11 Desktop AI Agent, Universal `pc-control` MCP Server & Neural Offline `faster-whisper` Voice Bar — give Google Antigravity, Claude Desktop, Cursor, Windsurf, or VS Code full hands & eyes on your PC with zero external API keys and zero GPU required.**

[![Version](https://img.shields.io/badge/Version-2.0.0-E11D48?style=flat-square)](https://github.com/durlav-stha/antigravity-pc-control/releases)
[![Platform](https://img.shields.io/badge/Windows-11-0078D6?style=flat-square&logo=windows11&logoColor=white)](https://github.com/durlav-stha/antigravity-pc-control)
[![MCP](https://img.shields.io/badge/Protocol-MCP_stdio-11090D?style=flat-square)](https://modelcontextprotocol.io/)
[![Voice](https://img.shields.io/badge/Voice-faster--whisper_INT8_CPU-FACC15?style=flat-square&labelColor=14060A)](#neural-offline-voice-zero-gpu-required)
[![Clients](https://img.shields.io/badge/Works_With-Antigravity_%7C_Claude_%7C_Cursor_%7C_Windsurf_%7C_VS_Code-9F1239?style=flat-square)](#setup-for-any-mcp-client)
[![Zero API Keys](https://img.shields.io/badge/External_API_Keys-None-10B981?style=flat-square)](#why-kumari)
[![Tests](https://github.com/durlav-stha/antigravity-pc-control/actions/workflows/ci.yml/badge.svg)](https://github.com/durlav-stha/antigravity-pc-control/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-A1A1AA?style=flat-square)](LICENSE)

<br />

![Kumari 2.0 — Apple Siri Aura Floating Voice & Command Bar on Windows 11](docs/kumari-preview.png)

*Named after Nepal's Living Goddess · Sacred crimson-saffron-gold Apple Intelligence Siri aura · Offline neural `faster-whisper` INT8 CPU voice · Universal MCP `stdio` server · Hardware & UI Emergency Stop*

</div>

---

## Why Kumari?

Most desktop AI agents lock you behind monthly voice subscriptions, force separate LLM API keys, bundle 200 MB+ Electron wrappers, or miss buttons on 125%/150% DPI-scaled Windows laptops.

**Kumari 2.0** fuses the elegance of **Apple Intelligence Siri**, the sacred visual identity of Nepal's **Kumari** (*Sindoor Crimson `#E11D48` · Kumkum Vermilion `#F97316` · Temple Gold `#FACC15` · Lotus Rose `#FB7185` · Royal Ruby `#9F1239`*, featuring the **Golden Mukut** crown and **Agni Chakshu** vertical fire third-eye emblem), and a rock-solid **Windows 11 desktop control engine**:

- **Zero-GPU Neural Offline Voice (`faster-whisper` INT8 CPU)** — Runs `CTranslate2` INT8 quantized Whisper locally on **any Windows CPU** in **~0.46–0.50 s** (~573 ms cold offline load from cache, zero `ffmpeg.exe`, zero cloud upload, zero GPU needed). Adaptive ambient-noise VAD endpointing, live RMS orb animation, hallucination filtering, and instant fallback to Windows `System.Speech` compete directly with paid voice apps like Wispr Flow and Superwhisper.
- **Apple Intelligence Siri × Kumari Floating Capsule** — Pre-cached 24-frame glowing perimeter aura loop around velvet-obsidian `#11090D` glass with native Windows 11 DWM rounded corners (`DWMWCP_ROUND`), OS drop shadow, and a real-time audio-reactive **Agni Chakshu** orb (`0.34 ms/frame`, `<2% CPU`). Zero Electron bloat.
- **Universal MCP Server (`pc-control`)** — Plugs straight into **Google Antigravity**, **Claude Desktop**, **Cursor**, **Windsurf**, and **VS Code Copilot** over standard MCP `stdio`. Existing `"pc-control"` configs remain 100% compatible.
- **UI Automation First, Vision When Needed** — Walks the native Windows UI Automation tree (`uiautomation`) for exact control centers before falling back to numbered-badge screenshots (`mss` + `Pillow`).
- **DPI-Locked Accuracy (`PER_MONITOR_AWARE_V2`)** — Eliminates coordinate drift on 125% / 150% / 200% scaled Windows 11 laptops and multi-monitor desktops.
- **Human-in-the-Loop Safety Architecture** — Hardware `Esc` & corner failsafes, shared `EMERGENCY_STOP.flag`, `confirm=True` gates on destructive actions, shell-injection blocking, and a strict safety ceiling so the AI can **never** self-escalate permissions or clear a user-triggered stop.

---

## Neural Offline Voice (Zero GPU Required)

Kumari 2.0 replaces brittle legacy speech engines with an in-memory neural dictation pipeline built for real Windows desktop commands:

| Metric | Kumari 2.0 (`faster-whisper` INT8 CPU) | Cloud / Paid Voice Apps |
| :--- | :--- | :--- |
| **Inference Latency** | **~460–500 ms** on standard laptop CPU (`base.en`) | 400–1,200 ms + network round-trip |
| **Cold Load (Cached)** | **~573 ms** (`local_files_only=True`) | Requires login & active internet |
| **GPU Requirement** | **None** (`device="cpu"`, `compute_type="int8"`) | Cloud GPU servers |
| **Privacy** | **100% offline** — audio never leaves your PC | Audio uploaded to third-party servers |
| **Cost** | **Free & MIT open-source** | $10–$20 / month subscriptions |

Highlights:
- **Zero `ffmpeg.exe` dependency:** Streams `16 kHz float32` mono audio directly via `sounddevice` into `numpy` arrays fed straight to `faster-whisper`.
- **Smart Adaptive VAD Endpointing:** Samples ~200 ms ambient noise floor at onset, detects speech smoothly, and finalizes ~0.85 s after trailing silence — or press **`F2`** / click **Mic** while speaking to stop and transcribe immediately.
- **Real-Time Siri Orb Reactivity:** Emits smoothed ~20 Hz perceptual RMS levels so the **Agni Chakshu** orb and crimson-gold aura breathe with your voice.
- **Hallucination Guard & Fallback:** Rejects common Whisper silence artifacts (*"thank you"*, *"thanks for watching"*, prompt bleed) cleanly, and automatically falls back to Windows `.NET System.Speech` when `KUMARI_STT_BACKEND=sapi` or before first model download.
- **Model Configuration:** Override via `KUMARI_WHISPER_MODEL` (`tiny.en`, `base.en` default, `base`, `small.en`, `small`). Cached under `%LOCALAPPDATA%\Kumari\models`.

---

## Architecture

```mermaid
flowchart LR
    U["You (Chat or Voice F2 / Ctrl+Shift+Space)"] --> BAR["Kumari 2.0 Siri Floating Bar\n(Crimson-Gold Aura · Agni Chakshu Orb)"]
    BAR --> STT["faster-whisper INT8 CPU\n(100% Offline · ~480 ms · Adaptive VAD)"]
    STT --> BAR
    BAR -. "Direct API / Clipboard Deep-Link" .-> CLIENT["Any MCP Client\n(Antigravity · Claude · Cursor · Windsurf · VS Code)"]
    U --> CLIENT
    CLIENT -- "MCP stdio (JSON-RPC)" --> MCP["pc-control MCP Server\n(8 DPI-Aware Windows Tools)"]
    MCP --> WIN["Windows 11 Desktop\n(UIA Tree · mss · SendInput · pycaw)"]
    BAR -. "Halt / Esc / Ctrl+Shift+F12" .-> FLAG["EMERGENCY_STOP.flag\n(Hard-halts all mutations)"]
    FLAG -. "Checked before every mutation" .-> MCP
```

---

## Quick Start (Windows 11)

### Option A: Zero-Clone `uvx` Setup (Fastest — Paste Into Any MCP Client)

No `git clone` required. With [`uv`](https://docs.astral.sh/uv/) installed, paste this directly into **Google Antigravity**, **Claude Desktop**, **Cursor**, or **Windsurf**:

```json
{
  "mcpServers": {
    "pc-control": {
      "command": "uvx",
      "args": [
        "--python", "3.12",
        "--from", "git+https://github.com/durlav-stha/antigravity-pc-control",
        "kumari-mcp"
      ],
      "env": {
        "PYTHONIOENCODING": "utf-8",
        "PC_CONTROL_SAFETY_MODE": "standard"
      }
    }
  }
}
```

*(Both `kumari-mcp` and backward-compatible `antigravity-pc-control` console scripts are exposed; runtime state for `pip`/`uvx` installs lives cleanly under `%LOCALAPPDATA%\Kumari`.)*

---

### Option B: Full Install (Includes Kumari Siri Aura UI & Neural Offline Voice)

#### Prerequisites
- **Windows 11** (64-bit)
- **Python 3.10–3.13** (64-bit; **Python 3.12 recommended** for prebuilt `pywin32` / `pycaw` / `ctranslate2` wheels)
- Any MCP client: **Google Antigravity**, **Claude Desktop**, **Cursor**, **Windsurf**, or **VS Code**

#### 1-Command Install

```powershell
git clone https://github.com/durlav-stha/antigravity-pc-control.git
cd antigravity-pc-control

# Install for Google Antigravity + pre-warm Whisper base.en + launch Kumari (default)
.\install.ps1 -Launch

# Or target Claude Desktop / Cursor / All detected clients automatically:
.\install.ps1 -Client ClaudeDesktop
.\install.ps1 -Client Cursor
.\install.ps1 -Client All -Launch

# Optional flags: -SkipModelWarmup, -SkipShortcut
```

What `install.ps1` does automatically:
1. Creates isolated `.venv` environments in `mcp_server/` and `companion/` and installs all dependencies.
2. Pre-warms the `faster-whisper` `base.en` INT8 CPU model into `%LOCALAPPDATA%\Kumari\models` (gracefully skipped when offline).
3. Safely backs up (`.bak`) and registers `pc-control` in your chosen MCP client config(s), preserving all existing MCP servers.
4. Installs the [`pc-control` agent skill](skills/pc-control/SKILL.md) for Antigravity.
5. Creates **`Kumari.lnk`** on your Desktop (with the sacred Kumari icon, cleaning up legacy shortcuts), runs `--check`, and launches `start_kumari.vbs` when `-Launch` is passed.

---

## Setup for Any MCP Client

If you prefer manual configuration, add this `pc-control` entry (replacing `<PATH_TO_REPO>` with your cloned folder path):

<details>
<summary><b>Google Antigravity</b> — <code>%USERPROFILE%\.gemini\config\mcp_config.json</code></summary>

```json
{
  "mcpServers": {
    "pc-control": {
      "command": "<PATH_TO_REPO>\\mcp_server\\.venv\\Scripts\\python.exe",
      "args": ["<PATH_TO_REPO>\\mcp_server\\server.py"],
      "env": {
        "PYTHONIOENCODING": "utf-8",
        "PC_CONTROL_SAFETY_MODE": "standard"
      }
    }
  }
}
```
</details>

<details>
<summary><b>Claude Desktop</b> — <code>%APPDATA%\Claude\claude_desktop_config.json</code></summary>

```json
{
  "mcpServers": {
    "pc-control": {
      "command": "<PATH_TO_REPO>\\mcp_server\\.venv\\Scripts\\python.exe",
      "args": ["<PATH_TO_REPO>\\mcp_server\\server.py"],
      "env": {
        "PYTHONIOENCODING": "utf-8",
        "PC_CONTROL_SAFETY_MODE": "standard"
      }
    }
  }
}
```
</details>

<details>
<summary><b>Cursor</b> — <code>%USERPROFILE%\.cursor\mcp.json</code></summary>

```json
{
  "mcpServers": {
    "pc-control": {
      "command": "<PATH_TO_REPO>\\mcp_server\\.venv\\Scripts\\python.exe",
      "args": ["<PATH_TO_REPO>\\mcp_server\\server.py"],
      "env": {
        "PYTHONIOENCODING": "utf-8",
        "PC_CONTROL_SAFETY_MODE": "standard"
      }
    }
  }
}
```
</details>

<details>
<summary><b>Windsurf / VS Code</b> — <code>mcp_config.json</code> or <code>.vscode/mcp.json</code></summary>

```json
{
  "servers": {
    "pc-control": {
      "type": "stdio",
      "command": "<PATH_TO_REPO>\\mcp_server\\.venv\\Scripts\\python.exe",
      "args": ["<PATH_TO_REPO>\\mcp_server\\server.py"],
      "env": {
        "PYTHONIOENCODING": "utf-8",
        "PC_CONTROL_SAFETY_MODE": "standard"
      }
    }
  }
}
```
</details>

Reload your AI client and press **`F2`** on Kumari: *"Open Microsoft Edge and check my GitHub repository"*, *"Tile Edge and Notepad side by side"*, or *"Lower speaker volume to 30%."*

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

## Kumari Floating Bar Shortcuts

| Shortcut / Control | Action |
| :--- | :--- |
| **`Ctrl + Shift + Space`** | Summon or hide Kumari from anywhere |
| **`F2`** (or Mic button / Orb click) | Start neural offline `faster-whisper` dictation; press again while speaking to finalize & transcribe immediately |
| **`Enter`** (or Temple-Gold arrow pill) | Dispatch command to Antigravity |
| **`Up` / `Down`** | Browse previous command history |
| **`Ctrl + N`** (or `+ New`) | Start a fresh conversation |
| **`Esc`** / **`Ctrl + Shift + F12`** / **`Halt`** | Immediately trip `EMERGENCY_STOP.flag` and freeze all mutating tools |
| **`Auto`** | Toggle auto-sending dictated voice commands immediately |

---

## Safety & Security Model

1. **Human-Configured Safety Ceiling (`PC_CONTROL_SAFETY_MODE`)** — Defaults to `standard`. Over MCP, an agent can tighten safety (`standard` -> `read_only`) but can **never** self-escalate to `permissive`.
2. **Human-Only Emergency Stop Clearance** — Tripping Emergency Stop via `Halt`, `Esc`, `Ctrl+Shift+F12`, or the System Tray writes `EMERGENCY_STOP.flag`. Every mutating tool checks this flag before acting, and the agent is blocked from clearing user-triggered stops. Click **Resume** in Kumari (or delete the flag file) when ready.
3. **Multi-Layer Physical Failsafes** — Holding the physical `Esc` key or slamming your cursor into any monitor corner (`PyAutoGUI` failsafe) aborts execution immediately.
4. **Full Audit Trail** — Every tool call (timestamp, tool, sanitized args, safety mode, status) is logged to `logs/actions.jsonl` (or `%LOCALAPPDATA%\Kumari\logs\actions.jsonl` when installed via `pip`/`uvx`).

---

## Development & Testing

```powershell
# Run MCP Server unit + live stdio integration tests
.\mcp_server\.venv\Scripts\python.exe -m pytest .\mcp_server\tests -v

# Run Kumari Companion Bar, Siri UI, shortcut & real faster-whisper CPU voice tests
.\companion\.venv\Scripts\python.exe -m pytest .\companion\tests -v

# Quick diagnostics
.\companion\.venv\Scripts\python.exe .\companion\app.py --check
```

### Console Scripts (`pip` / `uvx`)

| Command | Purpose |
| :--- | :--- |
| **`kumari`** | Launch the Kumari Siri Aura voice & command bar |
| **`kumari-mcp`** | Start the `pc-control` MCP server over stdio |
| **`antigravity-pc-control`** | Backward-compatible alias for `kumari-mcp` |
| **`antigravity-pc-control-bar`** | Backward-compatible alias for `kumari` |

---

## Open-Source Acknowledgments

Inspired by and built on top of great open-source projects:
- [`SYSTRAN/faster-whisper`](https://github.com/SYSTRAN/faster-whisper) & [`OpenNMT/CTranslate2`](https://github.com/OpenNMT/CTranslate2) — High-speed INT8 CPU neural speech recognition
- [`CursorTouch/Windows-MCP`](https://github.com/CursorTouch/Windows-MCP) — UIA-tree-first + annotated screenshot design pattern
- [`yinkaisheng/Python-UIAutomation-for-Windows`](https://github.com/yinkaisheng/Python-UIAutomation-for-Windows) (`uiautomation`) — Fast native Windows UI Automation bindings
- [`sohelmukadam/mcp-exe-automation`](https://github.com/sohelmukadam/mcp-exe-automation) — Interactive accessibility tree pruning pattern
- [`BoboTiG/python-mss`](https://github.com/BoboTiG/python-mss), [`asweigart/pyautogui`](https://github.com/asweigart/pyautogui), [`AndreMiras/pycaw`](https://github.com/AndreMiras/pycaw), [`spatialaudio/python-sounddevice`](https://github.com/spatialaudio/python-sounddevice), and [`TomSchimansky/CustomTkinter`](https://github.com/TomSchimansky/CustomTkinter)

---

## License

Released under the [MIT License](LICENSE). Built by **[@durlav-stha](https://github.com/durlav-stha)**.
