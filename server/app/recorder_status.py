"""Status file shared between the standalone recorder process and the API health endpoint."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

STATUS_FILENAME = "recorder_status.json"
STATUS_STALE_SECONDS = 60
EXTERNAL_MODE = "external"


def external_recorder_enabled() -> bool:
    """True when recording runs in its own process (DOSRADIO_RECORDER_MODE=external)."""
    return os.environ.get("DOSRADIO_RECORDER_MODE", "").strip().lower() == EXTERNAL_MODE


def write_status(data_dir: Path, status: dict) -> None:
    """Atomically publish the recorder state (tmp file + rename)."""
    path = data_dir / STATUS_FILENAME
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({**status, "updated_at": time.time(), "pid": os.getpid()}))
    tmp.replace(path)


def read_status(data_dir: Path) -> dict:
    """Return the last published status, with `alive` false when missing or older than STATUS_STALE_SECONDS."""
    path = data_dir / STATUS_FILENAME
    try:
        status = json.loads(path.read_text())
    except (OSError, ValueError):
        return {"alive": False, "reason": "no status file"}
    age = time.time() - float(status.get("updated_at", 0))
    status["alive"] = age <= STATUS_STALE_SECONDS
    status["age_s"] = round(age, 1)
    return status
