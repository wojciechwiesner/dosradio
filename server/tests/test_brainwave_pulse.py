"""Tests for the subliminal brainwave pulse layer."""
from __future__ import annotations

import numpy as np
import pytest

from app.brainwave_pulse import (
    PulseLayer,
    PulseSpec,
    layer_level_db,
    measure_binaural_beat,
    measure_isochronic_rate,
    note_hz,
    pulse_from_dict,
)

RATE = 48000
SECONDS = 30
LEVEL_DB = -32.0
CARRIER = 110.0


def _pcm(arr: np.ndarray) -> bytes:
    return np.clip(np.rint(arr), -32768, 32767).astype("<i2").tobytes()


def _silence(seconds: float = SECONDS) -> bytes:
    return bytes(int(RATE * seconds) * 4)


def _music(seconds: float = SECONDS, amp: float = 3000.0) -> bytes:
    t = np.arange(int(RATE * seconds)) / RATE
    sig = amp * (np.sin(2 * np.pi * 440 * t) + 0.5 * np.sin(2 * np.pi * 659.25 * t))
    return _pcm(np.stack([sig, sig], axis=1).ravel())


def _spec(mode: str, beat: float, **kw) -> PulseSpec:
    return PulseSpec(mode=mode, beat_hz=beat, carrier_hz=CARRIER, level_db=LEVEL_DB, **kw)


def _samples(pcm: bytes) -> np.ndarray:
    return np.frombuffer(pcm, dtype="<i2").astype(np.float64)


def test_note_hz_values():
    assert note_hz("A", 2) == pytest.approx(110.0)
    assert note_hz("D", 3) == pytest.approx(146.83, abs=0.01)
    assert note_hz("A", 4) == pytest.approx(440.0)
    assert note_hz("F#", 2) == pytest.approx(92.50, abs=0.01)
    assert note_hz("Bb", 2) == pytest.approx(note_hz("A#", 2))


@pytest.mark.parametrize("kw", [
    {"carrier_hz": 400.0},
    {"beat_hz": 60.0},
    {"level_db": -6.0},
    {"mode": "bogus"},
])
def test_spec_rejects_invalid(kw):
    base = {"mode": "isochronic", "beat_hz": 4.0, "carrier_hz": CARRIER, "level_db": LEVEL_DB}
    with pytest.raises(ValueError):
        PulseSpec(**{**base, **kw})


@pytest.mark.parametrize("source", ["silence", "music"])
@pytest.mark.parametrize("beat", [2.5, 9.0])
def test_isochronic_rate(beat, source):
    layer = PulseLayer(_spec("isochronic", beat, fade_in_s=0.0))
    src = _silence() if source == "silence" else _music()
    measured = measure_isochronic_rate(layer.mix(src), RATE, 2, CARRIER)
    print(f"beat {beat} ({source}) -> measured {measured:.4f}")
    assert measured == pytest.approx(beat, abs=0.1)


def test_phase_continuity():
    music = _music()
    whole = PulseLayer(_spec("isochronic", 4.0)).mix(music)
    layer = PulseLayer(_spec("isochronic", 4.0))
    step = len(music) // 3
    parts = b"".join(layer.mix(music[i * step:(i + 1) * step]) for i in range(3))
    assert np.max(np.abs(_samples(whole) - _samples(parts))) <= 1


def test_fade_in():
    mixed = PulseLayer(_spec("isochronic", 4.0, fade_in_s=20.0)).mix(_silence())
    x = _samples(mixed).reshape(-1, 2)[:, 0]
    early = np.mean(x[: RATE // 10] ** 2)
    late = np.mean(x[25 * RATE: 25 * RATE + RATE // 10] ** 2)
    assert early < late * 1e-3


def test_no_clipping():
    t = np.arange(RATE * 5) / RATE
    sig = 32767 * np.sin(2 * np.pi * 110 * t)
    music = _pcm(np.stack([sig, sig], axis=1).ravel())
    for mode in ("isochronic", "binaural"):
        out = _samples(PulseLayer(_spec(mode, 4.0, fade_in_s=0.0)).mix(music))
        assert out.max() <= 32767 and out.min() >= -32768
        assert len(out) == len(_samples(music))


def test_binaural():
    mixed = PulseLayer(_spec("binaural", 4.0, fade_in_s=0.0)).mix(_silence())
    beat = measure_binaural_beat(mixed, RATE, CARRIER)
    print(f"binaural measured {beat:.4f}")
    assert beat == pytest.approx(4.0, abs=0.1)
    data = _samples(mixed).reshape(-1, 2)
    freqs = np.fft.rfftfreq(len(data), 1 / RATE)
    left = freqs[np.argmax(np.abs(np.fft.rfft(data[:, 0])))]
    right = freqs[np.argmax(np.abs(np.fft.rfft(data[:, 1])))]
    assert left == pytest.approx(CARRIER, abs=0.1)
    assert right == pytest.approx(CARRIER + 4.0, abs=0.1)


def test_layer_level():
    music = _music(10)
    mixed = PulseLayer(_spec("isochronic", 4.0, fade_in_s=0.0)).mix(music)
    level = layer_level_db(mixed, music, LEVEL_DB)
    print(f"layer level {level:.2f} dB")
    assert LEVEL_DB - 12 <= level <= LEVEL_DB


def test_pulse_from_dict():
    assert pulse_from_dict(None) is None
    d = {"mode": "binaural", "beat_hz": 4.0, "carrier_hz": CARRIER, "level_db": LEVEL_DB}
    assert pulse_from_dict({**d, "enabled": False}) is None
    assert pulse_from_dict(d) == PulseSpec(**d)


def test_mono_isochronic():
    out = PulseLayer(_spec("isochronic", 4.0), channels=1).mix(bytes(RATE * 2))
    assert len(out) == RATE * 2
