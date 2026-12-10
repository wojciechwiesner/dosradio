"""Diagnose tempo stability: deviation of detected beats from a robust rigid grid."""
import sys

import numpy as np
from beat_this.inference import File2Beats

from sync_mix import fit_rigid_grid

tracker = File2Beats(checkpoint_path="final0", device="cpu", dbn=False)
for path in sys.argv[1:]:
    beats, _ = tracker(path)
    beats = np.asarray(beats)
    period, intercept, index = fit_rigid_grid(beats)
    dev = (beats - (intercept + period * index)) * 1000
    print(f"{path.split('/')[-1]:28s} bpm {60 / period:7.2f} beats {len(beats)} | rigid-grid deviation ms: "
          f"p50 {np.median(np.abs(dev)):5.1f} p95 {np.percentile(np.abs(dev), 95):5.1f} max {np.max(np.abs(dev)):5.1f} | "
          f"drift first->last 10 beats {np.mean(dev[-10:]) - np.mean(dev[:10]):6.1f} ms")
