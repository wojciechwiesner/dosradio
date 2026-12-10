"""Measure phase alignment of a rendered transition window: rigid-grid deviation of beats in [start, end] s."""
import sys

import numpy as np
import soundfile as sf
from beat_this.inference import File2Beats

from sync_mix import fit_rigid_grid

tracker = File2Beats(checkpoint_path="final0", device="cpu", dbn=False)
path, start_s, end_s = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
audio, rate = sf.read(path, always_2d=True, dtype="float32")
sf.write("/tmp/_measure_window.wav", audio[int(start_s * rate):int(end_s * rate)], rate)
beats, _ = tracker("/tmp/_measure_window.wav")
period, intercept, index = fit_rigid_grid(np.asarray(beats))
dev = np.abs(np.asarray(beats) - (intercept + period * index)) * 1000
print(f"{path.split('/')[-1]:44s} window {start_s:.0f}-{end_s:.0f}s beats {len(beats)} "
      f"p50 {np.median(dev):.1f} p95 {np.percentile(dev, 95):.1f} max {np.max(dev):.1f} ms")
