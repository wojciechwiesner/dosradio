"""Render the same deck pairs through the prod mixer (local read-only snapshot) for A/B against sync_mix."""
import json
import sys

import soundfile as sf

sys.path.insert(0, "/Users/wojciechwiesner/Projects/labs/ambiradio-mix/prod_snapshot")
from app.mixer import mix_with_report  # noqa: E402

deck_a, deck_b, out_path, station_a, station_b = sys.argv[1:6]
tail, _ = sf.read(deck_a, always_2d=True, dtype="float32")
head, _ = sf.read(deck_b, always_2d=True, dtype="float32")
mix, report = mix_with_report(tail, head, station_a=station_a, station_b=station_b)
sf.write(out_path, mix, 48000)
data = report.to_dict()
data.pop("envelope_db", None)
print(json.dumps({k: data[k] for k in ("technique", "mode", "tail_bpm", "head_bpm", "bpm_delta_pct", "overlap_seconds")}))
