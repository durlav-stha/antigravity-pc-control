"""Zero-API-Key Local Bridge from Kumari Companion Bar to Antigravity.

Supports two official, sanctioned dispatch mechanisms (zero external LLM API keys):
1. DIRECT_API Mode (when `ANTIGRAVITY_LS_ADDRESS` & `ANTIGRAVITY_CSRF_TOKEN` are set):
   - Uses local Connect HTTP+JSON `product.v1.ConversationService` (`ListConversations`,
     `CreateConversation`, `GetConversation`) and `agentapi.bat send-message --as-user`
     for multi-turn follow-ups in the same conversation.
2. DEEP_LINK Mode (automatic fallback when launched standalone via Desktop `.lnk`):
   - Copies the formatted command to the Windows clipboard as a backup and triggers
     the registered Windows protocol handler `antigravity://open?prompt=<encoded>`,
     which focuses `Antigravity.exe` with the user's command ready.
"""

from __future__ import annotations

import json
import os
import subprocess
import urllib.error
import urllib.parse
import urllib.request
import winreg
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

ANTIGRAVITY_EXE = Path(
    os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))
) / "Programs" / "antigravity" / "Antigravity.exe"

LANGUAGE_SERVER_EXE = (
    ANTIGRAVITY_EXE.parent / "resources" / "bin" / "language_server.exe"
)

AGENTAPI_BAT = (
    Path(os.environ.get("USERPROFILE", str(Path.home())))
    / ".gemini"
    / "antigravity"
    / "bin"
    / "agentapi.bat"
)

CREATE_NO_WINDOW = 0x08000000


@dataclass
class BridgeStatus:
    """Connectivity diagnosis for the local Antigravity bridge."""

    mode: str  # "DIRECT_API" | "DEEP_LINK" | "UNAVAILABLE"
    healthy: bool
    badge_text: str
    detail: str
    ls_address: Optional[str] = None
    protocol_registered: bool = False
    app_installed: bool = False


@dataclass
class DispatchResult:
    """Outcome of sending a user voice/text prompt to Antigravity."""

    ok: bool
    mode: str
    message: str
    conversation_id: Optional[str] = None
    run_state: Optional[str] = None


def is_antigravity_protocol_registered() -> bool:
    """Check HKCU/HKCR to verify `antigravity://` URI protocol is registered on Windows."""
    for root, subkey in (
        (winreg.HKEY_CLASSES_ROOT, "antigravity"),
        (winreg.HKEY_CURRENT_USER, r"Software\Classes\antigravity"),
    ):
        try:
            with winreg.OpenKey(root, subkey):
                return True
        except OSError:
            continue
    return False


def copy_to_windows_clipboard(text: str) -> bool:
    """Safely copy UTF-8 text to the Windows clipboard without external packages."""
    try:
        proc = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                "[Console]::InputEncoding = [System.Text.Encoding]::UTF8; "
                "$txt = [Console]::In.ReadToEnd(); Set-Clipboard -Value $txt",
            ],
            input=text.encode("utf-8"),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=4,
            creationflags=CREATE_NO_WINDOW,
            check=False,
        )
        return proc.returncode == 0
    except Exception:
        return False


class AntigravityBridge:
    """Local zero-API-key client for dispatching Kumari PC control commands to Antigravity."""

    def __init__(
        self,
        ls_address: Optional[str] = None,
        csrf_token: Optional[str] = None,
        project_id: Optional[str] = None,
        default_model: str = "flash",
    ) -> None:
        self.ls_address = (ls_address or os.environ.get("ANTIGRAVITY_LS_ADDRESS", "")).strip()
        self.csrf_token = (csrf_token or os.environ.get("ANTIGRAVITY_CSRF_TOKEN", "")).strip()
        raw_proj = (project_id or os.environ.get("ANTIGRAVITY_PROJECT_ID", "")).strip()
        self.project_id = "" if raw_proj in ("", "outside-of-project") else raw_proj
        self.default_model = default_model
        self.active_conversation_id: Optional[str] = None

    def _call_conversation_service(
        self, method: str, payload: dict[str, Any], timeout: float = 5.0
    ) -> dict[str, Any]:
        """Invoke Connect HTTP+JSON `product.v1.ConversationService/<Method>`."""
        if not self.ls_address or not self.csrf_token:
            raise RuntimeError("ANTIGRAVITY_LS_ADDRESS or ANTIGRAVITY_CSRF_TOKEN is not set.")

        url = f"http://{self.ls_address}/product.v1.ConversationService/{method}"
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Connect-Protocol-Version": "1",
                "x-antigravity-csrf-token": self.csrf_token,
            },
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}

    def check_connectivity(self) -> BridgeStatus:
        """Verify live connectivity to Antigravity Language Server or Deep-Link handler."""
        protocol_ok = is_antigravity_protocol_registered()
        app_ok = ANTIGRAVITY_EXE.exists()

        if self.ls_address and self.csrf_token:
            try:
                self._call_conversation_service(
                    "ListConversations", {"pageSize": 1, "includeArchived": False}, timeout=3.0
                )
                return BridgeStatus(
                    mode="DIRECT_API",
                    healthy=True,
                    badge_text="● Direct API",
                    detail=f"Connected to Antigravity ConversationService ({self.ls_address})",
                    ls_address=self.ls_address,
                    protocol_registered=protocol_ok,
                    app_installed=app_ok,
                )
            except Exception as exc:
                if protocol_ok or app_ok:
                    return BridgeStatus(
                        mode="DEEP_LINK",
                        healthy=True,
                        badge_text="● Deep-Link",
                        detail=f"Direct API unreachable ({exc}); using antigravity:// deep-link",
                        ls_address=self.ls_address,
                        protocol_registered=protocol_ok,
                        app_installed=app_ok,
                    )

        if protocol_ok or app_ok:
            return BridgeStatus(
                mode="DEEP_LINK",
                healthy=True,
                badge_text="● Deep-Link",
                detail="Ready via antigravity:// desktop deep-link + clipboard backup",
                ls_address=None,
                protocol_registered=protocol_ok,
                app_installed=app_ok,
            )

        return BridgeStatus(
            mode="UNAVAILABLE",
            healthy=False,
            badge_text="○ Offline",
            detail="Neither Antigravity Language Server env nor Antigravity.exe was detected.",
            ls_address=None,
            protocol_registered=False,
            app_installed=False,
        )

    @staticmethod
    def format_pc_control_prompt(user_command: str, include_skill_hint: bool = True) -> str:
        """Format user voice/text request so Antigravity engages Kumari (`pc-control` MCP) cleanly."""
        cleaned = user_command.strip()
        if not include_skill_hint:
            return cleaned
        return (
            f"[Kumari · PC Control] Use the `pc-control` skill and MCP tools "
            f"(Observe -> Inspect UI -> Act -> Verify) to perform this request safely:\n{cleaned}"
        )

    def reset_conversation(self) -> None:
        """Start a fresh Antigravity conversation on the next command."""
        self.active_conversation_id = None

    def get_conversation_state(self, conversation_id: Optional[str] = None) -> Optional[dict[str, Any]]:
        """Query `GetConversation` for live `runState` and `summary` in DIRECT_API mode."""
        cid = conversation_id or self.active_conversation_id
        if not cid or not (self.ls_address and self.csrf_token):
            return None
        try:
            data = self._call_conversation_service(
                "GetConversation", {"conversationId": cid}, timeout=3.0
            )
            return data if isinstance(data, dict) else None
        except Exception:
            return None

    def send_command(
        self,
        user_command: str,
        model: Optional[str] = None,
        follow_up: bool = True,
        include_skill_hint: bool = True,
        dry_run: bool = False,
    ) -> DispatchResult:
        """Send a PC control instruction to Antigravity without external LLM API keys."""
        cleaned = user_command.strip()
        if not cleaned:
            return DispatchResult(ok=False, mode="NONE", message="Please enter or speak a command.")

        prompt_text = self.format_pc_control_prompt(cleaned, include_skill_hint=include_skill_hint)
        chosen_model = model or self.default_model
        status = self.check_connectivity()

        if dry_run:
            return DispatchResult(
                ok=status.healthy,
                mode=status.mode,
                message=f"[Dry-Run] Ready to dispatch via {status.mode}: {cleaned}",
                conversation_id=self.active_conversation_id,
            )

        # 1. Direct Connect HTTP+JSON / language_server.exe agentapi mode (shell=False, no cmd.exe/.bat)
        if status.mode == "DIRECT_API":
            if follow_up and self.active_conversation_id and LANGUAGE_SERVER_EXE.exists():
                try:
                    env = os.environ.copy()
                    env["ANTIGRAVITY_LS_ADDRESS"] = self.ls_address
                    env["ANTIGRAVITY_CSRF_TOKEN"] = self.csrf_token
                    proc = subprocess.run(
                        [
                            str(LANGUAGE_SERVER_EXE),
                            "agentapi",
                            "send-message",
                            "--as-user",
                            f"--model={chosen_model}",
                            self.active_conversation_id,
                            prompt_text,
                        ],
                        env=env,
                        capture_output=True,
                        text=True,
                        timeout=10,
                        creationflags=CREATE_NO_WINDOW,
                        shell=False,
                        check=False,
                    )
                    if proc.returncode == 0:
                        return DispatchResult(
                            ok=True,
                            mode="DIRECT_API",
                            message=f"Sent follow-up to conversation {self.active_conversation_id[:8]}…",
                            conversation_id=self.active_conversation_id,
                            run_state="RUN_STATE_RUNNING",
                        )
                except Exception:
                    pass  # Fall through to CreateConversation

            try:
                title_snippet = cleaned[:44] + ("…" if len(cleaned) > 44 else "")
                payload: dict[str, Any] = {
                    "title": f"Kumari: {title_snippet}",
                    "model": chosen_model,
                    "tags": ["pc-control", "kumari"],
                    "prompt": [{"text": prompt_text}],
                }
                if self.project_id:
                    payload["projectId"] = self.project_id

                resp = self._call_conversation_service("CreateConversation", payload, timeout=8.0)
                conv = resp.get("conversation", {}) if isinstance(resp, dict) else {}
                conv_id = conv.get("id") or resp.get("id")
                run_state = (conv.get("state") or {}).get("runState", "RUN_STATE_RUNNING")
                if conv_id:
                    self.active_conversation_id = conv_id
                return DispatchResult(
                    ok=True,
                    mode="DIRECT_API",
                    message=f"Dispatched to Antigravity ({conv_id[:8] if conv_id else 'new chat'}…)",
                    conversation_id=conv_id,
                    run_state=run_state,
                )
            except Exception as exc:
                # If Direct API failed mid-session, fall back gracefully to Deep-Link
                if not (status.protocol_registered or status.app_installed):
                    return DispatchResult(
                        ok=False,
                        mode="DIRECT_API",
                        message=f"Direct API error: {exc}",
                    )

        # 2. Desktop Deep-Link mode (copies full prompt to clipboard & focuses Antigravity.exe)
        if status.protocol_registered or status.app_installed:
            copied = copy_to_windows_clipboard(prompt_text)
            if not copied:
                return DispatchResult(
                    ok=False,
                    mode="DEEP_LINK",
                    message="Could not copy prompt to Windows clipboard in Deep-Link mode.",
                )
            # Cap URI length below Windows ShellExecute ~2048-char limit; clipboard holds full prompt
            encoded = urllib.parse.quote(prompt_text[:500], safe="")[:1500]
            uri = f"antigravity://open?prompt={encoded}"
            try:
                if ANTIGRAVITY_EXE.exists():
                    subprocess.Popen(
                        [str(ANTIGRAVITY_EXE)],
                        creationflags=CREATE_NO_WINDOW,
                        shell=False,
                    )
                elif status.protocol_registered:
                    os.startfile(uri)  # type: ignore[attr-defined]
                return DispatchResult(
                    ok=True,
                    mode="DEEP_LINK",
                    message="Prompt copied to clipboard & Antigravity focused — press Ctrl+V then Enter.",
                )
            except Exception as exc:
                return DispatchResult(
                    ok=False,
                    mode="DEEP_LINK",
                    message=f"Prompt copied to clipboard, but failed to focus Antigravity: {exc}",
                )

        return DispatchResult(
            ok=False,
            mode="UNAVAILABLE",
            message="Antigravity is not installed or reachable on this system.",
        )
