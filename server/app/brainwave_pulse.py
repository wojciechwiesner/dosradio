"""Subliminal brainwave pulse layer mixed into raw Lyria PCM before encoding.

A very quiet isochronic (amplitude-modulated tone) or binaural (two slightly
detuned tones, one per ear) layer for Sleep (delta/theta, 2-6 Hz) and Spa
(alpha, 8-10 Hz) stations. The carrier is the station's key root note (see
``note_hz``), so it is consonant with the music. It is deliberately kept below
``tone_clean.BAND_LOW_HZ``: the steady-tone notch only scans above that
frequency, so it can never remove the carrier.

Raw PCM is s16le interleaved. The layer keeps a running sample counter so
phase and fade-in stay continuous across the ~30 s chunks of one session.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from app.tone_clean import BAND_LOW_HZ

DEFAULT_RATE = 48000
DEFAULT_CHANNELS = 2
A4_HZ = 440.0
A4_SEMITONE_INDEX = 9  # semitones above C within octave 4
SEMITONES_PER_OCTAVE = 12
A4_OCTAVE = 4
NOTE_OFFSETS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
MODES = ("isochronic", "binaural")
MIN_BEAT_HZ = 0.5
MAX_BEAT_HZ = 40.0
MIN_CARRIER_HZ = 40.0
MAX_LEVEL_DB = -20.0
DEFAULT_FADE_IN_S = 20.0
INT16_MAX = 32767
INT16_MIN = -32768
INT16_SCALE = 32768.0
DB_FLOOR = 1e-12
MASK_HALF_WIDTH_HZ = 15.0
ENVELOPE_MIN_HZ = 0.5
ENVELOPE_MAX_HZ = 20.0
BINAURAL_SEARCH_HZ = 5.0


def note_hz(name: str, octave: int) -> float:
    """Equal-temperament frequency of a note, A4 = 440 Hz ("F#", "Bb" ok)."""
    letter = name[0].upper()
    if letter not in NOTE_OFFSETS:
        raise ValueError(f"unknown note: {name!r}")
    shift = name[1:].count("#") - name[1:].count("b")
    semitone = NOTE_OFFSETS[letter] + shift + SEMITONES_PER_OCTAVE * octave
    a4 = A4_SEMITONE_INDEX + SEMITONES_PER_OCTAVE * A4_OCTAVE
    return A4_HZ * 2.0 ** ((semitone - a4) / SEMITONES_PER_OCTAVE)


@dataclass(frozen=True)
class PulseSpec:
    """Validated description of one pulse layer."""

    mode: str
    beat_hz: float
    carrier_hz: float
    level_db: float
    fade_in_s: float = DEFAULT_FADE_IN_S
    enabled: bool = True

    def __post_init__(self) -> None:
        if self.mode not in MODES:
            raise ValueError(f"unknown pulse mode: {self.mode!r}")
        if not MIN_BEAT_HZ <= self.beat_hz <= MAX_BEAT_HZ:
            raise ValueError(f"beat_hz out of range: {self.beat_hz}")
        if not MIN_CARRIER_HZ <= self.carrier_hz < BAND_LOW_HZ:
            raise ValueError(f"carrier_hz must be in [{MIN_CARRIER_HZ}, {BAND_LOW_HZ}): {self.carrier_hz}")
        if self.level_db > MAX_LEVEL_DB:
            raise ValueError(f"level_db must be <= {MAX_LEVEL_DB}: {self.level_db}")
        if self.fade_in_s < 0:
            raise ValueError("fade_in_s must be >= 0")


def pulse_from_dict(d: dict | None) -> PulseSpec | None:
    """Build a PulseSpec from a station config dict; None when absent/disabled."""
    if not d or not d.get("enabled", True):
        return None
    return PulseSpec(**d)


class PulseLayer:
    """Stateful mixer: call ``mix`` on each successive PCM chunk of a session."""

    def __init__(self, spec: PulseSpec, rate: int = DEFAULT_RATE, channels: int = DEFAULT_CHANNELS) -> None:
        self.spec = spec
        self.rate = rate
        self.channels = channels
        self.peak = 10.0 ** (spec.level_db / 20.0)
        self._pos = 0  # samples (frames) already processed

    def _fade(self, t: np.ndarray) -> np.ndarray:
        fade = self.spec.fade_in_s
        if fade <= 0:
            return np.ones_like(t)
        x = np.clip(t / fade, 0.0, 1.0)
        return 0.5 * (1.0 - np.cos(math.pi * x))

    def _layer(self, t: np.ndarray) -> np.ndarray:
        """Layer signal, shape (frames, channels), unit peak before fade."""
        s = self.spec
        two_pi = 2.0 * math.pi
        if s.mode == "isochronic":
            env = 0.5 * (1.0 - np.cos(two_pi * s.beat_hz * t))
            mono = np.sin(two_pi * s.carrier_hz * t) * env
            return np.repeat(mono[:, None], self.channels, axis=1)
        left = np.sin(two_pi * s.carrier_hz * t)
        if self.channels == 1:
            return left[:, None]
        right = np.sin(two_pi * (s.carrier_hz + s.beat_hz) * t)
        out = np.repeat(left[:, None], self.channels, axis=1)
        out[:, 1] = right
        return out

    def mix(self, pcm: bytes) -> bytes:
        """Return pcm with the layer mixed in (same length and format)."""
        frame_bytes = 2 * self.channels
        frames = len(pcm) // frame_bytes
        if frames == 0:
            return pcm
        music = np.frombuffer(pcm[: frames * frame_bytes], dtype="<i2").astype(np.float64)
        music = music.reshape(frames, self.channels)
        t = (self._pos + np.arange(frames, dtype=np.float64)) / self.rate
        layer = self._layer(t) * self._fade(t)[:, None] * self.peak * INT16_SCALE
        self._pos += frames
        mixed = np.rint(music * (1.0 - self.peak) + layer)
        out = np.clip(mixed, INT16_MIN, INT16_MAX).astype("<i2").tobytes()
        return out + pcm[frames * frame_bytes:]


def _to_float(pcm: bytes, channels: int) -> np.ndarray:
    data = np.frombuffer(pcm[: len(pcm) // (2 * channels) * 2 * channels], dtype="<i2")
    return data.astype(np.float64).reshape(-1, channels) / INT16_SCALE


def measure_isochronic_rate(pcm: bytes, rate: int, channels: int, carrier_hz: float) -> float:
    """Dominant amplitude-envelope frequency (0.5-20 Hz) around the carrier."""
    x = _to_float(pcm, channels).mean(axis=1)
    n = len(x)
    spec = np.fft.fft(x)
    freqs = np.fft.fftfreq(n, 1.0 / rate)
    mask = (np.abs(freqs - carrier_hz) <= MASK_HALF_WIDTH_HZ) & (freqs > 0)
    analytic = np.fft.ifft(spec * mask * 2.0)  # one-sided band -> analytic signal
    env = np.abs(analytic)
    env = env - env.mean()
    ef = np.abs(np.fft.rfft(env * np.hanning(n)))
    efreq = np.fft.rfftfreq(n, 1.0 / rate)
    band = (efreq >= ENVELOPE_MIN_HZ) & (efreq <= ENVELOPE_MAX_HZ)
    idx = np.flatnonzero(band)
    k = idx[np.argmax(ef[idx])]
    return float(efreq[k] + _parabolic_offset(ef, k) * (efreq[1] - efreq[0]))


def _parabolic_offset(mag: np.ndarray, k: int) -> float:
    if k <= 0 or k >= len(mag) - 1:
        return 0.0
    a, b, c = mag[k - 1], mag[k], mag[k + 1]
    denom = a - 2.0 * b + c
    return 0.0 if denom == 0 else 0.5 * (a - c) / denom


def _peak_near(x: np.ndarray, rate: int, carrier_hz: float) -> float:
    n = len(x)
    mag = np.abs(np.fft.rfft(x * np.hanning(n)))
    freqs = np.fft.rfftfreq(n, 1.0 / rate)
    idx = np.flatnonzero(np.abs(freqs - carrier_hz) <= BINAURAL_SEARCH_HZ)
    k = idx[np.argmax(mag[idx])]
    return float(freqs[k] + _parabolic_offset(mag, k) * (freqs[1] - freqs[0]))


def measure_binaural_beat(pcm: bytes, rate: int, carrier_hz: float) -> float:
    """Right-channel minus left-channel peak frequency near the carrier (Hz)."""
    data = _to_float(pcm, 2)
    return _peak_near(data[:, 1], rate, carrier_hz) - _peak_near(data[:, 0], rate, carrier_hz)


def layer_level_db(mixed: bytes, music: bytes, level_db: float) -> float:
    """RMS (dBFS) of ``mixed - music * (1 - peak)`` where peak = 10**(level_db/20)."""
    peak = 10.0 ** (level_db / 20.0)
    m = np.frombuffer(mixed, dtype="<i2").astype(np.float64)
    u = np.frombuffer(music, dtype="<i2").astype(np.float64)
    diff = (m - u * (1.0 - peak)) / INT16_SCALE
    rms = math.sqrt(float(np.mean(diff**2)))
    return 20.0 * math.log10(max(rms, DB_FLOOR))
