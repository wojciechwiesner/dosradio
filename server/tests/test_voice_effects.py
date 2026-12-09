"""Voice effects chain: ASMR hosts are whispered by style, Ida and every other host stay untouched."""
from __future__ import annotations

import shutil

import pytest

from app.asmr_voice import ASMR_FEMALE_STYLE, ASMR_FEMALE_VOICE, ASMR_MALE_STYLE, ASMR_MALE_VOICE
from app.hosts import HOSTS
from app.voice_pacing import apply_voice_effects
from app.voice_whisper import measure_voice
from tests.test_voice_whisper import _voiced

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg required")


def test_ida_shares_the_voice_but_not_the_whisper() -> None:
    ida = HOSTS["deep-ambient"]
    assert ida.voice == ASMR_FEMALE_VOICE
    wav = _voiced(1.0)
    assert apply_voice_effects(wav, ida.voice, ida.style) == wav


def test_regular_hosts_pass_through_byte_for_byte() -> None:
    wav = _voiced(0.5)
    for sid in ("dos-groove", "raw-techno", "warm-jazz"):
        host = HOSTS[sid]
        assert apply_voice_effects(wav, host.voice, host.style) == wav


@needs_ffmpeg
@pytest.mark.parametrize("voice,style", [(ASMR_FEMALE_VOICE, ASMR_FEMALE_STYLE), (ASMR_MALE_VOICE, ASMR_MALE_STYLE)])
def test_asmr_style_comes_out_whispered_slower_and_not_buried(voice: str, style: str) -> None:
    before = measure_voice(_voiced(3.0))
    after = measure_voice(apply_voice_effects(_voiced(3.0), voice, style))
    assert after["voiced_ratio"] < 0.2 < before["voiced_ratio"]
    assert after["seconds"] > before["seconds"] * 1.1  # slower speech
    assert after["clipped_samples"] == 0 and after["peak_dbfs"] <= -1.0
    assert after["rms_dbfs"] > -32  # loudness restored after the whisper, not left 6 dB down
