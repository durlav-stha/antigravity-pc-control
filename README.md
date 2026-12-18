<div align="center">

# Antigravity PC Control

**Universal Windows 11 Desktop Control MCP Server & Offline Voice Bar — give Google Antigravity, Claude Desktop, Cursor, Windsurf, or VS Code full hands & eyes on your PC with zero external API keys.**

[![Platform](https://img.shields.io/badge/Windows-11-0078D6?style=flat-square&logo=windows11&logoColor=white)](https://github.com/durlav-stha/antigravity-pc-control)
[![MCP](https://img.shields.io/badge/Protocol-MCP_stdio-111114?style=flat-square)](https://modelcontextprotocol.io/)
[![Clients](https://img.shields.io/badge/Works_With-Antigravity_%7C_Claude_%7C_Cursor_%7C_Windsurf-2563EB?style=flat-square)](#setup-for-any-mcp-client)
[![Zero API Keys](https://img.shields.io/badge/External_API_Keys-None-10B981?style=flat-square)](#why-use-this)
[![Tests](https://github.com/durlav-stha/antigravity-pc-control/actions/workflows/ci.yml/badge.svg)](https://github.com/durlav-stha/antigravity-pc-control/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-A1A1AA?style=flat-square)](LICENSE)

<br />

![Windows 11 Floating Command Bar](docs/command-bar-preview.png)

*Standard MCP `stdio` server (works with any MCP client) · Native Windows 11 DWM floating command bar · 100% offline Windows speech-to-text · Hardware & UI Emergency Stop*

</div>

---

## Why Use This?

Most desktop AI agents force you to pay for separate LLM API keys, bundle 200 MB+ Electron wrappers, or miss buttons on 125%/150% DPI-scaled laptops.

**Antigravity PC Control** turns **any MCP-compatible AI client** into a native Windows 11 desktop agent — with zero extra API keys:

- **Works With Any MCP Client** — Plugs straight into **Google Antigravity**, **Claude Desktop**, **Cursor**, **Windsurf**, and **VS Code Copilot** over standard MCP `stdio`.
- **Zero External API Keys** — Your existing AI client does all the reasoning. Voice dictation runs 100% locally via Windows' built-in `.NET System.Speech` offline recognizer.
- **UI Automation First, Vision When Needed** — Inspects the native Windows UI Automation tree (`uiautomation`) for exact control centers before falling back to numbered-badge screenshots (`mss` + `Pillow`).
- **DPI-Locked Accuracy (`PER_MONITOR_AWARE_V2`)** — Eliminates coordinate drift on 125% / 150% / 200% scaled Windows 11 laptops and multi-monitor setups.
- **Human-in-the-Loop Safety Architecture** — Hardware `Esc` & corner failsafes, shared `EMERGENCY_STOP.flag`, `confirm=True` gates on destructive actions, shell-injection blocking, and a strict safety ceiling so the AI can **never** self-escalate permissions or clear a user-triggered stop.
- **Featherweight Native Floating Bar** — Boots in ~200 ms (~30 MB RAM) with native Windows 11 DWM rounded corners, drop shadow, and 4x-supersampled vector icons — zero Electron bloat.

---

## Architecture

```mermaid
flowchart LR
    U["You (Chat or Voice F2 / Ctrl+Shift+Space)"] --> CLIENT["Any MCP Client\n(Antigravity · Claude Desktop · Cursor · Windsurf)"]
    U -. "Optional Offline Voice Bar" .-> BAR["Win11 DWM Command Bar\n(100% Offline System.Speech)"]
    BAR -. "Direct API / Clipboard" .-> CLIENT
    CLIENT -- "MCP stdio (JSON-RPC)" --> MCP["pc-control MCP Server\n(8 DPI-Aware Windows Tools)"]
    MCP --> WIN["Windows 11 Desktop\n(UIA Tree · mss · SendInput · pycaw)"]
    BAR -. "Halt / Esc / Ctrl+Shift+F12" .-> FLAG["EMERGENCY_STOP.flag\n(Hard-halts all mutations)"]
    FLAG -. "Checked before every mutation" .-> MCP
```

---

## Quick Start (Windows 11)

### Option A: Zero-Clone `uvx` Setup (Fastest — Paste Into Any MCP Client)

No `git clone` required. If you have [`uv`](https://docs.astral.sh/uv/) installed, paste this directly into **Claude Desktop** (`claude_desktop_config.json`), **Cursor** (`~/.cursor/mcp.json`), **Google Antigravity** (`~/.gemini/config/mcp_config.json`), or **Windsurf**:

```json
{
  "mcpServers": {
    "pc-control": {
      "command": "uvx",
      "args": [
        "--python", "3.12",
        "--from", "git+https://github.com/durlav-stha/antigravity-pc-control",
        "antigravity-pc-control"
      ],
      "env": {
        "PYTHONIOENCODING": "utf-8",
        "PC_CONTROL_SAFETY_MODE": "standard"
      }
    }
  }
}
```
*(Once registered on PyPI, `"args": ["antigravity-pc-control"]` works directly too!)*

---

### Option B: Full Install (Includes Native Win11 Offline Voice & Hotkey Bar)

#### Prerequisites
- **Windows 11** (64-bit)
- **Python 3.10–3.13** (64-bit; **Python 3.12 recommended** for prebuilt `pywin32`/`pycaw` wheels)
- Any MCP client: **Google Antigravity**, **Claude Desktop**, **Cursor**, **Windsurf**, or **VS Code**

#### 1-Command Install

```powershell
git clone https://github.com/durlav-stha/antigravity-pc-control.git
cd antigravity-pc-control

# Install for Google Antigravity + launch floating voice bar (default)
.\install.ps1 -Launch

# Or target Claude Desktop / Cursor / All detected clients automatically:
.\install.ps1 -Client ClaudeDesktop
.\install.ps1 -Client Cursor
.\install.ps1 -Client All -Launch
```

What `install.ps1` does automatically:
1. Creates isolated `.venv` environments in `mcp_server/` and `companion/` and installs all dependencies.
2. Safely backs up (`.bak`) and registers `pc-control` in your chosen MCP client config(s), preserving all existing MCP servers.
3. Installs the [`pc-control` agent skill](skills/pc-control/SKILL.md) for Antigravity.
4. Creates the **Antigravity PC Control** Desktop shortcut and runs a health check (`--check`).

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

Reload your AI client and ask it anything: *"Tile Edge and Notepad side by side"*, *"Lower my speaker volume to 30%"*, or *"Open Settings and check my battery."*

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
| **`Enter`** (or `↑` button) | Send command to Antigravity |
| **`↑` / `↓`** | Browse previous command history |
| **`Ctrl + N`** (or `+ New`) | Start a fresh session |
| **`Esc`** / **`Ctrl + Shift + F12`** / **`Halt`** | Immediately trip `EMERGENCY_STOP.flag` and freeze all mutating tools |
| **`Auto`** | Toggle auto-sending dictated voice commands immediately |

---

## Safety & Security Model

1. **Human-Configured Safety Ceiling (`PC_CONTROL_SAFETY_MODE`)** — Defaults to `standard`. Over MCP, an agent can tighten safety (`standard` → `read_only`) but can **never** self-escalate to `permissive`.
2. **Human-Only Emergency Stop Clearance** — Tripping Emergency Stop via `Halt`, `Esc`, `Ctrl+Shift+F12`, or the System Tray writes `EMERGENCY_STOP.flag`. Every mutating tool checks this flag before acting, and the agent is blocked from clearing user-triggered stops. Click **Resume** in the Companion Bar (or delete the flag file) when ready.
3. **Multi-Layer Physical Failsafes** — Holding the physical `Esc` key or slamming your cursor into any monitor corner (`PyAutoGUI` failsafe) aborts execution immediately.
4. **Full Audit Trail** — Every tool call (timestamp, tool, sanitized args, safety mode, status) is logged to `logs/actions.jsonl`.

---

## Development & Testing

```powershell
# Run MCP Server unit + live stdio integration tests (44 tests)
.\mcp_server\.venv\Scripts\python.exe -m pytest .\mcp_server\tests -v

# Run Companion Bar contract, STT, hotkey & live UI smoke tests (7 tests)
.\companion\.venv\Scripts\python.exe -m pytest .\companion\tests -v
```

---

## Open-Source Acknowledgments

Inspired by and built on top of great open-source Windows automation projects:
- [`CursorTouch/Windows-MCP`](https://github.com/CursorTouch/Windows-MCP) — UIA-tree-first + annotated screenshot design pattern
- [`yinkaisheng/Python-UIAutomation-for-Windows`](https://github.com/yinkaisheng/Python-UIAutomation-for-Windows) (`uiautomation`) — Fast native Windows UI Automation bindings
- [`sohelmukadam/mcp-exe-automation`](https://github.com/sohelmukadam/mcp-exe-automation) — Interactive accessibility tree pruning pattern
- [`BoboTiG/python-mss`](https://github.com/BoboTiG/python-mss), [`asweigart/pyautogui`](https://github.com/asweigart/pyautogui), [`AndreMiras/pycaw`](https://github.com/AndreMiras/pycaw), and [`TomSchimansky/CustomTkinter`](https://github.com/TomSchimansky/CustomTkinter)

---

## License

Released under the [MIT License](LICENSE). Built by **[@durlav-stha](https://github.com/durlav-stha)**.
