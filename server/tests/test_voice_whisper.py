"""Tests for the DSP whisperization of TTS WAVs."""
from __future__ import annotations

import io
import time
import wave

import numpy as np

from app.voice_whisper import measure_voice, whisper_wav

RATE = 24000
F0 = 150.0
FORMANTS = ((700.0, 0.1), (1200.0, 0.08), (2600.0, 0.06))  # (centre Hz, pole radius offset)


def _voiced(seconds: float, channels: int = 1) -> bytes:
    t = np.arange(int(RATE * seconds)) / RATE
    harmonics = np.arange(1, int(4000 // F0) + 1)
    # Crude formant resonances: weight each harmonic by nearby formant peaks.
    signal = np.zeros_like(t)
    for k in harmonics:
        gain = sum(1.0 / (1.0 + ((k * F0 - fc) / (bw * fc)) ** 2) for fc, bw in FORMANTS)
        signal += gain * np.cos(2 * np.pi * F0 * k * t)
    signal *= 1.0 + 0.2 * np.sin(2 * np.pi * 3 * t)
    signal = signal / np.max(np.abs(signal)) * 0.5 * 32767
    pcm = np.repeat(signal[:, None], channels, axis=1).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


def _info(data: bytes) -> tuple[int, int, int]:
    with wave.open(io.BytesIO(data), "rb") as r:
        return r.getframerate(), r.getnchannels(), r.getnframes()


def test_whisper_removes_pitch_and_level() -> None:
    src = _voiced(2.0)
    out = whisper_wav(src)
    before, after = measure_voice(src), measure_voice(out)
    print("before", before, "after", after)
    assert before["voiced_ratio"] > 0.5
    assert after["voiced_ratio"] < 0.2
    assert after["rms_dbfs"] <= before["rms_dbfs"] - 4
    assert after["clipped_samples"] == 0
    assert after["peak_dbfs"] <= -0.9


def test_format_preserved_and_deterministic() -> None:
    src = _voiced(2.0)
    out = whisper_wav(src)
    (r1, c1, n1), (r2, c2, n2) = _info(src), _info(out)
    assert (r1, c1) == (r2, c2)
    assert abs(n2 - n1) <= 0.01 * n1
    assert whisper_wav(src) == out


def test_bad_input_returned_unchanged() -> None:
    assert whisper_wav(b"not a wav") == b"not a wav"
    assert whisper_wav(b"") == b""


def test_stereo_works() -> None:
    src = _voiced(1.0, channels=2)
    out = whisper_wav(src)
    assert _info(out)[:2] == (RATE, 2)
    assert measure_voice(out)["voiced_ratio"] < 0.2


def test_speed_30_seconds() -> None:
    src = _voiced(30.0)
    start = time.perf_counter()
    whisper_wav(src)
    assert time.perf_counter() - start < 2.0
