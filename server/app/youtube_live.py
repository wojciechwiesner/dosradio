"""Per-channel YouTube Live restream: station audio (shared stream.py encoder) + still frame -> RTMPS.

One ffmpeg per channel reads Ogg/Opus from stdin (bytes from ``StreamHub.stream_for(...).subscribe()``)
and the overlay PNG (``-loop 1``), encodes H.264 + AAC and pushes FLV to
``rtmps://a.rtmps.youtube.com/live2/<key>``. When ffmpeg dies it is restarted with backoff.
Processes run in their own session and are killed as a group (``stream._kill``).
The stream key is read from the environment only and masked in every log line and status.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import shutil
import time
from collections import deque
from collections.abc import AsyncIterator, Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .stream import _kill
from .youtube_config import int_setting, rtmps_url, stream_key
from .youtube_overlay import FrameInfo, write_frame

log = logging.getLogger("dosradio.youtube.live")

DEFAULT_FPS = 30
DEFAULT_VIDEO_KBPS = 2500
AUDIO_KBPS = 128
AUDIO_RATE = 44100
GOP_SECONDS = 2                  # YouTube wants a keyframe at least every 2-4 s
FRAME_REFRESH_S = 15             # re-render the overlay (now playing, approved chat)
BACKOFF_BASE_S = 2.0
BACKOFF_MAX_S = 60.0
STABLE_RUN_S = 120               # a run this long resets the backoff
STDERR_LINES = 20
MASK = "****"
RTMP_KEY_RE = re.compile(r"(rtmps?://\S+?/)[^\s/'\":?]+(?=[\s'\":?]|$)")

AudioSource = Callable[[str], AsyncIterator[bytes]]
FrameInfoFn = Callable[[str], FrameInfo]


def build_ffmpeg_cmd(frame_path: Path, sink: str, *, ffmpeg: str = "ffmpeg", fps: int = DEFAULT_FPS,
                     video_kbps: int = DEFAULT_VIDEO_KBPS, duration_s: float | None = None) -> list[str]:
    """Pure command builder (unit tested). ``sink`` is an RTMP(S) URL or a local file for dry runs."""
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "warning", "-nostdin",
           "-thread_queue_size", "1024", "-f", "ogg", "-i", "pipe:0",
           "-re", "-f", "image2", "-loop", "1", "-framerate", str(fps), "-i", str(frame_path),
           "-map", "1:v:0", "-map", "0:a:0",
           "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage", "-pix_fmt", "yuv420p",
           "-r", str(fps), "-g", str(fps * GOP_SECONDS), "-keyint_min", str(fps * GOP_SECONDS), "-sc_threshold", "0",
           "-b:v", f"{video_kbps}k", "-maxrate", f"{video_kbps}k", "-bufsize", f"{video_kbps * 2}k",
           "-c:a", "aac", "-b:a", f"{AUDIO_KBPS}k", "-ar", str(AUDIO_RATE), "-ac", "2"]
    if duration_s:
        cmd += ["-t", str(duration_s)]
    if sink.startswith(("rtmp://", "rtmps://")):
        cmd += ["-f", "flv", "-flvflags", "no_duration_filesize", sink]
    else:
        cmd += ["-y", sink]
    return cmd


def mask_text(text: str) -> str:
    """Replace the last path segment (the stream key) of every RTMP(S) URL in ``text``."""
    return RTMP_KEY_RE.sub(lambda m: m.group(1) + MASK, text)


def mask_cmd(cmd: list[str]) -> str:
    """Command line safe for logs."""
    return mask_text(" ".join(cmd))


@dataclass
class Restream:
    station_id: str
    sink: str
    state: str = "starting"
    started_at: float = 0.0
    run_started_at: float = 0.0
    restarts: int = 0
    last_exit: int | None = None
    stderr_tail: deque[str] = field(default_factory=lambda: deque(maxlen=STDERR_LINES))
    task: asyncio.Task | None = None
    process: asyncio.subprocess.Process | None = None
    stopping: bool = False

    def status(self) -> dict[str, Any]:
        live = self.state == "live" and self.process is not None and self.process.returncode is None
        return {"station_id": self.station_id, "state": self.state, "live": live, "restarts": self.restarts,
                "started_at": int(self.started_at) or None, "last_exit": self.last_exit,
                "sink": "youtube" if self.sink.startswith(("rtmp://", "rtmps://")) else "file",
                "log": list(self.stderr_tail)[-5:]}


class RestreamManager:
    def __init__(self, *, audio_source: AudioSource, frame_info: FrameInfoFn, work_dir: Path,
                 env: Mapping[str, str] | None = None, ffmpeg: str | None = None,
                 sink_override: Callable[[str], str] | None = None, duration_s: float | None = None) -> None:
        self.audio_source = audio_source
        self.frame_info = frame_info
        self.work_dir = work_dir
        self.env = env
        self.ffmpeg = ffmpeg or shutil.which("ffmpeg") or "ffmpeg"
        self.sink_override = sink_override      # dry runs: station_id -> local file or rtmp://127.0.0.1
        self.duration_s = duration_s
        self.fps = int_setting("YOUTUBE_FPS", DEFAULT_FPS, env)
        self.video_kbps = int_setting("YOUTUBE_VIDEO_KBPS", DEFAULT_VIDEO_KBPS, env)
        self.streams: dict[str, Restream] = {}

    def frame_path(self, station_id: str) -> Path:
        return self.work_dir / f"{station_id}.png"

    def refresh_frame(self, station_id: str) -> Path:
        return write_frame(self.frame_info(station_id), self.frame_path(station_id))

    def _sink(self, station_id: str) -> str:
        if self.sink_override is not None:
            return self.sink_override(station_id)
        key = stream_key(station_id, self.env)
        if not key:
            raise ValueError("Brak klucza YouTube dla tego kanału (YOUTUBE_STREAM_KEY)")
        return rtmps_url(key)

    def is_running(self, station_id: str) -> bool:
        stream = self.streams.get(station_id)
        return bool(stream and stream.task and not stream.task.done())

    async def start(self, station_id: str) -> dict[str, Any]:
        if self.is_running(station_id):
            return self.streams[station_id].status()
        stream = Restream(station_id, self._sink(station_id), started_at=time.time())
        self.refresh_frame(station_id)
        stream.task = asyncio.create_task(self._supervise(stream))
        self.streams[station_id] = stream
        return stream.status()

    async def stop(self, station_id: str) -> dict[str, Any]:
        stream = self.streams.get(station_id)
        if stream is None:
            return {"station_id": station_id, "state": "stopped", "live": False}
        stream.stopping = True
        if stream.process is not None:
            await _kill(stream.process)
        if stream.task is not None:
            stream.task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await stream.task
        stream.state = "stopped"
        return stream.status()

    async def stop_all(self) -> None:
        for station_id in list(self.streams):
            await self.stop(station_id)

    def status(self, station_id: str) -> dict[str, Any]:
        stream = self.streams.get(station_id)
        return stream.status() if stream else {"station_id": station_id, "state": "stopped", "live": False}

    async def _supervise(self, stream: Restream) -> None:
        backoff = BACKOFF_BASE_S
        while not stream.stopping:
            stream.run_started_at = time.time()
            stream.last_exit = await self._run_once(stream)
            if stream.stopping or (self.duration_s and stream.last_exit == 0):
                break
            stream.restarts += 1
            backoff = BACKOFF_BASE_S if time.time() - stream.run_started_at > STABLE_RUN_S else min(BACKOFF_MAX_S, backoff * 2)
            stream.state = "restarting"
            log.warning("youtube restream %s exited %s, restart in %.0fs", stream.station_id, stream.last_exit, backoff)
            await asyncio.sleep(backoff)
        stream.state = "stopped" if stream.stopping else "finished"

    async def _run_once(self, stream: Restream) -> int | None:
        cmd = build_ffmpeg_cmd(self.frame_path(stream.station_id), stream.sink, ffmpeg=self.ffmpeg, fps=self.fps,
                               video_kbps=self.video_kbps, duration_s=self.duration_s)
        log.info("youtube restream %s: %s", stream.station_id, mask_cmd(cmd))
        process = await asyncio.create_subprocess_exec(*cmd, stdin=asyncio.subprocess.PIPE,
                                                       stdout=asyncio.subprocess.DEVNULL,
                                                       stderr=asyncio.subprocess.PIPE, start_new_session=True)
        stream.process, stream.state = process, "live"
        helpers = [asyncio.create_task(coro) for coro in
                   (self._pump(stream, process), self._read_stderr(stream, process), self._refresh_loop(stream))]
        try:
            return await process.wait()
        finally:
            for task in helpers:
                task.cancel()
            await asyncio.gather(*helpers, return_exceptions=True)
            await _kill(process)

    async def _pump(self, stream: Restream, process: asyncio.subprocess.Process) -> None:
        assert process.stdin is not None
        source = self.audio_source(stream.station_id)
        try:
            async for chunk in source:
                process.stdin.write(chunk)
                await process.stdin.drain()
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            with contextlib.suppress(Exception):
                await source.aclose()  # unsubscribe from the shared station encoder
            with contextlib.suppress(Exception):
                process.stdin.close()

    @staticmethod
    async def _read_stderr(stream: Restream, process: asyncio.subprocess.Process) -> None:
        assert process.stderr is not None
        async for raw in process.stderr:
            line = raw.decode("utf-8", "replace").strip()
            if line:
                stream.stderr_tail.append(mask_text(line.replace(stream.sink, mask_text(stream.sink))))

    async def _refresh_loop(self, stream: Restream) -> None:
        while True:
            await asyncio.sleep(FRAME_REFRESH_S)
            with contextlib.suppress(Exception):
                self.refresh_frame(stream.station_id)
