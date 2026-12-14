"""Parallel recorder: N workers hold N Lyria sessions, each on a distinct station. No network."""
from __future__ import annotations

import asyncio

import pytest

from app import recorder as recorder_module
from app.archive import ArchiveRegistry
from app.recorder import MAX_RECORDER_CONCURRENCY, StationRecorder, recorder_concurrency_from_env

SPECS = {f"st-{i}": {"prompt": f"prompt {i}"} for i in range(5)}


def make_recorder(tmp_path, concurrency):
    return StationRecorder("k", ArchiveRegistry(tmp_path), specs_provider=lambda: SPECS, concurrency=concurrency)


def test_env_concurrency_is_clamped(monkeypatch):
    monkeypatch.delenv("DOSRADIO_RECORDER_SESSIONS", raising=False)
    assert recorder_concurrency_from_env() == 1
    monkeypatch.setenv("DOSRADIO_RECORDER_SESSIONS", "11")
    assert recorder_concurrency_from_env() == 11
    monkeypatch.setenv("DOSRADIO_RECORDER_SESSIONS", "99")
    assert recorder_concurrency_from_env() == MAX_RECORDER_CONCURRENCY
    monkeypatch.setenv("DOSRADIO_RECORDER_SESSIONS", "0")
    assert recorder_concurrency_from_env() == 1
    monkeypatch.setenv("DOSRADIO_RECORDER_SESSIONS", "abc")
    assert recorder_concurrency_from_env() == 1


def test_pick_skips_excluded_stations(tmp_path):
    rec = make_recorder(tmp_path, 1)
    assert rec.pick_station_to_record(exclude={"st-0", "st-1"}) in {"st-2", "st-3", "st-4"}
    assert rec.pick_station_to_record(exclude=set(SPECS)) is None


@pytest.mark.anyio
async def test_workers_record_distinct_stations_in_parallel(tmp_path, monkeypatch):
    monkeypatch.setattr(recorder_module, "WORKER_START_STAGGER_SECONDS", 0)
    monkeypatch.setattr(recorder_module, "IDLE_RETRY_SECONDS", 0.01)
    rec = make_recorder(tmp_path, 3)
    started: list[str] = []
    peak = 0

    async def fake_session(station_id, spec, num_segments=6, api_key=None):
        nonlocal peak
        started.append(station_id)
        peak = max(peak, len(rec.active_stations))
        await asyncio.sleep(0.05)

    monkeypatch.setattr(rec, "record_session", fake_session)
    task = asyncio.create_task(rec.record_loop())
    await asyncio.sleep(0.03)
    assert len(rec.active_stations) == 3  # three sessions open at once
    assert len(set(rec.active_stations)) == 3  # each on its own station
    rec.running = False
    await asyncio.wait_for(task, timeout=3)
    assert peak == 3
    assert rec.active_stations == set()


def test_workers_spread_sessions_across_all_api_keys(tmp_path, monkeypatch):
    """Each Google key has its own Lyria quota: worker i must use keys[i % n]."""
    import asyncio

    rec = StationRecorder("k0", ArchiveRegistry(tmp_path), specs_provider=lambda: SPECS, concurrency=4,
                          api_keys=["k0", "k1"])
    used: list[tuple[int, str]] = []

    async def fake_session(station_id, spec, num_segments=6, api_key=None):
        used.append((station_id, api_key))
        rec.running = False

    monkeypatch.setattr(rec, "record_session", fake_session)

    async def run():
        rec.running = True
        await asyncio.gather(*(rec._worker_loop(i) for i in range(4)))

    asyncio.run(run())
    assert {key for _, key in used} <= {"k0", "k1"}
    assert rec.api_keys == ["k0", "k1"]
    assert StationRecorder("solo", ArchiveRegistry(tmp_path), specs_provider=lambda: SPECS).api_keys == ["solo"]
