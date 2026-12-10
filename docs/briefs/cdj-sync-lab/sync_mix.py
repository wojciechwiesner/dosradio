"""CDJ-style SYNC transition prototype for AmbiRadio (offline render, lab only).

Blocks:
  - Beat This! (CPJKU, MIT): neural beat + downbeat grid per deck
  - Signalsmith Stretch via python-stretch (MIT): pitch-locked tempo sync of deck B
  - scipy Butterworth / numpy: 3-band isolator, bass swap, HPF/LPF sweeps, 3/4 dub echo

Transition (techno, 16 bars total, everything on bar downbeats):
  bars 1-8   deck B enters with bass killed, HPF sweeping down 1200 -> 20 Hz
  bar  9     bass swap on the downbeat (8 ms), deck A loses lows
  bars 9-14  deck A LPF sweeps 20 kHz -> 400 Hz + mid fades
  bars 15-16 deck A 3/4 dub echo tail feeding out, dry A gone on bar 15
  Optional: 1-bar riser-free "pre-drop" filter dip on deck B at bar 8 (off by default).

Usage: python sync_mix.py deckA.wav deckB.wav out.wav [--report out.json]
"""
import argparse
import json
from dataclasses import asdict, dataclass

import numpy as np
import python_stretch as ps
import soundfile as sf
from beat_this.inference import File2Beats
from scipy.signal import butter, sosfilt, sosfiltfilt

RATE = 48000
BEATS_PER_BAR = 4
MIX_BARS = 16
SWAP_BAR = 8          # zero-based bar index inside the mix where the bass swaps
ECHO_FROM_BAR = 14
SWAP_RAMP_S = 0.008
MAX_STRETCH = 0.12    # CDJ +/-12 % range; beyond this we refuse to sync


@dataclass
class DeckGrid:
    bpm: float
    beats: np.ndarray
    downbeats: np.ndarray


@dataclass
class SyncReport:
    bpm_a: float
    bpm_b_native: float
    stretch_ratio: float
    entry_a_s: float
    mix_seconds: float
    phase_error_ms_p50: float
    phase_error_ms_p95: float
    phase_error_ms_max: float
    verdict: str


def load(path: str) -> np.ndarray:
    audio, rate = sf.read(path, always_2d=True, dtype="float32")
    assert rate == RATE, f"{path}: need {RATE} Hz"
    return audio[:, :2] if audio.shape[1] >= 2 else np.repeat(audio, 2, axis=1)


def fit_rigid_grid(beats: np.ndarray) -> tuple[float, float, np.ndarray]:
    """Fit beat_time = intercept + period * index robustly.

    Beat This! emits beats on a 20 ms frame grid, so the median gap is quantized (0.48 s instead of
    0.4878 s at 123 BPM). Rounding indexes with that biased period slips a whole beat after ~30 beats.
    Grow the fit window progressively and refit, so the period is always known to sub-ms before indexing
    far beats. Returns (period, intercept, index_per_beat).
    """
    period = float(np.median(np.diff(beats[:17])))
    index = np.zeros(len(beats))
    window = 16
    while True:
        part = beats[:window]
        index_part = np.round((part - beats[0]) / period)
        period, intercept = np.polyfit(index_part, part, 1)
        if window >= len(beats):
            index = np.round((beats - intercept) / period)
            period, intercept = np.polyfit(index, beats, 1)
            return float(period), float(intercept), index
        window = min(len(beats), window * 2)


def track_grid(tracker: File2Beats, audio: np.ndarray) -> DeckGrid:
    tmp = "/tmp/_sync_mix_grid.wav"
    sf.write(tmp, audio, RATE)
    beats, downbeats = tracker(tmp)
    period, intercept, index = fit_rigid_grid(np.asarray(beats))
    grid_beats = intercept + period * np.arange(int(index[-1]) + 1)
    return DeckGrid(bpm=60.0 / period, beats=grid_beats, downbeats=np.asarray(downbeats))


def downbeat_phase(grid: DeckGrid) -> int:
    """Which beat index (0..3) of the regular grid is a downbeat, by majority vote."""
    votes = np.zeros(BEATS_PER_BAR)
    period = 60.0 / grid.bpm
    for d in grid.downbeats:
        k = int(np.round((d - grid.beats[0]) / period))
        votes[k % BEATS_PER_BAR] += 1
    return int(np.argmax(votes))


def stretch(audio: np.ndarray, ratio: float) -> np.ndarray:
    """Pitch-locked time stretch. ratio > 1 means longer (slower).

    Signalsmith's setTimeFactor is a SPEED factor (measured: 1.0921 -> output 0.9157x as long),
    so pass the inverse of the length ratio.
    """
    stretcher = ps.Signalsmith.Stretch()
    stretcher.preset(2, RATE)
    stretcher.setTimeFactor(1.0 / ratio)
    out = stretcher.process(np.ascontiguousarray(audio.T.astype(np.float32)))
    return np.asarray(out, dtype=np.float32).T


def sos_filter(audio: np.ndarray, kind: str, hz: float) -> np.ndarray:
    sos = butter(4, hz, btype=kind, fs=RATE, output="sos")
    return sosfiltfilt(sos, audio, axis=0).astype(np.float32)


def bands(audio: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    low = sos_filter(audio, "lowpass", 150.0)
    return low, audio - low


def sweep(audio: np.ndarray, kind: str, start_hz: float, end_hz: float, blocks: int = 64) -> np.ndarray:
    """Block-wise exponential filter sweep (state carried with sosfilt zi for continuity)."""
    out = np.zeros_like(audio)
    edges = np.linspace(0, len(audio), blocks + 1).astype(int)
    for i in range(blocks):
        hz = start_hz * (end_hz / start_hz) ** (i / max(1, blocks - 1))
        hz = min(max(hz, 20.0), RATE / 2 - 100)
        sos = butter(2, hz, btype=kind, fs=RATE, output="sos")
        seg = audio[edges[i]:edges[i + 1]]
        out[edges[i]:edges[i + 1]] = sosfilt(sos, seg, axis=0)
    return out


def dub_echo(audio: np.ndarray, beat_s: float, feedback: float = 0.55, repeats: int = 8) -> np.ndarray:
    """3/4-beat (dotted eighth) dub delay, darkened each repeat."""
    delay = int(0.75 * beat_s * RATE)
    out = np.zeros((len(audio) + delay * repeats, 2), dtype=np.float32)
    out[:len(audio)] += audio
    tap = audio
    for r in range(1, repeats + 1):
        tap = sos_filter(tap, "lowpass", max(900.0, 6000.0 * (0.75 ** r))) * feedback
        out[r * delay:r * delay + len(tap)] += tap[:, ::-1] if r % 2 else tap  # ping-pong
    return out


def ramp(n: int, start: float, end: float) -> np.ndarray:
    return np.linspace(start, end, n, dtype=np.float32)[:, None]


def phase_errors_ms(tracker: File2Beats, mix: np.ndarray, start: int, end: int, beat_s: float) -> np.ndarray:
    """Measure kick-grid regularity inside the overlap: deviation of detected beats from a fitted line."""
    tmp = "/tmp/_sync_mix_overlap.wav"
    sf.write(tmp, mix[start:end], RATE)
    beats, _ = tracker(tmp)
    if len(beats) < 8:
        return np.array([999.0])
    period, intercept, index = fit_rigid_grid(np.asarray(beats))
    return np.abs(beats - (intercept + period * index)) * 1000


def render(path_a: str, path_b: str, tracker: File2Beats) -> tuple[np.ndarray, SyncReport]:
    deck_a, deck_b = load(path_a), load(path_b)
    grid_a, grid_b = track_grid(tracker, deck_a), track_grid(tracker, deck_b)

    # Half/double-time guard: fold B's tempo into A's octave before syncing.
    bpm_b = grid_b.bpm
    for factor in (2.0, 0.5):
        if abs(bpm_b * factor - grid_a.bpm) < abs(bpm_b - grid_a.bpm):
            bpm_b *= factor
    ratio = bpm_b / grid_a.bpm
    assert abs(ratio - 1) <= MAX_STRETCH, f"tempo gap {ratio:.3f} outside +/-12 %, use echo-out instead"

    deck_b = stretch(deck_b, ratio)
    grid_b = track_grid(tracker, deck_b)
    beat_s = 60.0 / grid_a.bpm
    bar_s = beat_s * BEATS_PER_BAR

    # Entry points: deck A last full phrase that leaves MIX_BARS before its end; deck B first downbeat.
    phase_a, phase_b = downbeat_phase(grid_a), downbeat_phase(grid_b)
    a_downbeats = grid_a.beats[phase_a::BEATS_PER_BAR]
    b_downbeats = grid_b.beats[phase_b::BEATS_PER_BAR]
    mix_s = MIX_BARS * bar_s
    entry_a = float(a_downbeats[a_downbeats + mix_s <= len(deck_a) / RATE][-1])
    entry_b = float(b_downbeats[0])

    a0, b0, n = int(entry_a * RATE), int(entry_b * RATE), int(mix_s * RATE)
    seg_a = deck_a[a0:a0 + n]
    seg_b = deck_b[b0:b0 + n]
    assert len(seg_b) == n, "deck B too short for a 16-bar blend"

    bar = int(bar_s * RATE)
    swap = SWAP_BAR * bar
    ramp_n = int(SWAP_RAMP_S * RATE)

    # Deck B: highs/mids in with HPF sweep, bass held at 0 until the swap downbeat.
    low_b, top_b = bands(seg_b)
    top_b_in = top_b.copy()
    top_b_in[:swap] = sweep(top_b[:swap], "highpass", 1200.0, 20.0) * ramp(swap, 0.2, 1.0)
    low_gain_b = np.zeros((n, 1), dtype=np.float32)
    low_gain_b[swap:swap + ramp_n] = ramp(ramp_n, 0.0, 1.0)
    low_gain_b[swap + ramp_n:] = 1.0
    out_b = top_b_in + low_b * low_gain_b

    # Deck A: bass out on the swap, LPF sweep, dry gone at ECHO_FROM_BAR with a dub echo tail.
    low_a, top_a = bands(seg_a)
    low_gain_a = np.ones((n, 1), dtype=np.float32)
    low_gain_a[swap:swap + ramp_n] = ramp(ramp_n, 1.0, 0.0)
    low_gain_a[swap + ramp_n:] = 0.0
    echo_at = ECHO_FROM_BAR * bar
    top_a_out = top_a.copy()
    top_a_out[swap:echo_at] = sweep(top_a[swap:echo_at], "lowpass", 18000.0, 400.0) * ramp(echo_at - swap, 1.0, 0.6)
    top_a_out[echo_at:] = 0.0
    echo_src = top_a_out[echo_at - bar:echo_at] * ramp(bar, 0.0, 1.0)
    tail = dub_echo(echo_src, beat_s)
    out_a = top_a_out + low_a * low_gain_a
    tail_start = echo_at - bar
    space = min(n - tail_start, len(tail))
    out_a[tail_start:tail_start + space] += tail[:space] * 0.6

    blend = out_a + out_b
    peak = float(np.max(np.abs(blend)))
    if peak > 0.98:
        blend *= 0.98 / peak

    head = deck_a[:a0]
    rest_b = deck_b[b0 + n:]
    mix = np.concatenate([head, blend, rest_b]).astype(np.float32)

    errors = phase_errors_ms(tracker, mix, a0, a0 + n, beat_s)
    p95 = float(np.percentile(errors, 95))
    report = SyncReport(
        bpm_a=round(grid_a.bpm, 2), bpm_b_native=round(bpm_b, 2), stretch_ratio=round(ratio, 4),
        entry_a_s=round(entry_a, 3), mix_seconds=round(mix_s, 2),
        phase_error_ms_p50=round(float(np.median(errors)), 1), phase_error_ms_p95=round(p95, 1),
        phase_error_ms_max=round(float(np.max(errors)), 1),
        verdict="PASS" if p95 <= 8.0 and np.max(errors) <= 15.0 else "FAIL",
    )
    return mix, report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("deck_a")
    parser.add_argument("deck_b")
    parser.add_argument("out")
    parser.add_argument("--report")
    args = parser.parse_args()
    tracker = File2Beats(checkpoint_path="final0", device="cpu", dbn=False)
    mix, report = render(args.deck_a, args.deck_b, tracker)
    sf.write(args.out, mix, RATE)
    if args.report:
        with open(args.report, "w") as handle:
            json.dump(asdict(report), handle, indent=1)
    print(json.dumps(asdict(report)))


if __name__ == "__main__":
    main()
