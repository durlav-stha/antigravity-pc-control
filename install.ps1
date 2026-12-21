<#
.SYNOPSIS
    One-command Windows 11 installer for Kumari v2.0 (Antigravity, Claude Desktop, Cursor, Windsurf & VS Code).
.DESCRIPTION
    Creates isolated Python virtual environments for the `pc-control` MCP server and Kumari Siri voice bar,
    pre-warms the offline `faster-whisper` base.en INT8 CPU model (gracefully skipped when offline),
    safely registers `pc-control` in your chosen MCP client config(s) (with .bak backup),
    installs the `pc-control` Antigravity skill, creates the Kumari.lnk Desktop shortcut,
    and optionally launches Kumari.
.EXAMPLE
    .\install.ps1 -Launch
    .\install.ps1 -Client ClaudeDesktop
    .\install.ps1 -Client Cursor
    .\install.ps1 -Client All -Launch
#>
[CmdletBinding()]
param(
    [ValidateSet("Antigravity", "ClaudeDesktop", "Cursor", "All")]
    [string]$Client = "Antigravity",
    [string]$PythonExe = "",
    [switch]$SkipShortcut,
    [switch]$SkipModelWarmup,
    [switch]$Launch
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "`n=== Kumari v2.0 — Windows 11 AI Desktop Agent & MCP Installer ($Client) ===" -ForegroundColor Cyan

# 1. Locate Python 3.12 (recommended for prebuilt pywin32/pycaw/ctranslate2 wheels) or fallback 3.10-3.13
if (-not $PythonExe) {
    $candidates = @("py -3.12", "py -3.11", "py -3.13", "python")
    foreach ($cand in $candidates) {
        try {
            $parts = $cand -split " "
            $ver = if ($parts.Count -eq 2) { & $parts[0] $parts[1] -c "import sys; print(sys.executable); print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>$null } else { & $parts[0] -c "import sys; print(sys.executable); print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>$null }
            if ($LASTEXITCODE -eq 0 -and $ver.Count -ge 2) {
                $minor = [int]($ver[1].Split('.')[1])
                if ($minor -ge 10 -and $minor -le 13) {
                    $PythonExe = $ver[0].Trim()
                    Write-Host "[OK] Using Python $($ver[1]) at $PythonExe" -ForegroundColor Green
                    break
                }
            }
        } catch {}
    }
}

if (-not $PythonExe) {
    Write-Error "Python 3.10-3.13 (64-bit, Python 3.12 recommended) is required. Install from https://www.python.org/downloads/ and re-run."
    exit 1
}

# 2. Setup MCP Server venv
$McpDir = Join-Path $RepoRoot "mcp_server"
$McpVenvPy = Join-Path $McpDir ".venv\Scripts\python.exe"
Write-Host "`n[1/6] Setting up pc-control MCP Server virtual environment..." -ForegroundColor Yellow
if (-not (Test-Path $McpVenvPy)) {
    & $PythonExe -m venv (Join-Path $McpDir ".venv")
}
& $McpVenvPy -m pip install --upgrade pip --quiet
& $McpVenvPy -m pip install -r (Join-Path $McpDir "requirements.txt") --quiet
Write-Host "[OK] MCP Server dependencies installed." -ForegroundColor Green

# 3. Setup Kumari Companion Bar venv
$CompDir = Join-Path $RepoRoot "companion"
$CompVenvPy = Join-Path $CompDir ".venv\Scripts\python.exe"
Write-Host "`n[2/6] Setting up Kumari Voice & Siri UI virtual environment..." -ForegroundColor Yellow
if (-not (Test-Path $CompVenvPy)) {
    & $PythonExe -m venv (Join-Path $CompDir ".venv")
}
& $CompVenvPy -m pip install --upgrade pip --quiet
& $CompVenvPy -m pip install -r (Join-Path $CompDir "requirements.txt") --quiet
Write-Host "[OK] Kumari Companion dependencies installed." -ForegroundColor Green

# 4. Pre-warm faster-whisper base.en INT8 model (graceful offline fallback)
Write-Host "`n[3/6] Pre-warming neural faster-whisper base.en INT8 offline voice model..." -ForegroundColor Yellow
if ($SkipModelWarmup) {
    Write-Host "[SKIP] Model warmup skipped (-SkipModelWarmup)." -ForegroundColor DarkGray
} else {
    $WarmupCode = @"
import os
from pathlib import Path

model_name = os.environ.get("KUMARI_WHISPER_MODEL", "base.en")
model_dir = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Kumari" / "models"
model_dir.mkdir(parents=True, exist_ok=True)
threads = min(4, os.cpu_count() or 2)
try:
    from faster_whisper import WhisperModel
    WhisperModel(model_name, device="cpu", compute_type="int8", cpu_threads=threads, download_root=str(model_dir))
    print(f"[OK] Cached faster-whisper model '{model_name}' (int8 CPU) at {model_dir}")
except Exception as exc:
    print(f"[WARN] Could not pre-warm faster-whisper model (offline or blocked): {exc}")
    print("[WARN] Kumari will fall back to Windows System.Speech offline STT until online.")
"@
    try {
        & $CompVenvPy -c $WarmupCode
    } catch {
        Write-Host "[WARN] faster-whisper warmup skipped ($($_.Exception.Message))." -ForegroundColor DarkYellow
    }
}

# Helper to register pc-control in any standard mcpServers JSON config
$ServerScript = Join-Path $McpDir "server.py"
function Register-McpConfig {
    param([string]$ConfigPath, [string]$Label)
    $parent = Split-Path -Parent $ConfigPath
    New-Item -ItemType Directory -Force -Path $parent | Out-Null
    $pySnippet = @"
import json, shutil
from pathlib import Path

cfg_path = Path(r"$ConfigPath")
if cfg_path.exists():
    shutil.copy2(cfg_path, cfg_path.with_suffix(".json.bak"))
    data = json.loads(cfg_path.read_text(encoding="utf-8"))
else:
    data = {}

servers = data.setdefault("mcpServers", {})
servers["pc-control"] = {
    "command": r"$McpVenvPy",
    "args": [r"$ServerScript"],
    "env": {
        "PYTHONIOENCODING": "utf-8",
        "PC_CONTROL_SAFETY_MODE": "standard"
    }
}
cfg_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
print("[OK] Registered pc-control for $Label ->", cfg_path)
"@
    & $McpVenvPy -c $pySnippet
}

# 5. Register MCP server for selected client(s)
Write-Host "`n[4/6] Registering pc-control MCP server..." -ForegroundColor Yellow
$antigravityCfg = Join-Path $env:USERPROFILE ".gemini\config\mcp_config.json"
$claudeCfg = Join-Path $env:APPDATA "Claude\claude_desktop_config.json"
$cursorCfg = Join-Path $env:USERPROFILE ".cursor\mcp.json"

if ($Client -in @("Antigravity", "All")) {
    Register-McpConfig -ConfigPath $antigravityCfg -Label "Google Antigravity"
}
if ($Client -eq "ClaudeDesktop" -or ($Client -eq "All" -and (Test-Path (Split-Path -Parent $claudeCfg)))) {
    Register-McpConfig -ConfigPath $claudeCfg -Label "Claude Desktop"
}
if ($Client -eq "Cursor" -or ($Client -eq "All" -and (Test-Path (Split-Path -Parent $cursorCfg)))) {
    Register-McpConfig -ConfigPath $cursorCfg -Label "Cursor"
}

# 6. Install pc-control Skill (for Antigravity)
Write-Host "`n[5/6] Installing pc-control Antigravity skill..." -ForegroundColor Yellow
if ($Client -in @("Antigravity", "All")) {
    $SkillDestDir = Join-Path $env:USERPROFILE ".gemini\config\skills\pc-control"
    New-Item -ItemType Directory -Force -Path $SkillDestDir | Out-Null
    Copy-Item -Path (Join-Path $RepoRoot "skills\pc-control\SKILL.md") -Destination (Join-Path $SkillDestDir "SKILL.md") -Force
    Write-Host "[OK] Skill installed to $SkillDestDir\SKILL.md" -ForegroundColor Green
} else {
    Write-Host "[SKIP] Antigravity skill skipped for -Client $Client" -ForegroundColor DarkGray
}

# 7. Create Kumari.lnk Desktop shortcut & run health check
Write-Host "`n[6/6] Creating Kumari Desktop shortcut & verifying Kumari v2.0..." -ForegroundColor Yellow
if (-not $SkipShortcut) {
    & $CompVenvPy (Join-Path $CompDir "create_shortcut.py")
}
& $CompVenvPy (Join-Path $CompDir "app.py") --check

Write-Host "`n=== Kumari v2.0 Installation Complete! ===" -ForegroundColor Cyan
Write-Host "1. Restart or reload your MCP client ($Client) so the 8 'pc-control' tools appear."
Write-Host "2. Launch Kumari via the Desktop shortcut (Kumari.lnk) or .\start_kumari.vbs"
Write-Host "3. Press Ctrl+Shift+Space to summon, F2 for offline Whisper voice, Esc to emergency-stop."

if ($Launch) {
    $KumariLauncher = Join-Path $RepoRoot "start_kumari.vbs"
    if (Test-Path $KumariLauncher) {
        Start-Process -FilePath "wscript.exe" -ArgumentList "`"$KumariLauncher`""
    } else {
        Write-Host "[WARN] start_kumari.vbs not found; launching fallback start_companion.vbs" -ForegroundColor DarkYellow
        Start-Process -FilePath "wscript.exe" -ArgumentList "`"$(Join-Path $RepoRoot 'start_companion.vbs')`""
    }
}
