"""Safe application, document/folder, and URL launcher without arbitrary shell execution."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
from typing import Any
from urllib.parse import urlparse
import webbrowser
import winreg

from pc_control.safety import UnsafeCommandError, validate_launch_target

_FRIENDLY_APP_ALIASES: dict[str, str] = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "calc": "calc.exe",
    "paint": "mspaint.exe",
    "mspaint": "mspaint.exe",
    "explorer": "explorer.exe",
    "file explorer": "explorer.exe",
    "settings": "ms-settings:",
    "windows settings": "ms-settings:",
    "snipping tool": "SnippingTool.exe",
    "character map": "charmap.exe",
    "antigravity": str(
        Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
        / "Programs"
        / "antigravity"
        / "Antigravity.exe"
    ),
}

_SAFE_URI_PREFIXES: tuple[str, ...] = (
    "ms-settings:",
    "calculator:",
    "ms-clock:",
    "ms-photos:",
    "ms-paint:",
    "microsoft.windows.camera:",
)

_BLOCKED_SCRIPT_SUFFIXES = frozenset(
    {
        ".bat",
        ".cmd",
        ".ps1",
        ".vbs",
        ".vbe",
        ".js",
        ".jse",
        ".wsf",
        ".wsh",
        ".hta",
        ".scr",
        ".reg",
        ".msi",
        ".pif",
        ".jar",
        ".com",
        ".docm",
        ".appref-ms",
        ".url",
        ".lnk",
    }
)


def _lookup_registry_app_path(exe_name: str) -> Path | None:
    """Resolve registered Windows applications (e.g., chrome.exe, WINWORD.EXE) via App Paths registry keys."""
    candidates = [exe_name] if exe_name.lower().endswith(".exe") else [f"{exe_name}.exe", exe_name]
    subkey_base = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"

    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for name in candidates:
            try:
                with winreg.OpenKey(root, f"{subkey_base}\\{name}") as key:
                    val, _ = winreg.QueryValueEx(key, "")
                    if val:
                        cleaned = str(val).strip().strip('"')
                        path = Path(os.path.expandvars(cleaned))
                        if path.is_file():
                            return path
            except OSError:
                continue
    return None


def _lookup_start_menu_shortcut(app_query: str) -> Path | None:
    """Search user and system Start Menu `.lnk` entries matching `app_query`."""
    needle = app_query.strip().lower()
    if not needle:
        return None

    roots = [
        Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
        Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
    ]

    exact_match: Path | None = None
    partial_match: Path | None = None

    for root in roots:
        if not root.is_dir():
            continue
        try:
            for lnk in root.rglob("*.lnk"):
                stem = lnk.stem.lower()
                if "uninstall" in stem:
                    continue
                if stem == needle:
                    exact_match = lnk
                    break
                if needle in stem and partial_match is None:
                    partial_match = lnk
        except OSError:
            continue
        if exact_match is not None:
            return exact_match

    return partial_match


def _resolve_executable(app_name: str) -> Path | None:
    """Locate an `.exe` by PATH, App Paths registry, or standard `%LOCALAPPDATA%\\Programs` folders."""
    which_hit = shutil.which(app_name)
    if which_hit:
        hit_path = Path(which_hit)
        if hit_path.suffix.lower() not in _BLOCKED_SCRIPT_SUFFIXES and hit_path.is_file():
            return hit_path

    if not app_name.lower().endswith(".exe"):
        which_exe = shutil.which(f"{app_name}.exe")
        if which_exe:
            hit_path = Path(which_exe)
            if hit_path.is_file():
                return hit_path

    reg_hit = _lookup_registry_app_path(app_name)
    if reg_hit is not None:
        return reg_hit

    local_programs = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs"
    if local_programs.is_dir():
        stem = app_name[:-4] if app_name.lower().endswith(".exe") else app_name
        for candidate in local_programs.glob(f"*/*{stem}*.exe"):
            if "unins" not in candidate.name.lower():
                return candidate

    return None


def launch_target(
    target: str,
    args: list[str] | None = None,
) -> dict[str, Any]:
    """Safely launch an installed application, existing document/folder path, or `http(s)://` URL."""
    validate_launch_target(target, args)
    cleaned = target.strip()
    lower = cleaned.lower()

    # Friendly alias normalization
    if lower in _FRIENDLY_APP_ALIASES:
        cleaned = _FRIENDLY_APP_ALIASES[lower]
        lower = cleaned.lower()
        validate_launch_target(cleaned, args)

    # 1. HTTP / HTTPS Web URLs
    if lower.startswith(("http://", "https://")):
        parsed = urlparse(cleaned)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError(f"Malformed HTTP(S) URL: {cleaned!r}")
        opened = webbrowser.open(cleaned)
        return {
            "kind": "url",
            "target": cleaned,
            "launched": bool(opened),
        }

    # 2. Allowlisted built-in Windows URI schemes (e.g. ms-settings:)
    if any(lower.startswith(prefix) for prefix in _SAFE_URI_PREFIXES):
        os.startfile(cleaned)  # noqa: S606
        return {
            "kind": "windows_uri",
            "target": cleaned,
            "launched": True,
        }

    # 3. Existing local file or directory path
    expanded_path = Path(os.path.expandvars(os.path.expanduser(cleaned)))
    if expanded_path.exists():
        resolved = expanded_path.resolve()
        if resolved.suffix.lower() in _BLOCKED_SCRIPT_SUFFIXES:
            raise UnsafeCommandError(
                f"Direct execution of script/installer file {resolved.name!r} is blocked."
            )
        if resolved.is_file() and resolved.suffix.lower() == ".exe":
            cmd = [str(resolved), *(str(a) for a in (args or []))]
            proc = subprocess.Popen(cmd, shell=False, close_fds=True)  # noqa: S603
            return {
                "kind": "executable",
                "target": str(resolved),
                "args": list(args or []),
                "pid": int(proc.pid),
                "launched": True,
            }

        if args:
            raise ValueError(
                f"CLI `args` can only be passed to `.exe` applications, not document/folder {str(resolved)!r}."
            )
        os.startfile(str(resolved))  # noqa: S606
        return {
            "kind": "directory" if resolved.is_dir() else "file",
            "target": str(resolved),
            "launched": True,
        }

    # 4. Installed executable name (PATH / Registry App Paths / Local Programs)
    exe_path = _resolve_executable(cleaned)
    if exe_path is not None:
        validate_launch_target(str(exe_path), args)
        cmd = [str(exe_path), *(str(a) for a in (args or []))]
        proc = subprocess.Popen(cmd, shell=False, close_fds=True)  # noqa: S603
        return {
            "kind": "executable",
            "target": str(exe_path),
            "requested": target,
            "args": list(args or []),
            "pid": int(proc.pid),
            "launched": True,
        }

    # 5. Start Menu shortcut (.lnk)
    lnk_path = _lookup_start_menu_shortcut(cleaned)
    if lnk_path is not None:
        if args:
            raise ValueError(
                f"Start Menu shortcut {lnk_path.name!r} does not accept raw CLI `args`; pass full `.exe` path if needed."
            )
        os.startfile(str(lnk_path))  # noqa: S606
        return {
            "kind": "start_menu_shortcut",
            "target": str(lnk_path),
            "requested": target,
            "launched": True,
        }

    raise FileNotFoundError(
        f"Could not find installed application, file, folder, or valid URL matching {target!r}."
    )
