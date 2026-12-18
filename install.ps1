<#
.SYNOPSIS
    One-command Windows 11 installer for Antigravity PC Control (Antigravity, Claude Desktop, Cursor).
.DESCRIPTION
    Creates isolated Python virtual environments for the MCP server and Companion Bar,
    safely registers `pc-control` in your chosen MCP client config(s) (with .bak backup),
    installs the `pc-control` Antigravity skill, and creates a Desktop shortcut.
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
    [switch]$Launch
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "`n=== Windows 11 PC Control MCP — Installer ($Client) ===" -ForegroundColor Cyan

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

# 4. Register MCP server for selected client(s)
Write-Host "`n[3/5] Registering pc-control MCP server..." -ForegroundColor Yellow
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

# 5. Install pc-control Skill (for Antigravity)
Write-Host "`n[4/5] Installing pc-control Antigravity skill..." -ForegroundColor Yellow
if ($Client -in @("Antigravity", "All")) {
    $SkillDestDir = Join-Path $env:USERPROFILE ".gemini\config\skills\pc-control"
    New-Item -ItemType Directory -Force -Path $SkillDestDir | Out-Null
    Copy-Item -Path (Join-Path $RepoRoot "skills\pc-control\SKILL.md") -Destination (Join-Path $SkillDestDir "SKILL.md") -Force
    Write-Host "[OK] Skill installed to $SkillDestDir\SKILL.md" -ForegroundColor Green
} else {
    Write-Host "[SKIP] Antigravity skill skipped for -Client $Client" -ForegroundColor DarkGray
}

# 6. Create Desktop shortcut & run health check
Write-Host "`n[5/5] Creating Desktop shortcut & verifying Companion Bar..." -ForegroundColor Yellow
if (-not $SkipShortcut) {
    & $CompVenvPy (Join-Path $CompDir "create_shortcut.py")
}
& $CompVenvPy (Join-Path $CompDir "app.py") --check

Write-Host "`n=== Installation Complete! ===" -ForegroundColor Cyan
Write-Host "1. Restart or reload your MCP client ($Client) so the 8 'pc-control' tools appear."
Write-Host "2. Launch the floating bar via the Desktop shortcut or .\start_companion.vbs"
Write-Host "3. Press Ctrl+Shift+Space to toggle, F2 for offline voice, Esc to emergency-stop."

if ($Launch) {
    Start-Process -FilePath "wscript.exe" -ArgumentList "`"$(Join-Path $RepoRoot 'start_companion.vbs')`""
}
