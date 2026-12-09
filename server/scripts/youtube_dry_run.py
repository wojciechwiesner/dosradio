"""YouTube Live dry run: the real RestreamManager writes a local .flv instead of RTMPS.

Generates a 440 Hz Ogg tone, streams it through RestreamManager with the overlay frame, swaps the
on-screen comment half way through and prints the final status. No YouTube key or network needed.

    cd server && python scripts/youtube_dry_run.py /tmp/ytdry
    ffprobe -v error -show_entries stream=codec_name,width,height -of compact /tmp/ytdry/out.flv
"""
from __future__ import annotations

import asyncio
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.youtube_live import RestreamManager  # noqa: E402
from app.youtube_overlay import FrameInfo  # noqa: E402

STATION = "dos-groove"
DURATION_S = 10
COMMENT_AFTER_S = 4
CHUNK_BYTES = 4096
CHUNK_PAUSE_S = 0.02
POLL_S = 0.5
DUMMY_KEY = "dry-run-not-a-key"


def make_tone(path: Path) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency=440:duration={DURATION_S + 2}",
                    "-ac", "2", "-c:a", "libopus", str(path)], check=True)


async def run(work: Path) -> dict:
    tone, out = work / "tone.ogg", work / "out.flv"
    make_tone(tone)
    comment: dict = {"nick": "", "text": ""}

    async def audio(_sid: str):
        with tone.open("rb") as fh:
            while data := fh.read(CHUNK_BYTES):
                yield data
                await asyncio.sleep(CHUNK_PAUSE_S)

    def frame_info(_sid: str) -> FrameInfo:
        return FrameInfo("Dos Groove", "Funk, soul i groove", "Ania", now_playing="Test 440 Hz",
                         comment_nick=comment["nick"], comment_text=comment["text"])

    manager = RestreamManager(audio_source=audio, frame_info=frame_info, work_dir=work / "work",
                              env={"YOUTUBE_STREAM_KEY": DUMMY_KEY}, sink_override=lambda _sid: str(out),
                              duration_s=DURATION_S)
    print("start:", await manager.start(STATION))
    await asyncio.sleep(COMMENT_AFTER_S)
    comment.update(nick="Kasia", text="Pozdrawiam z Krakowa, świetna muzyka!")
    manager.refresh_frame(STATION)
    status = manager.status(STATION)
    for _ in range(int(DURATION_S * 4 / POLL_S)):
        await asyncio.sleep(POLL_S)
        status = manager.status(STATION)
        if not status["live"]:
            break
    await manager.stop(STATION)
    return status


if __name__ == "__main__":
    target = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/ytdry")
    target.mkdir(parents=True, exist_ok=True)
    print("final:", asyncio.run(run(target)))
