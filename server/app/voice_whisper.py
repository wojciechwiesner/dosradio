"""Deterministic ASMR whisperization of a finished TTS WAV, plus a measuring helper.

Gemini TTS never receives a style prompt in this app (it would be read aloud),
so a real whisper cannot be requested from the model. Instead we post-process
the WAV: the pitch (voiced excitation) is replaced by noise while the spectral
envelope (formants) is kept, which yields an intelligible, unvoiced whisper.
"""
from __future__ import annotations

import io
import logging
import wave

import numpy as np

logger = logging.getLogger("dosradio.voice_whisper")

PCM_MAX = 32767
FRAME_SECONDS = 0.021
HOP_DIVISOR = 4
LIFTER_SECONDS = 0.0015  # quefrency kept: formants stay, pitch harmonics go
LOW_CUT_HZ = 150.0
LOW_CUT_POWER = 2
WHISPER_GAIN_DB = -6.0
PEAK_LIMIT_DBFS = -1.0
RNG_SEED = 1208
LOG_EPS = 1e-8
DB_EPS = 1e-12
MAX_CHANNELS = 2
SAMPLE_WIDTH = 2

VOICE_FRAME_SECONDS = 0.040
VOICE_HOP_SECONDS = 0.010
ACTIVE_RANGE_DB = 30.0
PITCH_MIN_HZ = 70.0
PITCH_MAX_HZ = 400.0
VOICED_THRESHOLD = 0.5


def _db(value: float) -> float:
    return 20.0 * float(np.log10(max(value, DB_EPS)))


def _read_wav(wav: bytes) -> tuple[np.ndarray, int]:
    """Return float samples shaped (channels, n) in PCM units and the sample rate."""
    with wave.open(io.BytesIO(wav), "rb") as reader:
        channels, width = reader.getnchannels(), reader.getsampwidth()
        rate, frames = reader.getframerate(), reader.getnframes()
        raw = reader.readframes(frames)
    if width != SAMPLE_WIDTH or not 1 <= channels <= MAX_CHANNELS or frames == 0:
        raise ValueError(f"unsupported WAV: width={width} channels={channels} frames={frames}")
    pcm = np.frombuffer(raw, dtype="<i2").astype(np.float64)
    return pcm.reshape(-1, channels).T, rate


def _write_wav(samples: np.ndarray, rate: int) -> bytes:
    pcm = np.clip(np.rint(samples.T), -PCM_MAX, PCM_MAX).astype("<i2")
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setnchannels(samples.shape[0])
        writer.setsampwidth(SAMPLE_WIDTH)
        writer.setframerate(rate)
        writer.writeframes(pcm.tobytes())
    return buffer.getvalue()


def _frames(signal: np.ndarray, size: int, hop: int) -> np.ndarray:
    count = 1 + max(0, len(signal) - size) // hop
    index = np.arange(size)[None, :] + hop * np.arange(count)[:, None]
    return signal[index]


def _whisper_channel(x: np.ndarray, rate: int, rng: np.random.Generator) -> np.ndarray:
    n_fft = 1 << int(np.ceil(np.log2(rate * FRAME_SECONDS)))
    hop = n_fft // HOP_DIVISOR
    window = np.hanning(n_fft + 1)[:-1]  # periodic Hann
    lifter_len = max(2, int(rate * LIFTER_SECONDS))
    padded = np.pad(x, (n_fft, n_fft + hop))
    spectra = np.fft.rfft(_frames(padded, n_fft, hop) * window, axis=1)
    cepstrum = np.fft.irfft(np.log(np.abs(spectra) + LOG_EPS), n=n_fft, axis=1)
    cepstrum[:, lifter_len : n_fft - lifter_len + 1] = 0.0  # keep low quefrencies only
    envelope = np.exp(np.fft.rfft(cepstrum, axis=1).real)
    freqs = np.fft.rfftfreq(n_fft, 1.0 / rate)
    envelope *= np.minimum(1.0, freqs / LOW_CUT_HZ) ** LOW_CUT_POWER
    phase = rng.uniform(-np.pi, np.pi, envelope.shape)
    frames = np.fft.irfft(envelope * np.exp(1j * phase), n=n_fft, axis=1) * window
    out, norm = np.zeros(len(padded)), np.zeros(len(padded))
    for i, frame in enumerate(frames):
        out[i * hop : i * hop + n_fft] += frame
        norm[i * hop : i * hop + n_fft] += window**2
    out /= np.maximum(norm, LOG_EPS)
    return out[n_fft : n_fft + len(x)]


def _apply_loudness(out: np.ndarray, source: np.ndarray) -> np.ndarray:
    in_rms = float(np.sqrt(np.mean(source**2)))
    out_rms = float(np.sqrt(np.mean(out**2)))
    if out_rms < DB_EPS:
        return out
    out = out * (in_rms * 10 ** (WHISPER_GAIN_DB / 20.0) / out_rms)
    peak_limit = PCM_MAX * 10 ** (PEAK_LIMIT_DBFS / 20.0)
    peak = float(np.max(np.abs(out)))
    return out * (peak_limit / peak) if peak > peak_limit else out


def whisper_wav(wav: bytes) -> bytes:
    """Turn a speech WAV into a whisper; return the input unchanged on bad input."""
    try:
        samples, rate = _read_wav(wav)
    except (wave.Error, EOFError, ValueError) as exc:
        logger.warning("whisper_wav: bad input, returning unchanged: %s", exc)
        return wav
    rng = np.random.default_rng(RNG_SEED)
    out = np.stack([_whisper_channel(ch, rate, rng) for ch in samples])
    return _write_wav(_apply_loudness(out, samples), rate)


def _voiced_ratio(rate: int, active: np.ndarray, frames: np.ndarray) -> float:
    lag_lo, lag_hi = int(rate / PITCH_MAX_HZ), int(rate / PITCH_MIN_HZ)
    size = frames.shape[1]
    spec = np.fft.rfft(frames[active] - frames[active].mean(axis=1, keepdims=True), n=2 * size)
    corr = np.fft.irfft(np.abs(spec) ** 2, axis=1)[:, : lag_hi + 1]
    peaks = corr[:, lag_lo : lag_hi + 1].max(axis=1) / np.maximum(corr[:, 0], DB_EPS)
    return float(np.mean(peaks > VOICED_THRESHOLD)) if len(peaks) else 0.0


def measure_voice(wav: bytes) -> dict:
    """Measure level, clipping and how voiced (pitched) a WAV sounds."""
    samples, rate = _read_wav(wav)
    mono = samples.mean(axis=0)
    size, hop = int(rate * VOICE_FRAME_SECONDS), int(rate * VOICE_HOP_SECONDS)
    frames = _frames(np.pad(mono, (0, max(0, size - len(mono)))), size, hop)
    frame_rms = np.sqrt(np.mean(frames**2, axis=1))
    active = frame_rms >= frame_rms.max() * 10 ** (-ACTIVE_RANGE_DB / 20.0)
    active_rms = float(np.sqrt(np.mean(frames[active] ** 2))) if active.any() else 0.0
    return {
        "seconds": samples.shape[1] / rate,
        "rms_dbfs": _db(active_rms / PCM_MAX),
        "peak_dbfs": _db(float(np.max(np.abs(samples))) / PCM_MAX),
        "clipped_samples": int(np.sum(np.abs(samples) >= PCM_MAX)),
        "voiced_ratio": _voiced_ratio(rate, active, frames),
    }
