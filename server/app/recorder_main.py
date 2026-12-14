"""Standalone Lyria recorder process: `python -m app.recorder_main`.

Runs DOSRADIO_RECORDER_SESSIONS parallel sessions outside the listener-facing API,
so heavy recording work cannot stall HTTP requests. Shares the data dir and SQLite DB with the API.
"""
from __future__ import annotations

import asyncio
import logging
import signal

from .archive import ArchiveRegistry
from .catalog import CatalogService
from .config import load_settings
from .db import Database
from .recorder import StationRecorder
from .recorder_status import write_status
from .telemetry import TelemetryService

STATUS_INTERVAL_SECONDS = 10

log = logging.getLogger("dosradio.recorder_main")


async def publish_status_loop(recorder: StationRecorder, data_dir) -> None:
    while recorder.running:
        write_status(data_dir, {
            "concurrency": recorder.concurrency,
            "active_stations": sorted(recorder.active_stations),
            "total_recorded_segments": recorder.total_recorded_segments,
            "session_failures": recorder.session_failures,
        })
        await asyncio.sleep(STATUS_INTERVAL_SECONDS)


async def run() -> None:
    settings = load_settings()
    db = Database(settings.data_dir / "dosradio.db")
    archives = ArchiveRegistry(settings.data_dir / "archive")
    catalog = CatalogService(db, archives)
    telemetry = TelemetryService(db)
    recorder = StationRecorder(
        settings.gemini_api_key,
        archives,
        specs_provider=catalog.active_specs,
        api_keys=settings.key_pool.all_keys(),
        on_segment_recorded=lambda sid, secs: telemetry.record_tokens(
            feature=f"lyria:{sid}", model="lyria-realtime-exp", prompt_tokens=0, output_tokens=0, audio_seconds=secs
        ),
    )
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)

    recorder.running = True  # status loop needs it before record_loop flips it itself
    tasks = [asyncio.create_task(recorder.record_loop()), asyncio.create_task(publish_status_loop(recorder, settings.data_dir))]
    await stop.wait()
    log.info("Stopping recorder")
    recorder.running = False
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    asyncio.run(run())


if __name__ == "__main__":
    main()
