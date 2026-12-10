"""Status file handoff between the standalone recorder and the API health endpoint."""
from __future__ import annotations

import json
import time

from app.recorder_status import STATUS_FILENAME, STATUS_STALE_SECONDS, external_recorder_enabled, read_status, write_status


def test_missing_status_is_not_alive(tmp_path):
    assert read_status(tmp_path)["alive"] is False


def test_written_status_is_alive_and_roundtrips(tmp_path):
    write_status(tmp_path, {"concurrency": 8, "active_stations": ["a", "b"]})
    status = read_status(tmp_path)
    assert status["alive"] is True
    assert status["concurrency"] == 8
    assert status["active_stations"] == ["a", "b"]


def test_stale_status_is_not_alive(tmp_path):
    (tmp_path / STATUS_FILENAME).write_text(json.dumps({"updated_at": time.time() - STATUS_STALE_SECONDS - 5}))
    assert read_status(tmp_path)["alive"] is False


def test_corrupt_status_is_not_alive(tmp_path):
    (tmp_path / STATUS_FILENAME).write_text("{not json")
    assert read_status(tmp_path)["alive"] is False


def test_external_mode_flag(monkeypatch):
    monkeypatch.delenv("DOSRADIO_RECORDER_MODE", raising=False)
    assert external_recorder_enabled() is False
    monkeypatch.setenv("DOSRADIO_RECORDER_MODE", "External")
    assert external_recorder_enabled() is True
