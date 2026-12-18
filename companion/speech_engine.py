"""100% Local Offline Windows Speech-to-Text Engine (`System.Speech`).

Uses Windows built-in `.NET System.Speech.Recognition.SpeechRecognitionEngine`
(desktop recognizer `MS-1033-80-DESK` / `en-US` with `DictationGrammar`) inside a
persistent background PowerShell worker process:
- Zero external API keys, zero cloud calls, zero multi-GB model downloads.
- Pre-loads `.NET System.Speech` once in the background so clicking Mic starts
  listening immediately with live partial hypothesis updates.
- Gracefully reports if no microphone is plugged in without crashing.
"""

from __future__ import annotations

import json
import subprocess
import threading
from typing import Callable, Optional

CREATE_NO_WINDOW = 0x08000000

_PS_SPEECH_WORKER = r"""
[Console]::InputEncoding = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

function Emit-Json($hashtable) {
    $json = $hashtable | ConvertTo-Json -Compress -Depth 4
    [Console]::Out.WriteLine($json)
    [Console]::Out.Flush()
}

try {
    Add-Type -AssemblyName System.Speech -ErrorAction Stop
} catch {
    Emit-Json @{ event = "fatal"; message = "System.Speech assembly unavailable: $($_.Exception.Message)" }
    exit 1
}

$engine = $null
try {
    $culture = [System.Globalization.CultureInfo]::GetCultureInfo("en-US")
    $installed = [System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers()
    $selected = $null
    foreach ($rec in $installed) {
        if ($rec.Culture.Name -eq "en-US") { $selected = $rec; break }
    }
    if ($null -eq $selected -and $installed.Count -gt 0) {
        $selected = $installed[0]
    }
    if ($null -eq $selected) {
        Emit-Json @{ event = "fatal"; message = "No offline Windows Speech recognizer installed." }
        exit 1
    }

    $engine = New-Object System.Speech.Recognition.SpeechRecognitionEngine($selected.Id)
    $dictation = New-Object System.Speech.Recognition.DictationGrammar
    $dictation.Name = "PCControlDictation"
    $engine.LoadGrammar($dictation)
    $engine.InitialSilenceTimeout = [TimeSpan]::FromSeconds(6)
    $engine.BabbleTimeout = [TimeSpan]::FromSeconds(4)
    $engine.EndSilenceTimeout = [TimeSpan]::FromSeconds(1.1)

    Register-ObjectEvent -InputObject $engine -EventName SpeechHypothesized -Action {
        if ($EventArgs.Result -and $EventArgs.Result.Text) {
            $h = @{ event = "hypothesis"; text = $EventArgs.Result.Text } | ConvertTo-Json -Compress
            [Console]::Out.WriteLine($h)
            [Console]::Out.Flush()
        }
    } | Out-Null

    Emit-Json @{
        event = "ready"
        recognizer = $selected.Id
        culture = $selected.Culture.Name
        description = $selected.Description
    }
} catch {
    Emit-Json @{ event = "fatal"; message = "Failed to initialize SpeechRecognitionEngine: $($_.Exception.Message)" }
    exit 1
}

while ($true) {
    $line = [Console]::In.ReadLine()
    if ($null -eq $line) { break }
    $cmd = $line.Trim()
    if ($cmd -eq "" ) { continue }

    if ($cmd -eq "QUIT") {
        Emit-Json @{ event = "stopped" }
        break
    }
    elseif ($cmd -eq "PING") {
        Emit-Json @{ event = "pong"; recognizer = $engine.RecognizerInfo.Id }
    }
    elseif ($cmd.StartsWith("LISTEN")) {
        $parts = $cmd.Split(" ")
        $sec = 8
        if ($parts.Length -ge 2) {
            [int]::TryParse($parts[1], [ref]$sec) | Out-Null
        }
        try {
            $engine.SetInputToDefaultAudioDevice()
        } catch {
            Emit-Json @{
                event = "no_mic"
                message = "No active microphone detected. Connect a mic or type your command."
            }
            continue
        }

        Emit-Json @{ event = "listening"; timeout = $sec }
        try {
            $result = $engine.Recognize([TimeSpan]::FromSeconds($sec))
            $engine.SetInputToNull()
            if ($null -ne $result -and -not [string]::IsNullOrWhiteSpace($result.Text)) {
                Emit-Json @{
                    event = "result"
                    text = $result.Text.Trim()
                    confidence = [math]::Round([double]$result.Confidence, 3)
                }
            } else {
                Emit-Json @{ event = "no_speech"; message = "No speech heard before timeout." }
            }
        } catch {
            try { $engine.SetInputToNull() } catch {}
            Emit-Json @{ event = "error"; message = $_.Exception.Message }
        }
    }
}

if ($null -ne $engine) {
    $engine.Dispose()
}
"""


class LocalSpeechEngine:
    """Thread-safe wrapper around persistent offline Windows `System.Speech` recognizer."""

    def __init__(
        self,
        on_event: Optional[Callable[[dict], None]] = None,
    ) -> None:
        self.on_event = on_event
        self._proc: Optional[subprocess.Popen[str]] = None
        self._reader_thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self.ready = False
        self.listening = False
        self.recognizer_id: Optional[str] = None
        self.last_error: Optional[str] = None

    def start(self, wait_ready_timeout: float = 4.0) -> bool:
        """Spawn the background PowerShell `System.Speech` worker if not already running."""
        ready_event = threading.Event()

        with self._lock:
            if self._proc is not None and self._proc.poll() is None:
                return self.ready

            self.ready = False
            self.last_error = None
            try:
                self._proc = subprocess.Popen(
                    [
                        "powershell.exe",
                        "-NoProfile",
                        "-NonInteractive",
                        "-ExecutionPolicy",
                        "Bypass",
                        "-Command",
                        _PS_SPEECH_WORKER,
                    ],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    bufsize=1,
                    creationflags=CREATE_NO_WINDOW,
                )
            except Exception as exc:
                self.last_error = str(exc)
                return False

            proc = self._proc

            def _reader() -> None:
                assert proc.stdout is not None
                for raw_line in proc.stdout:
                    line = raw_line.strip()
                    if not line or not line.startswith("{"):
                        continue
                    try:
                        evt = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    etype = evt.get("event")
                    if etype == "ready":
                        self.ready = True
                        self.recognizer_id = evt.get("recognizer")
                        ready_event.set()
                    elif etype == "fatal":
                        self.ready = False
                        self.last_error = evt.get("message", "Speech engine fatal error")
                        ready_event.set()
                    elif etype == "listening":
                        self.listening = True
                    elif etype in ("result", "no_speech", "no_mic", "error", "stopped"):
                        self.listening = False

                    if self.on_event is not None:
                        try:
                            self.on_event(evt)
                        except Exception:
                            pass

            self._reader_thread = threading.Thread(
                target=_reader, name="LocalSpeechReader", daemon=True
            )
            self._reader_thread.start()

        ready_event.wait(timeout=wait_ready_timeout)
        return self.ready

    def listen_once_async(self, timeout_seconds: int = 8) -> bool:
        """Trigger an asynchronous single-utterance capture on the worker."""
        if not self.ready:
            if not self.start(wait_ready_timeout=3.0):
                return False
        with self._lock:
            if self._proc is None or self._proc.poll() is not None or self._proc.stdin is None:
                return False
            try:
                self._proc.stdin.write(f"LISTEN {int(timeout_seconds)}\n")
                self._proc.stdin.flush()
                return True
            except OSError:
                return False

    def cancel_or_restart(self) -> None:
        """Abort an active blocking `Recognize()` call immediately by recycling the worker."""
        self.stop()
        threading.Thread(target=self.start, kwargs={"wait_ready_timeout": 3.0}, daemon=True).start()

    def stop(self) -> None:
        """Cleanly shut down the background PowerShell recognizer worker."""
        with self._lock:
            proc = self._proc
            self._proc = None
            self.ready = False
            self.listening = False
        if proc is not None:
            try:
                if proc.stdin:
                    proc.stdin.write("QUIT\n")
                    proc.stdin.flush()
                proc.wait(timeout=1.0)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
