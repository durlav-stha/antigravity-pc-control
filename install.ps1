<#
.SYNOPSIS
    One-command Windows 11 installer for Antigravity PC Control.
.DESCRIPTION
    Creates isolated Python virtual environments for the MCP server and Companion Bar,
    safely registers `pc-control` in ~/.gemini/config/mcp_config.json (with .bak backup),
    installs the `pc-control` Antigravity skill, and creates a Desktop shortcut.
#>
[CmdletBinding()]
param(
    [string]$PythonExe = "",
    [switch]$SkipShortcut,
    [switch]$Launch
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "`n=== Antigravity PC Control — Windows 11 Installer ===" -ForegroundColor Cyan

# 1. Locate Python 3.12 (recommended for prebuilt pywin32/pycaw wheels) or fallback 3.10-3.13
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
Write-Host "`n[1/5] Setting up MCP Server virtual environment..." -ForegroundColor Yellow
if (-not (Test-Path $McpVenvPy)) {
    & $PythonExe -m venv (Join-Path $McpDir ".venv")
}
& $McpVenvPy -m pip install --upgrade pip --quiet
& $McpVenvPy -m pip install -r (Join-Path $McpDir "requirements.txt") --quiet
Write-Host "[OK] MCP Server dependencies installed." -ForegroundColor Green

# 3. Setup Companion Bar venv
$CompDir = Join-Path $RepoRoot "companion"
$CompVenvPy = Join-Path $CompDir ".venv\Scripts\python.exe"
Write-Host "`n[2/5] Setting up Companion Command Bar virtual environment..." -ForegroundColor Yellow
if (-not (Test-Path $CompVenvPy)) {
    & $PythonExe -m venv (Join-Path $CompDir ".venv")
}
& $CompVenvPy -m pip install --upgrade pip --quiet
& $CompVenvPy -m pip install -r (Join-Path $CompDir "requirements.txt") --quiet
Write-Host "[OK] Companion Bar dependencies installed." -ForegroundColor Green

# 4. Register pc-control MCP server in ~/.gemini/config/mcp_config.json (preserving all existing servers)
Write-Host "`n[3/5] Registering pc-control MCP server with Antigravity..." -ForegroundColor Yellow
$GeminiConfigDir = Join-Path $env:USERPROFILE ".gemini\config"
$McpConfigPath = Join-Path $GeminiConfigDir "mcp_config.json"
New-Item -ItemType Directory -Force -Path $GeminiConfigDir | Out-Null

$ServerScript = Join-Path $McpDir "server.py"
$configScript = @"
import json, shutil
from pathlib import Path

cfg_path = Path(r"$McpConfigPath")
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
print("Registered pc-control in", cfg_path)
"@
& $McpVenvPy -c $configScript

# 5. Install pc-control Skill
Write-Host "`n[4/5] Installing pc-control Antigravity skill..." -ForegroundColor Yellow
$SkillDestDir = Join-Path $GeminiConfigDir "skills\pc-control"
New-Item -ItemType Directory -Force -Path $SkillDestDir | Out-Null
Copy-Item -Path (Join-Path $RepoRoot "skills\pc-control\SKILL.md") -Destination (Join-Path $SkillDestDir "SKILL.md") -Force
Write-Host "[OK] Skill installed to $SkillDestDir\SKILL.md" -ForegroundColor Green

# 6. Create Desktop shortcut & run health check
Write-Host "`n[5/5] Creating Desktop shortcut & verifying Companion Bar..." -ForegroundColor Yellow
if (-not $SkipShortcut) {
    & $CompVenvPy (Join-Path $CompDir "create_shortcut.py")
}
& $CompVenvPy (Join-Path $CompDir "app.py") --check

Write-Host "`n=== Installation Complete! ===" -ForegroundColor Cyan
Write-Host "1. Restart or reload Antigravity so the 'pc-control' MCP server appears."
Write-Host "2. Launch the floating bar via the Desktop shortcut or .\start_companion.vbs"
Write-Host "3. Press Ctrl+Shift+Space to toggle, F2 for offline voice, Esc to emergency-stop."

if ($Launch) {
    Start-Process -FilePath "wscript.exe" -ArgumentList "`"$(Join-Path $RepoRoot 'start_companion.vbs')`""
}
