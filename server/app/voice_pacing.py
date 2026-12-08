"""Deterministic pacing for voices that must sound slower and lower than the TTS default.

Gemini TTS never receives a host's `style` (it would be read aloud, see GeminiClient.speak), so a
"slow, deep bedtime storyteller" cannot be asked for in words. Instead the finished WAV is
post-processed with ffmpeg: the pitch drops by a few semitones and the tempo slows, while the
loudness stays as normalized. Only voices listed in VOICE_PACING are touched (kids host only).

The whispering ASMR hosts (calm_hosts.py) are keyed by their style, not their voice: slower, then
whispered (voice_whisper.py), then back to the broadcast loudness so the whisper is not buried under
the music. Every other host passes through byte for byte.
"""
from __future__ import annotations

import io
import logging
import subprocess
import wave

from . import hosts as _hosts  # noqa: F401  (loads hosts before kids_hosts, avoiding a cycle)
from .asmr_voice import ASMR_PITCH_SEMITONES, ASMR_STYLES, ASMR_TEMPO
from .kids_hosts import KIDS_PITCH_SEMITONES, KIDS_TEMPO, KIDS_VOICE
from .news import normalize_loudness
from .voice_whisper import whisper_wav

log = logging.getLogger("dosradio.voice_pacing")

SEMITONES_PER_OCTAVE = 12
FFMPEG_TIMEOUT_SECONDS = 60
PCM16_BYTES = 2

# Gemini voice -> (tempo factor, pitch shift in semitones). Tempo < 1 is slower speech.
VOICE_PACING: dict[str, tuple[float, float]] = {
    KIDS_VOICE: (KIDS_TEMPO, KIDS_PITCH_SEMITONES),
}


def pacing_filter(sample_rate: int, tempo: float, semitones: float) -> str:
    """ffmpeg filter: resample trick lowers pitch, atempo restores the wanted speed."""
    pitch_ratio = 2 ** (semitones / SEMITONES_PER_OCTAVE)
    shifted_rate = round(sample_rate * pitch_ratio)
    # asetrate slows playback by pitch_ratio; atempo then sets the final tempo (valid range 0.5-2.0).
    return f"asetrate={shifted_rate},aresample={sample_rate},atempo={tempo / pitch_ratio:.4f}"


def pace_wav(wav: bytes, tempo: float, semitones: float) -> bytes:
    """Slower, lower WAV; on any ffmpeg problem the original audio is returned unchanged.

    ffmpeg writes raw 16-bit PCM (a piped WAV header would carry an unknown length) and the
    header is rebuilt here with the source channel count and sample rate.
    """
    try:
        with wave.open(io.BytesIO(wav), "rb") as src:
            sample_rate, channels = src.getframerate(), src.getnchannels()
        result = subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "wav", "-i", "pipe:0",
             "-af", pacing_filter(sample_rate, tempo, semitones),
             "-f", "s16le", "-acodec", "pcm_s16le", "-ac", str(channels), "-ar", str(sample_rate), "pipe:1"],
            input=wav, capture_output=True, timeout=FFMPEG_TIMEOUT_SECONDS, check=True,
        )
        if not result.stdout:
            return wav
        out = io.BytesIO()
        with wave.open(out, "wb") as dst:
            dst.setnchannels(channels)
            dst.setsampwidth(PCM16_BYTES)
            dst.setframerate(sample_rate)
            dst.writeframes(result.stdout)
        return out.getvalue()
    except (wave.Error, EOFError, OSError, subprocess.SubprocessError) as error:
        log.warning("voice pacing skipped: %s", error)
        return wav


def apply_voice_pacing(wav: bytes, voice: str) -> bytes:
    """Paced WAV for voices in VOICE_PACING, the same bytes for every other voice."""
    pacing = VOICE_PACING.get(voice)
    if pacing is None:
        return wav
    return pace_wav(wav, *pacing)


def asmr_whisper(wav: bytes, voice: str) -> bytes:
    """Slow, whispered and loudness-matched WAV for an ASMR host."""
    paced = pace_wav(wav, ASMR_TEMPO, ASMR_PITCH_SEMITONES.get(voice, 0.0))
    return normalize_loudness(whisper_wav(paced))


def apply_voice_effects(wav: bytes, voice: str, style: str = "") -> bytes:
    """Whisper for ASMR host styles, pacing for the kids voice, the same bytes for everyone else."""
    if style in ASMR_STYLES:
        return asmr_whisper(wav, voice)
    return apply_voice_pacing(wav, voice)
