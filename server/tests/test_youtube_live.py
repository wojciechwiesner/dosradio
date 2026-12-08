"""Restream: ffmpeg command builder, key masking, env config, overlay frame, supervisor restart + kill."""
from __future__ import annotations

import asyncio
import os
import stat
import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import youtube_live  # noqa: E402
from app.youtube_config import configured_channels, credentials_status, key_source, stream_key  # noqa: E402
from app.youtube_live import RestreamManager, build_ffmpeg_cmd, mask_cmd, mask_text  # noqa: E402
from app.youtube_overlay import FRAME_H, FRAME_W, FrameInfo, write_frame  # noqa: E402

KEY = "abcd-efgh-ijkl-mnop-qrst"
SINK = f"rtmps://a.rtmps.youtube.com/live2/{KEY}"


def test_ffmpeg_command_for_youtube() -> None:
    cmd = build_ffmpeg_cmd(Path("/tmp/f.png"), SINK, fps=30, video_kbps=2500)
    joined = " ".join(cmd)
    assert cmd[cmd.index("-i") + 1] == "pipe:0" and "-f ogg" in joined
    assert "-loop 1" in joined and "/tmp/f.png" in joined
    assert "-c:v libx264" in joined and "-tune stillimage" in joined and "-pix_fmt yuv420p" in joined
    assert cmd[cmd.index("-g") + 1] == "60"                     # keyframe every 2 s at 30 fps
    assert "-c:a aac" in joined and "-ar 44100" in joined and "-b:a 128k" in joined
    assert cmd[-3:] == ["-flvflags", "no_duration_filesize", SINK] and cmd[-5:-3] == ["-f", "flv"]
    assert "-t" not in cmd


def test_ffmpeg_command_for_file_dry_run() -> None:
    cmd = build_ffmpeg_cmd(Path("f.png"), "/tmp/out.flv", duration_s=8)
    assert cmd[-2:] == ["-y", "/tmp/out.flv"]
    assert cmd[cmd.index("-t") + 1] == "8"


def test_key_is_masked_everywhere() -> None:
    assert KEY not in mask_cmd(build_ffmpeg_cmd(Path("f.png"), SINK))
    assert mask_text(f"[flv] Failed to connect {SINK}: I/O error").endswith("live2/****: I/O error")


def test_stream_key_lookup_per_channel_then_global() -> None:
    env = {"YOUTUBE_STREAM_KEY": "global-key", "YOUTUBE_STREAM_KEY_DOS_GROOVE": "groove-key"}
    assert stream_key("dos-groove", env) == "groove-key"
    assert stream_key("dos-chill", env) == "global-key"
    assert key_source("dos-groove", env) == "channel" and key_source("dos-chill", env) == "global"
    assert key_source("dos-chill", {}) == "missing"
    assert configured_channels({"YOUTUBE_CHANNELS": "dos-chill, BAD ID", **env}) == ["dos-chill", "dos-groove"]
    status = credentials_status(env)
    assert status == {"stream_key_global": True, "api_key": False, "oauth": False, "replies_enabled": False}
    assert "global-key" not in str(status)


def test_overlay_frame_is_written_atomically(tmp_path: Path) -> None:
    path = write_frame(FrameInfo("Dos Groove", "Funk i soul", "Ania", comment_nick="Kasia",
                                 comment_text="Pozdrawiam z Krakowa, świetna muzyka!"), tmp_path / "f.png")
    with Image.open(path) as img:
        assert img.size == (FRAME_W, FRAME_H)
    assert not list(tmp_path.glob(".*.tmp.png"))


def test_start_without_key_is_refused(tmp_path: Path) -> None:
    manager = RestreamManager(audio_source=lambda sid: _silence(), frame_info=lambda sid: FrameInfo(sid),
                              work_dir=tmp_path, env={})
    with pytest.raises(ValueError):
        asyncio.run(manager.start("dos-groove"))


async def _silence():
    while True:
        yield b"\x00" * 64
        await asyncio.sleep(0.01)


def _fake_ffmpeg(tmp_path: Path, body: str) -> str:
    script = tmp_path / "fake-ffmpeg"
    script.write_text(f"#!/bin/sh\n{body}\n")
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return str(script)


def test_supervisor_restarts_crashed_ffmpeg(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(youtube_live, "BACKOFF_BASE_S", 0.01)
    monkeypatch.setattr(youtube_live, "BACKOFF_MAX_S", 0.02)

    async def scenario() -> dict:
        manager = RestreamManager(audio_source=lambda sid: _silence(), frame_info=lambda sid: FrameInfo(sid),
                                  work_dir=tmp_path, env={"YOUTUBE_STREAM_KEY": KEY},
                                  ffmpeg=_fake_ffmpeg(tmp_path, "echo boom >&2; exit 1"))
        await manager.start("dos-groove")
        await asyncio.sleep(0.5)
        status = manager.status("dos-groove")
        await manager.stop("dos-groove")
        return status

    status = asyncio.run(scenario())
    assert status["restarts"] >= 2 and status["last_exit"] == 1
    assert KEY not in str(status)


def test_stop_kills_running_ffmpeg_group(tmp_path: Path) -> None:
    pid_file = tmp_path / "pid"

    async def scenario() -> tuple[int, dict]:
        manager = RestreamManager(audio_source=lambda sid: _silence(), frame_info=lambda sid: FrameInfo(sid),
                                  work_dir=tmp_path, env={"YOUTUBE_STREAM_KEY": KEY},
                                  ffmpeg=_fake_ffmpeg(tmp_path, f"echo $$ > {pid_file}; cat > /dev/null"))
        await manager.start("dos-groove")
        for _ in range(50):
            if pid_file.exists() and pid_file.read_text().strip():
                break
            await asyncio.sleep(0.02)
        assert manager.status("dos-groove")["live"] is True
        stopped = await manager.stop("dos-groove")
        return int(pid_file.read_text()), stopped

    pid, stopped = asyncio.run(scenario())
    assert stopped["state"] == "stopped" and stopped["live"] is False
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)
