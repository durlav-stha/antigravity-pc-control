"""Create the Windows Desktop Shortcut (`Kumari.lnk`) and clean up the legacy shortcut."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

if __package__ is None or __package__ == "":
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from companion.icon_gen import ensure_ico_file  # noqa: E402

CREATE_NO_WINDOW = 0x08000000


def create_desktop_shortcut() -> Path:
    """Create `Kumari.lnk` on the active Windows Desktop pointing to `start_kumari.vbs`."""
    project_root = Path(__file__).resolve().parent.parent
    vbs_launcher = project_root / "start_kumari.vbs"
    if not vbs_launcher.exists():
        vbs_launcher = project_root / "start_companion.vbs"
    ico_path = ensure_ico_file()

    ps_script = f"""
$ErrorActionPreference = 'Stop'
$wsh = New-Object -ComObject WScript.Shell
$desktopDir = $wsh.SpecialFolders('Desktop')

# Remove legacy Antigravity PC Control shortcut so only one clean Kumari shortcut exists
$legacyLnk = Join-Path $desktopDir 'Antigravity PC Control.lnk'
if (Test-Path $legacyLnk) {{
    Remove-Item -Path $legacyLnk -Force
}}

$lnkPath = Join-Path $desktopDir 'Kumari.lnk'
$sc = $wsh.CreateShortcut($lnkPath)
$sc.TargetPath = "$env:SystemRoot\\System32\\wscript.exe"
$sc.Arguments = '"{vbs_launcher}"'
$sc.WorkingDirectory = '{project_root}'
$sc.IconLocation = '{ico_path},0'
$sc.Description = 'Kumari — Siri Aura Voice & Desktop AI Command Bar (Ctrl+Shift+Space)'
$sc.WindowStyle = 1
$sc.Save()
Write-Output $lnkPath
"""
    proc = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps_script],
        capture_output=True,
        text=True,
        timeout=10,
        creationflags=CREATE_NO_WINDOW,
        check=True,
    )
    shortcut_path = Path(proc.stdout.strip().splitlines()[-1])
    if not shortcut_path.exists():
        raise FileNotFoundError(f"Expected Desktop shortcut was not created at {shortcut_path}")
    return shortcut_path


if __name__ == "__main__":
    created = create_desktop_shortcut()
    print(f"Desktop shortcut created: {created}")
