"""Wires the YouTube Live pieces together: restream manager, chat pollers, store, quota, overlay data."""
from __future__ import annotations

import asyncio
import contextlib
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Callable

import httpx

from .db import Database
from .moderation import GenerateText, LLMModerator
from .youtube_chat import ChatPoller
from .youtube_client import QuotaTracker, YouTubeClient
from .youtube_config import (DEFAULT_DAILY_QUOTA, channel_env, configured_channels, credentials_status, flag,
                             int_setting, key_source)
from .youtube_live import AudioSource, RestreamManager
from .youtube_moderation import ChatFilter
from .youtube_overlay import FrameInfo
from .youtube_store import YouTubeCommentStore

QUOTA_RESERVE_UNITS = 500        # kept for reply inserts and the next start-up lookups
StationLookup = Callable[[str], dict[str, Any] | None]


class YouTubeLiveService:
    def __init__(self, *, db: Database, audio_source: AudioSource, station_lookup: StationLookup,
                 work_dir: Path, generate: GenerateText | None = None, host_name: Callable[[str], str] = lambda _s: "",
                 env: Mapping[str, str] | None = None, http: httpx.AsyncClient | None = None,
                 sink_override: Callable[[str], str] | None = None) -> None:
        self.env = env
        self.station_lookup = station_lookup
        self.host_name = host_name
        self.store = YouTubeCommentStore(db)
        self.filter = ChatFilter(LLMModerator(generate) if generate else None, is_banned=self.store.is_banned)
        self.quota = QuotaTracker(int_setting("YOUTUBE_DAILY_QUOTA", DEFAULT_DAILY_QUOTA, env), QUOTA_RESERVE_UNITS)
        self.http = http or httpx.AsyncClient()
        self.client = YouTubeClient(self.http, self.quota, api_key=self._env("YOUTUBE_API_KEY"), oauth={
            "client_id": self._env("YOUTUBE_OAUTH_CLIENT_ID"),
            "client_secret": self._env("YOUTUBE_OAUTH_CLIENT_SECRET"),
            "refresh_token": self._env("YOUTUBE_OAUTH_REFRESH_TOKEN"),
        }, list_cost=int_setting("YOUTUBE_CHAT_LIST_COST", 5, env))
        self.restreams = RestreamManager(audio_source=audio_source, frame_info=self.frame_info, work_dir=work_dir,
                                         env=env, sink_override=sink_override)
        self.pollers: dict[str, ChatPoller] = {}
        self.poll_tasks: dict[str, asyncio.Task] = {}

    def _env(self, name: str) -> str:
        source = self.env if self.env is not None else os.environ
        return (source.get(name) or "").strip()

    def frame_info(self, station_id: str) -> FrameInfo:
        station = self.station_lookup(station_id) or {"name": station_id}
        latest = self.store.latest_on_screen(station_id)
        return FrameInfo(station_name=station.get("name") or station_id, tagline=station.get("tagline") or "",
                         host_name=self.host_name(station_id), comment_nick=(latest or {}).get("nick", ""),
                         comment_text=(latest or {}).get("text", ""))

    def chat_possible(self, station_id: str) -> bool:
        creds = credentials_status(self.env)
        has_target = bool(channel_env("YOUTUBE_LIVE_CHAT_ID", station_id, self.env)
                          or channel_env("YOUTUBE_VIDEO_ID", station_id, self.env))
        return creds["oauth"] or (creds["api_key"] and has_target)

    def _active_pollers(self) -> int:
        return sum(1 for task in self.poll_tasks.values() if not task.done())

    def start_chat(self, station_id: str) -> dict[str, Any]:
        task = self.poll_tasks.get(station_id)
        if task and not task.done():
            return self.pollers[station_id].status()
        if not self.chat_possible(station_id):
            raise ValueError("Brak danych YouTube API dla czatu (YOUTUBE_API_KEY + YOUTUBE_VIDEO_ID albo OAuth)")
        replies = flag("YOUTUBE_POST_REPLIES", self.env) and self.client.has_oauth
        poller = ChatPoller(station_id=station_id, client=self.client, store=self.store, chat_filter=self.filter,
                            live_chat_id=channel_env("YOUTUBE_LIVE_CHAT_ID", station_id, self.env),
                            video_id=channel_env("YOUTUBE_VIDEO_ID", station_id, self.env),
                            replies=replies, active_pollers=self._active_pollers)
        self.pollers[station_id] = poller
        self.poll_tasks[station_id] = asyncio.create_task(poller.run())
        return poller.status()

    async def stop_chat(self, station_id: str) -> None:
        task = self.poll_tasks.pop(station_id, None)
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        if station_id in self.pollers:
            self.pollers[station_id].state = "stopped"

    async def start(self, station_id: str, *, chat: bool = True) -> dict[str, Any]:
        restream = await self.restreams.start(station_id)
        chat_status: dict[str, Any] = {"state": "off"}
        if chat and self.chat_possible(station_id):
            chat_status = self.start_chat(station_id)
        return {"restream": restream, "chat": chat_status}

    async def stop(self, station_id: str) -> dict[str, Any]:
        await self.stop_chat(station_id)
        return {"restream": await self.restreams.stop(station_id), "chat": {"state": "stopped"}}

    async def shutdown(self) -> None:
        for station_id in list(self.poll_tasks):
            await self.stop_chat(station_id)
        await self.restreams.stop_all()
        with contextlib.suppress(Exception):
            await self.http.aclose()

    def channel_status(self, station_id: str) -> dict[str, Any]:
        station = self.station_lookup(station_id) or {}
        poller = self.pollers.get(station_id)
        return {"station_id": station_id, "name": station.get("name") or station_id,
                "key": "set" if key_source(station_id, self.env) != "missing" else "missing",
                "key_source": key_source(station_id, self.env), "chat_possible": self.chat_possible(station_id),
                "restream": self.restreams.status(station_id), "chat": poller.status() if poller else {"state": "off"}}

    def status(self) -> dict[str, Any]:
        ids = configured_channels(self.env)
        ids += [sid for sid in self.restreams.streams if sid not in ids]
        return {"credentials": credentials_status(self.env), "quota": self.quota.status(),
                "channels": [self.channel_status(sid) for sid in ids]}
