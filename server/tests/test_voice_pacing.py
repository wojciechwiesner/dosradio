"""Kids narrator pacing: slower and lower WAV for the kids voice only, adult voices untouched."""

from __future__ import annotations

import io
import math
import shutil
import struct
import wave

import pytest

from app.hosts import HOSTS
from app.kids import KIDS_STATION_IDS
from app.kids_hosts import KIDS_TEMPO, KIDS_VOICE
from app.voice_pacing import apply_voice_pacing, pacing_filter

SAMPLE_RATE = 24000


def _tone_wav(seconds: float = 1.0, freq: float = 220.0) -> bytes:
    frames = b"".join(
        struct.pack("<h", int(8000 * math.sin(2 * math.pi * freq * i / SAMPLE_RATE)))
        for i in range(int(SAMPLE_RATE * seconds))
    )
    buf = io.BytesIO()
    with wave.open(buf, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(SAMPLE_RATE)
        out.writeframes(frames)
    return buf.getvalue()


def _seconds(wav: bytes) -> float:
    with wave.open(io.BytesIO(wav), "rb") as src:
        return src.getnframes() / src.getframerate()


def test_kids_voice_is_not_used_by_any_adult_host() -> None:
    adult_voices = {h.voice for sid, h in HOSTS.items() if sid not in KIDS_STATION_IDS}
    assert KIDS_VOICE not in adult_voices


def test_filter_keeps_sample_rate_and_lowers_pitch() -> None:
    chain = pacing_filter(SAMPLE_RATE, 0.86, -1.5)
    assert chain.startswith("asetrate=") and f"aresample={SAMPLE_RATE}" in chain
    assert int(chain.split(",")[0].split("=")[1]) < SAMPLE_RATE


def test_adult_voice_passes_through_byte_for_byte() -> None:
    wav = _tone_wav()
    assert apply_voice_pacing(wav, "Achernar") is wav


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_kids_voice_comes_out_slower() -> None:
    wav = _tone_wav(2.0)
    paced = apply_voice_pacing(wav, KIDS_VOICE)
    assert paced != wav
    assert _seconds(paced) == pytest.approx(2.0 / KIDS_TEMPO, rel=0.03)


def test_broken_audio_is_returned_unchanged() -> None:
    assert apply_voice_pacing(b"not a wav", KIDS_VOICE) == b"not a wav"
