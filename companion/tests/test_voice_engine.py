"""Automated tests for Kumari's Zero-GPU Neural Offline Voice Engine (`faster-whisper`)."""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from companion.speech_engine import (  # noqa: E402
    SAMPLE_RATE,
    LocalSpeechEngine,
    get_models_dir,
    is_whisper_hallucination,
    normalize_rms_level,
)


def _synthesize_speech_16k_float32(text: str) -> np.ndarray:
    """Generate a real 16 kHz mono float32 spoken waveform using built-in Windows TTS."""
    escaped = text.replace("'", "''")
    ps_script = f"""
Add-Type -AssemblyName System.Speech
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
$ms = New-Object System.IO.MemoryStream
$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(
    16000,
    [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,
    [System.Speech.AudioFormat.AudioChannel]::Mono
)
$synth.Rate = 0
$synth.Volume = 100
$synth.SetOutputToAudioStream($ms, $fmt)
$synth.Speak('{escaped}')
$synth.SetOutputToNull()
$bytes = $ms.ToArray()
$ms.Dispose()
$synth.Dispose()
[Console]::OpenStandardOutput().Write($bytes, 0, $bytes.Length)
"""
    proc = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps_script],
        capture_output=True,
        check=True,
        timeout=20,
    )
    pcm_i16 = np.frombuffer(proc.stdout, dtype=np.int16)
    assert pcm_i16.size > SAMPLE_RATE // 2, "Synthesized audio was unexpectedly short."
    audio_f32 = pcm_i16.astype(np.float32) / 32768.0
    # Add short leading/trailing silence (like real mic capture).
    pad = np.zeros(int(SAMPLE_RATE * 0.25), dtype=np.float32)
    return np.concatenate([pad, audio_f32, pad])


def test_whisper_engine_start_lifecycle_and_ready_event() -> None:
    """Verify `LocalSpeechEngine.start()` loads `faster-whisper` INT8 and emits `ready`."""
    events: list[dict] = []
    engine = LocalSpeechEngine(on_event=events.append)
    try:
        ok = engine.start(wait_ready_timeout=30.0)
        assert ok is True, f"Engine failed to start: {engine.last_error}"
        assert engine.ready is True
        assert engine.listening is False
        assert engine.recognizer_id is not None
        assert "faster-whisper" in engine.backend_name.lower()
        assert "int8" in engine.backend_name.lower()
        assert get_models_dir().exists()

        ready_events = [e for e in events if e.get("event") == "ready"]
        assert len(ready_events) == 1
        assert ready_events[0]["recognizer"] == engine.recognizer_id
        assert ready_events[0]["backend"] == engine.backend_name

        # Calling start() again while ready is an idempotent no-op.
        assert engine.start(wait_ready_timeout=2.0) is True
        # Calling stop_capture()/cancel_or_restart() while idle must be safe.
        engine.stop_capture()
        engine.cancel_or_restart()
    finally:
        engine.stop()
        assert engine.ready is False
        assert engine.listening is False


def test_real_speech_in_memory_transcription_accuracy_and_speed() -> None:
    """Transcribe real spoken audio via `faster-whisper` CPU INT8 in <2.5s with high accuracy."""
    audio_np = _synthesize_speech_16k_float32("Open Microsoft Edge and check GitHub repository")

    engine = LocalSpeechEngine()
    try:
        assert engine.start(wait_ready_timeout=30.0) is True
        assert "faster-whisper" in engine.backend_name.lower()

        # Warm-up pass or direct first pass check.
        t0 = time.perf_counter()
        result = engine.transcribe_audio(audio_np)
        elapsed = time.perf_counter() - t0

        assert result["event"] == "result", f"Unexpected result: {result}"
        text_lower = result["text"].lower()
        assert "microsoft edge" in text_lower, f"Expected 'microsoft edge' in: {result['text']!r}"
        assert "github" in text_lower, f"Expected 'github' in: {result['text']!r}"
        assert result["confidence"] > 0.3
        assert result["backend"] == engine.backend_name
        assert result["latency_ms"] < 2500, f"Transcription too slow: {result['latency_ms']} ms"
        assert elapsed < 2.5, f"Wall time too slow: {elapsed:.2f}s"
    finally:
        engine.stop()


def test_silence_and_hallucination_rejection() -> None:
    """Verify pure silence, low-energy noise, and common Whisper hallucinations are rejected."""
    # Direct hallucination classifier tests
    assert is_whisper_hallucination("", peak_rms=0.05) is True
    assert is_whisper_hallucination(".", peak_rms=0.05) is True
    assert is_whisper_hallucination("...", peak_rms=0.10) is True
    assert is_whisper_hallucination("you", peak_rms=0.03, avg_no_speech_prob=0.2) is True
    assert is_whisper_hallucination("Thank you.", peak_rms=0.02, avg_no_speech_prob=0.45) is True
    assert is_whisper_hallucination("Thanks for watching!", peak_rms=0.09, avg_no_speech_prob=0.1) is True
    assert is_whisper_hallucination("Open Microsoft Edge", peak_rms=0.004) is True
    assert is_whisper_hallucination("Open Microsoft Edge", peak_rms=0.03, avg_no_speech_prob=0.88) is True
    # Valid loud command must NOT be rejected.
    assert (
        is_whisper_hallucination(
            "Open Microsoft Edge and check GitHub repository",
            peak_rms=0.09,
            avg_no_speech_prob=0.05,
            avg_logprob=-0.18,
        )
        is False
    )

    # RMS perceptual normalization bounds
    assert normalize_rms_level(0.0) == 0.0
    assert normalize_rms_level(0.001) == 0.0
    assert 0.1 < normalize_rms_level(0.05) < 0.9
    assert normalize_rms_level(1.0) == 1.0

    # End-to-end silence rejection through LocalSpeechEngine
    engine = LocalSpeechEngine()
    try:
        assert engine.start(wait_ready_timeout=30.0) is True
        silence = np.zeros(SAMPLE_RATE * 2, dtype=np.float32)
        res_silence = engine.transcribe_audio(silence)
        assert res_silence["event"] == "no_speech"

        rng = np.random.default_rng(42)
        quiet_hiss = rng.normal(0.0, 0.002, SAMPLE_RATE * 2).astype(np.float32)
        res_hiss = engine.transcribe_audio(quiet_hiss)
        assert res_hiss["event"] == "no_speech"
    finally:
        engine.stop()


def test_sapi_fallback_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify `KUMARI_STT_BACKEND=sapi` gracefully starts the built-in Windows fallback."""
    monkeypatch.setenv("KUMARI_STT_BACKEND", "sapi")
    events: list[dict] = []
    engine = LocalSpeechEngine(on_event=events.append)
    try:
        ok = engine.start(wait_ready_timeout=8.0)
        assert ok is True, f"SAPI fallback failed: {engine.last_error}"
        assert "sapi" in engine.backend_name.lower()
        assert engine.recognizer_id is not None
        ready_events = [e for e in events if e.get("event") == "ready"]
        assert len(ready_events) == 1
        assert ready_events[0]["backend"] == engine.backend_name
    finally:
        engine.stop()


def test_no_mic_resets_busy_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify missing microphone emits `no_mic` and does not permanently jam `_busy`."""
    import sounddevice as sd

    monkeypatch.setattr(sd.default, "device", (-1, 0))
    events: list[dict] = []
    engine = LocalSpeechEngine(on_event=events.append)
    try:
        assert engine.start(wait_ready_timeout=15.0) is True
        assert engine.listen_once_async(timeout_seconds=3) is True
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline and not any(e.get("event") == "no_mic" for e in events):
            time.sleep(0.05)
        assert any(e.get("event") == "no_mic" for e in events)
        # Must accept a new attempt immediately after no_mic.
        assert engine.listening is False
        assert engine.listen_once_async(timeout_seconds=3) is True
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline and sum(1 for e in events if e.get("event") == "no_mic") < 2:
            time.sleep(0.05)
        assert sum(1 for e in events if e.get("event") == "no_mic") == 2
    finally:
        engine.stop()
