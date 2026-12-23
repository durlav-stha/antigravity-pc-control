"""Universal Zero-GPU Neural Offline Voice Engine for Kumari.

Primary backend:
    `faster-whisper` (CTranslate2 INT8 on CPU) + `sounddevice` + `numpy`.
    - Zero GPU required, zero external API keys, zero `ffmpeg.exe` binary needed.
    - ~140 MB RAM for `base.en` INT8, fast sub-second CPU transcription.
    - Adaptive ambient noise-floor VAD endpointing with live ~20 Hz RMS levels
      so the Kumari Siri orb & aura react smoothly to voice.
    - Press-again-to-finalize (`stop_capture()`) immediately transcribes captured
      speech instead of discarding it.
    - Whisper silence/outro hallucination filter rejects phantom transcripts.

Automatic zero-download fallback:
    Windows built-in `.NET System.Speech.Recognition.SpeechRecognitionEngine`
    (persistent PowerShell worker) if `KUMARI_STT_BACKEND=sapi` or if
    `faster-whisper` cannot be loaded (e.g. offline before model is cached).
"""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Callable, Optional

import numpy as np

CREATE_NO_WINDOW = 0x08000000

SAMPLE_RATE = 16000
CHANNELS = 1
BLOCK_SIZE = 512  # 32 ms per frame at 16 kHz
CALIBRATION_SECONDS = 0.20
MIN_SPEECH_BEFORE_ENDPOINT_S = 0.25
TRAILING_SILENCE_S = 0.85
LEVEL_EMIT_INTERVAL_S = 0.05  # ~20 Hz

DEFAULT_WHISPER_MODEL = "base.en"
SUPPORTED_WHISPER_MODELS = frozenset({"tiny.en", "base.en", "base", "small.en", "small"})

WHISPER_INITIAL_PROMPT = (
    "Windows desktop command for Kumari AI: open Microsoft Edge, Chrome, Notepad, "
    "File Explorer, BlueStacks, Free Fire, GitHub, LinkedIn, VS Code, Cursor, "
    "Claude, Antigravity, Spotify, Settings, volume, mute, screenshot, click, "
    "scroll, minimize, maximize."
)

_NORMALIZED_PROMPT = re.sub(r"[^a-z0-9\s]", "", WHISPER_INITIAL_PROMPT.lower()).strip()

# Exact normalized phrases that Whisper commonly hallucinates on silence/noise.
_HALLUCINATION_STRICT = frozenset(
    {
        "",
        "you",
        "thanks for watching",
        "thank you for watching",
        "please subscribe",
        "like and subscribe",
        "subtitles by",
        "transcribed by",
        "amara org",
        "music",
        "applause",
        "laughter",
        "silence",
        "blank audio",
        "inaudible",
    }
)

_HALLUCINATION_SOFT = frozenset(
    {
        "thank you",
        "thank you very much",
        "thanks",
        "subscribe",
        "bye",
        "bye bye",
        "goodbye",
        "see you next time",
        "see you later",
        "hmm",
        "uh",
        "um",
        "ah",
        "oh",
        "okay",
        "ok",
        "yeah",
        "the end",
    }
)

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
    $dictation.Name = "KumariDictation"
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
    if ($cmd -eq "") { continue }

    if ($cmd -eq "QUIT") {
        Emit-Json @{ event = "stopped" }
        break
    }
    elseif ($cmd -eq "PING") {
        Emit-Json @{ event = "pong"; recognizer = $engine.RecognizerInfo.Id }
    }
    elseif ($cmd.StartsWith("LISTEN")) {
        $parts = $cmd.Split(" ")
        $sec = 10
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
        $sw = [System.Diagnostics.Stopwatch]::StartNew()
        try {
            $result = $engine.Recognize([TimeSpan]::FromSeconds($sec))
            $sw.Stop()
            $engine.SetInputToNull()
            if ($null -ne $result -and -not [string]::IsNullOrWhiteSpace($result.Text)) {
                Emit-Json @{
                    event = "result"
                    text = $result.Text.Trim()
                    confidence = [math]::Round([double]$result.Confidence, 3)
                    latency_ms = [int]$sw.ElapsedMilliseconds
                }
            } else {
                Emit-Json @{ event = "no_speech"; message = "No clear speech detected" }
            }
        } catch {
            $sw.Stop()
            try { $engine.SetInputToNull() } catch {}
            Emit-Json @{ event = "error"; message = $_.Exception.Message }
        }
    }
}

if ($null -ne $engine) {
    $engine.Dispose()
}
"""


def get_models_dir() -> Path:
    """Return the local Whisper model cache directory under `%LOCALAPPDATA%\\Kumari\\models`."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        base = Path(local_app_data)
    else:
        base = Path.home() / "AppData" / "Local"
    models_dir = base / "Kumari" / "models"
    models_dir.mkdir(parents=True, exist_ok=True)
    return models_dir


def resolve_whisper_model_name(requested: Optional[str] = None) -> str:
    """Resolve and sanitize the configured Whisper model name."""
    raw = (requested if requested is not None else os.environ.get("KUMARI_WHISPER_MODEL", "")).strip()
    if not raw:
        return DEFAULT_WHISPER_MODEL
    # Allow supported presets directly; still pass through custom local paths/names if given.
    if raw.lower() in SUPPORTED_WHISPER_MODELS:
        return raw.lower()
    return raw


def normalize_rms_level(raw_rms: float) -> float:
    """Map raw float32 audio RMS onto a smooth perceptual `0.0..1.0` meter scale."""
    if not math.isfinite(raw_rms) or raw_rms <= 0.0025:
        return 0.0
    # Typical conversational speech on laptop mics sits around 0.015 - 0.14 RMS.
    scaled = (raw_rms / 0.14) ** 0.55
    return round(max(0.0, min(1.0, scaled)), 3)


def _normalize_transcript_text(text: str) -> str:
    return re.sub(r"[^a-z0-9\s]", " ", text.lower()).strip()


def is_whisper_hallucination(
    text: str,
    *,
    peak_rms: float,
    avg_no_speech_prob: float = 0.0,
    avg_logprob: float = 0.0,
) -> bool:
    """Return True when a Whisper transcript is likely a silence/noise hallucination."""
    cleaned = (text or "").strip()
    if not cleaned:
        return True

    # Reject punctuation-only artifacts like ".", "...", "-".
    norm = re.sub(r"\s+", " ", _normalize_transcript_text(cleaned))
    if not norm:
        return True

    # Near-zero signal energy cannot be real speech.
    if peak_rms < 0.008:
        return True

    # Very high Whisper no-speech probability.
    if avg_no_speech_prob >= 0.85:
        return True
    if avg_no_speech_prob >= 0.72 and peak_rms < 0.035:
        return True

    # Very poor log-probability on quiet audio.
    if avg_logprob < -1.15 and peak_rms < 0.03:
        return True

    # Prompt-bleed check on quiet/ambiguous audio.
    if len(norm) >= 20 and norm in _NORMALIZED_PROMPT and (
        avg_no_speech_prob >= 0.25 or peak_rms < 0.035
    ):
        return True

    # Classic Whisper silence hallucinations.
    if norm in _HALLUCINATION_STRICT:
        if not (peak_rms >= 0.08 and avg_no_speech_prob < 0.25 and avg_logprob >= -0.45):
            return True

    if norm in _HALLUCINATION_SOFT:
        if avg_no_speech_prob >= 0.35 or peak_rms < 0.04 or avg_logprob < -0.65:
            return True

    # Repetitive phrase loops (e.g., "thank you thank you thank you").
    if "thank you for watching" in norm or "thanks for watching" in norm:
        return True

    return False


class LocalSpeechEngine:
    """Thread-safe offline voice engine using `faster-whisper` INT8 with SAPI fallback."""

    def __init__(
        self,
        on_event: Optional[Callable[[dict[str, Any]], None]] = None,
    ) -> None:
        self.on_event = on_event
        self._lock = threading.Lock()
        self._load_done = threading.Event()
        self._loading = False
        self._stopped = False

        # Public contract state
        self.ready: bool = False
        self.listening: bool = False
        self.recognizer_id: Optional[str] = None
        self.backend_name: str = "uninitialized"
        self.last_error: Optional[str] = None

        # Active backend marker: "whisper" | "sapi" | None
        self._backend: Optional[str] = None

        # faster-whisper state
        self._model_name: str = resolve_whisper_model_name()
        self._whisper_model: Any = None
        self._capture_thread: Optional[threading.Thread] = None
        self._busy: bool = False
        self._stop_capture_event = threading.Event()
        self._cancel_event = threading.Event()

        # SAPI fallback PowerShell subprocess state
        self._proc: Optional[subprocess.Popen[str]] = None
        self._reader_thread: Optional[threading.Thread] = None

    def _emit(self, evt: dict[str, Any]) -> None:
        cb = self.on_event
        if cb is not None:
            try:
                cb(evt)
            except Exception:
                pass

    def start(self, wait_ready_timeout: float = 15.0) -> bool:
        """Initialize the voice engine (loads `faster-whisper` INT8, falls back to SAPI)."""
        with self._lock:
            if self.ready:
                return True
            if self._loading:
                load_evt = self._load_done
            else:
                self._stopped = False
                self._loading = True
                self.last_error = None
                self._load_done = threading.Event()
                load_evt = self._load_done
                threading.Thread(
                    target=self._initialize_worker,
                    name="KumariSpeechInit",
                    daemon=True,
                ).start()

        load_evt.wait(timeout=wait_ready_timeout)
        return self.ready

    def _initialize_worker(self) -> None:
        try:
            forced_backend = os.environ.get("KUMARI_STT_BACKEND", "").strip().lower()
            if forced_backend != "sapi":
                if self._init_whisper():
                    return
                if self._stopped:
                    return

            # Fallback cleanly to zero-download Windows System.Speech worker.
            self._init_sapi()
        finally:
            with self._lock:
                self._loading = False
                self._load_done.set()

    def _init_whisper(self) -> bool:
        whisper_error: Optional[str] = None
        try:
            from faster_whisper import WhisperModel  # type: ignore[import-untyped]
        except Exception as exc:
            self.last_error = f"faster-whisper import failed: {exc}"
            return False

        model_name = resolve_whisper_model_name()
        models_dir = get_models_dir()
        cpu_threads = min(4, os.cpu_count() or 2)

        model = None
        # Fast path: load straight from local cache with zero network requests.
        try:
            model = WhisperModel(
                model_name,
                device="cpu",
                compute_type="int8",
                cpu_threads=cpu_threads,
                download_root=str(models_dir),
                local_files_only=True,
            )
        except Exception:
            # First-time download path when model is not cached yet.
            try:
                model = WhisperModel(
                    model_name,
                    device="cpu",
                    compute_type="int8",
                    cpu_threads=cpu_threads,
                    download_root=str(models_dir),
                    local_files_only=False,
                )
            except Exception as exc:
                whisper_error = f"faster-whisper load failed ({model_name}): {exc}"

        if model is None:
            self.last_error = whisper_error or "faster-whisper model unavailable"
            return False

        with self._lock:
            if self._stopped:
                return False
            self._model_name = model_name
            self._whisper_model = model
            self._backend = "whisper"
            self.backend_name = f"faster-whisper ({model_name} int8)"
            self.recognizer_id = f"faster-whisper-{model_name}-int8"
            self.ready = True
            self.last_error = None

        self._emit(
            {
                "event": "ready",
                "recognizer": self.recognizer_id,
                "backend": self.backend_name,
            }
        )
        return True

    def _init_sapi(self) -> bool:
        ready_event = threading.Event()
        with self._lock:
            if self._stopped:
                return False
            if self._proc is not None and self._proc.poll() is None:
                return self.ready
            try:
                proc = subprocess.Popen(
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
                self.last_error = f"SAPI fallback spawn failed: {exc}"
                return False

            self._proc = proc
            self._backend = "sapi"
            self.backend_name = "system-speech (sapi fallback)"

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
                        with self._lock:
                            self.ready = True
                            self.recognizer_id = evt.get("recognizer")
                            self.backend_name = "system-speech (sapi fallback)"
                        evt["backend"] = self.backend_name
                        ready_event.set()
                    elif etype == "fatal":
                        with self._lock:
                            self.ready = False
                            self.last_error = evt.get("message", "Speech engine fatal error")
                        ready_event.set()
                    elif etype == "listening":
                        self.listening = True
                    elif etype == "result":
                        self.listening = False
                        evt.setdefault("backend", self.backend_name)
                    elif etype in ("no_speech", "no_mic", "error", "stopped"):
                        self.listening = False

                    self._emit(evt)

            self._reader_thread = threading.Thread(
                target=_reader, name="KumariSapiReader", daemon=True
            )
            self._reader_thread.start()

        ready_event.wait(timeout=6.0)
        return self.ready

    def listen_once_async(self, timeout_seconds: int = 10) -> bool:
        """Start an asynchronous single-utterance capture session."""
        if not self.ready:
            if not self.start(wait_ready_timeout=15.0):
                return False

        timeout_s = max(1, int(timeout_seconds))
        with self._lock:
            backend = self._backend
            if backend == "whisper":
                if self._busy or self._whisper_model is None:
                    return False
                self._busy = True
                self._stop_capture_event.clear()
                self._cancel_event.clear()
                t = threading.Thread(
                    target=self._whisper_capture_and_transcribe,
                    args=(timeout_s,),
                    name="KumariWhisperCapture",
                    daemon=True,
                )
                self._capture_thread = t
                t.start()
                return True

            if backend == "sapi":
                if self._proc is None or self._proc.poll() is not None or self._proc.stdin is None:
                    return False
                try:
                    self._proc.stdin.write(f"LISTEN {timeout_s}\n")
                    self._proc.stdin.flush()
                    return True
                except OSError:
                    return False

        return False

    def stop_capture(self) -> None:
        """Finalize active audio capture immediately and transcribe what was spoken."""
        with self._lock:
            backend = self._backend
            is_busy = self._busy
        if backend == "whisper":
            if is_busy:
                self._stop_capture_event.set()
            return
        if backend == "sapi" and self.listening:
            self.cancel_or_restart()

    def cancel_or_restart(self) -> None:
        """Cancel active listening immediately without transcribing (keeps Whisper warm)."""
        with self._lock:
            backend = self._backend
        if backend == "whisper":
            self._cancel_event.set()
            self._stop_capture_event.set()
            self.listening = False
            return

        # SAPI fallback requires recycling the blocking PowerShell Recognize() worker.
        self.stop()
        threading.Thread(target=self.start, kwargs={"wait_ready_timeout": 6.0}, daemon=True).start()

    def stop(self) -> None:
        """Cleanly stop any active capture and release backend resources."""
        with self._lock:
            self._stopped = True
            self._cancel_event.set()
            self._stop_capture_event.set()
            proc = self._proc
            self._proc = None
            capture_thread = self._capture_thread
            self._capture_thread = None
            self.ready = False
            self.listening = False
            self._busy = False
            self._backend = None

        if capture_thread is not None and capture_thread is not threading.current_thread():
            capture_thread.join(timeout=1.5)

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

    def transcribe_audio(
        self,
        audio_np: np.ndarray,
        *,
        apply_energy_gate: bool = True,
    ) -> dict[str, Any]:
        """Transcribe an in-memory 16 kHz mono float32 numpy waveform with `faster-whisper`.

        Returns an event dictionary matching either `{"event": "result", ...}` or
        `{"event": "no_speech", ...}`.
        """
        with self._lock:
            model = self._whisper_model
            backend_name = self.backend_name

        if model is None:
            return {"event": "error", "message": "Whisper model is not loaded."}

        if audio_np.size == 0:
            return {"event": "no_speech", "message": "No clear speech detected"}

        pcm = np.asarray(audio_np, dtype=np.float32).reshape(-1)
        pcm = np.nan_to_num(pcm, nan=0.0, posinf=0.0, neginf=0.0)
        peak_rms = self._compute_peak_window_rms(pcm)

        if apply_energy_gate and peak_rms < 0.008:
            return {"event": "no_speech", "message": "No clear speech detected"}

        t0 = time.perf_counter()
        segments_iter, _info = model.transcribe(
            pcm,
            beam_size=3,
            best_of=3,
            temperature=0.0,
            vad_filter=True,
            vad_parameters=dict(min_silence_duration_ms=400),
            condition_on_previous_text=False,
            initial_prompt=WHISPER_INITIAL_PROMPT,
        )
        segments = list(segments_iter)
        latency_ms = int(round((time.perf_counter() - t0) * 1000))

        if not segments:
            return {"event": "no_speech", "message": "No clear speech detected"}

        text = " ".join((seg.text or "").strip() for seg in segments).strip()

        total_dur = 0.0
        weighted_logprob = 0.0
        weighted_no_speech = 0.0
        for seg in segments:
            dur = max(0.05, float(getattr(seg, "end", 0.0) - getattr(seg, "start", 0.0)))
            total_dur += dur
            weighted_logprob += float(getattr(seg, "avg_logprob", -0.5)) * dur
            weighted_no_speech += float(getattr(seg, "no_speech_prob", 0.0)) * dur

        avg_logprob = weighted_logprob / total_dur if total_dur > 0 else -0.5
        avg_no_speech_prob = weighted_no_speech / total_dur if total_dur > 0 else 0.0

        if is_whisper_hallucination(
            text,
            peak_rms=peak_rms,
            avg_no_speech_prob=avg_no_speech_prob,
            avg_logprob=avg_logprob,
        ):
            return {"event": "no_speech", "message": "No clear speech detected"}

        confidence = round(max(0.0, min(1.0, math.exp(avg_logprob))), 3)
        return {
            "event": "result",
            "text": text,
            "confidence": confidence,
            "latency_ms": latency_ms,
            "backend": backend_name,
        }

    @staticmethod
    def _compute_peak_window_rms(pcm: np.ndarray, window: int = BLOCK_SIZE) -> float:
        if pcm.size == 0:
            return 0.0
        if pcm.size < window:
            return float(np.sqrt(np.mean(np.square(pcm))))
        n_win = pcm.size // window
        trimmed = pcm[: n_win * window].reshape(n_win, window)
        rms_vals = np.sqrt(np.mean(np.square(trimmed), axis=1))
        return float(np.max(rms_vals))

    def _whisper_capture_and_transcribe(self, timeout_seconds: int) -> None:
        chunks: list[np.ndarray] = []
        manual_stop = False
        cancelled = False

        try:
            import sounddevice as sd  # type: ignore[import-untyped]
        except Exception as exc:
            self._finish_session_error(f"Audio library unavailable: {exc}")
            return

        chunk_duration_s = BLOCK_SIZE / float(SAMPLE_RATE)
        calib_chunks_needed = max(3, int(round(CALIBRATION_SECONDS / chunk_duration_s)))
        calibration_rms: list[float] = []
        speech_threshold = 0.015
        continue_threshold = 0.011
        noise_floor = 0.004
        calibrated = False

        onset_streak = 0
        speech_started = False
        active_speech_s = 0.0
        trailing_silence_s = 0.0
        smoothed_level = 0.0
        last_level_emit = 0.0
        peak_rms = 0.0

        stream = None
        try:
            # Verify an input device is available before opening the stream.
            # Note: `sd.default.device` is an `_InputOutputPair` (indexable Sequence, not list/tuple).
            try:
                in_info = sd.query_devices(kind="input")
            except Exception:
                in_info = None
            if not in_info or int(in_info.get("max_input_channels", 0)) < 1:
                with self._lock:
                    self._busy = False
                self._emit(
                    {
                        "event": "no_mic",
                        "message": "No active microphone detected. Connect a mic or type your command.",
                    }
                )
                return

            stream = sd.InputStream(
                samplerate=SAMPLE_RATE,
                channels=CHANNELS,
                dtype="float32",
                blocksize=BLOCK_SIZE,
            )
            stream.start()
        except Exception:
            if stream is not None:
                try:
                    stream.close()
                except Exception:
                    pass
            with self._lock:
                self._busy = False
            self._emit(
                {
                    "event": "no_mic",
                    "message": "No active microphone detected. Connect a mic or type your command.",
                }
            )
            return

        try:
            self.listening = True
            self._emit({"event": "listening", "timeout": timeout_seconds})
            start_time = time.monotonic()

            while True:
                if self._cancel_event.is_set():
                    cancelled = True
                    break
                if self._stop_capture_event.is_set():
                    manual_stop = True
                    break

                elapsed = time.monotonic() - start_time
                if elapsed >= timeout_seconds:
                    break

                data, _overflowed = stream.read(BLOCK_SIZE)
                mono = np.asarray(data[:, 0], dtype=np.float32).copy()
                chunks.append(mono)

                raw_rms = float(np.sqrt(np.mean(np.square(mono))))
                if raw_rms > peak_rms:
                    peak_rms = raw_rms

                # Emit smoothed perceptual RMS level at ~20 Hz for Siri orb animation.
                now = time.monotonic()
                target_level = normalize_rms_level(raw_rms)
                smoothed_level = 0.50 * smoothed_level + 0.50 * target_level
                if smoothed_level < 0.01:
                    smoothed_level = 0.0
                if now - last_level_emit >= LEVEL_EMIT_INTERVAL_S:
                    last_level_emit = now
                    self._emit({"event": "level", "rms": round(smoothed_level, 3)})

                # Adaptive ambient noise-floor calibration during initial ~200 ms.
                if not calibrated:
                    calibration_rms.append(raw_rms)
                    if len(calibration_rms) >= calib_chunks_needed:
                        noise_floor = float(np.median(calibration_rms))
                        speech_threshold = max(0.012, min(0.08, noise_floor * 2.8 + 0.006))
                        continue_threshold = max(0.009, speech_threshold * 0.72)
                        calibrated = True
                    continue

                if not speech_started:
                    if raw_rms >= speech_threshold:
                        onset_streak += 1
                        if onset_streak >= 2:
                            speech_started = True
                            active_speech_s = onset_streak * chunk_duration_s
                            trailing_silence_s = 0.0
                    else:
                        onset_streak = 0
                else:
                    if raw_rms >= continue_threshold:
                        active_speech_s += chunk_duration_s
                        trailing_silence_s = 0.0
                    else:
                        trailing_silence_s += chunk_duration_s
                        if (
                            active_speech_s >= MIN_SPEECH_BEFORE_ENDPOINT_S
                            and trailing_silence_s >= TRAILING_SILENCE_S
                        ):
                            break
        except Exception as exc:
            self._finish_session_error(f"Audio capture error: {exc}")
            return
        finally:
            self.listening = False
            try:
                stream.stop()
            except Exception:
                pass
            try:
                stream.close()
            except Exception:
                pass

        if cancelled:
            self._emit({"event": "no_speech", "message": "Listening cancelled"})
            with self._lock:
                self._busy = False
            return

        # Emit transcribing state immediately once capture finishes.
        self._emit({"event": "transcribing"})

        try:
            if not chunks:
                self._emit({"event": "no_speech", "message": "No clear speech detected"})
                return

            # If user didn't speak above noise floor (and wasn't soft speech stopped manually), skip inference.
            min_manual_energy = max(0.008, noise_floor * 1.6)
            if not speech_started and not (manual_stop and peak_rms >= min_manual_energy):
                self._emit({"event": "no_speech", "message": "No clear speech detected"})
                return

            audio_np = np.concatenate(chunks, axis=0)
            evt = self.transcribe_audio(audio_np, apply_energy_gate=True)
            if not self._stopped:
                self._emit(evt)
        except Exception as exc:
            self._emit({"event": "error", "message": f"Transcription error: {exc}"})
        finally:
            with self._lock:
                self._busy = False

    def _finish_session_error(self, message: str) -> None:
        self.listening = False
        self.last_error = message
        with self._lock:
            self._busy = False
        self._emit({"event": "error", "message": message})
