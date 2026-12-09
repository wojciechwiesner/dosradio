"""Live chat ingest: poll liveChatMessages.list, moderate, store into the comment pipeline.

Polling interval = the larger of Google's ``pollingIntervalMillis`` and a quota-derived interval
that spreads the remaining daily units evenly until the Pacific-time reset, never below a floor.
Optional replies (off by default, ``YOUTUBE_POST_REPLIES=1``) post the host's aired answer back.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import logging
import time
from typing import Any, Awaitable, Callable

from .youtube_client import QuotaExhausted, YouTubeClient, YouTubeError
from .youtube_moderation import MAX_CHAT_TEXT, ChatFilter
from .youtube_store import YouTubeCommentStore

log = logging.getLogger("dosradio.youtube.chat")

MIN_POLL_S = 5.0                # never poll faster than this, whatever Google suggests
MAX_POLL_S = 600.0              # never wait longer than this between polls while budget remains
ERROR_BACKOFF_S = 30.0          # wait after a transient API error
MAX_CONSECUTIVE_ERRORS = 8      # then the poller stops and the admin sees the error
BACKLOG_GRACE_S = 60            # on start, messages older than this are skipped (no replay of old chat)
STOP_REASONS = ("liveChatEnded", "liveChatNotFound", "liveChatDisabled", "forbidden", "quotaExceeded",
                "oauthRequired", "noCredentials", "oauthRefreshFailed")
REPLY_PREFIX = "@"


def parse_published(value: str) -> float:
    try:
        return dt.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except (AttributeError, ValueError):
        return 0.0


def to_message(item: dict[str, Any]) -> dict[str, Any] | None:
    """Flatten a liveChatMessage resource; None for non-text events (super chats, joins, deletions)."""
    snippet = item.get("snippet") or {}
    if snippet.get("type") != "textMessageEvent":
        return None
    author = item.get("authorDetails") or {}
    text = (snippet.get("textMessageDetails") or {}).get("messageText") or snippet.get("displayMessage") or ""
    return {
        "id": item.get("id", ""),
        "text": text,
        "author_channel_id": author.get("channelId") or snippet.get("authorChannelId") or "",
        "author_name": author.get("displayName", ""),
        "is_owner": bool(author.get("isChatOwner")),
        "published_at": parse_published(snippet.get("publishedAt", "")),
    }


def reply_text(nick: str, answer: str) -> str:
    text = f"{REPLY_PREFIX}{nick} {answer}".strip()
    return text if len(text) <= MAX_CHAT_TEXT else text[: MAX_CHAT_TEXT - 1].rsplit(" ", 1)[0] + "…"


class ChatPoller:
    def __init__(
        self,
        *,
        station_id: str,
        client: YouTubeClient,
        store: YouTubeCommentStore,
        chat_filter: ChatFilter,
        live_chat_id: str = "",
        video_id: str = "",
        replies: bool = False,
        active_pollers: Callable[[], int] = lambda: 1,
        clock: Callable[[], float] = time.time,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.station_id = station_id
        self.client = client
        self.store = store
        self.filter = chat_filter
        self.live_chat_id = live_chat_id
        self.video_id = video_id
        self.replies = replies
        self.active_pollers = active_pollers
        self.clock = clock
        self.sleep = sleep
        self.page_token = ""
        self.started_at = clock()
        self.state = "idle"
        self.last_error = ""
        self.stats = {"polls": 0, "received": 0, "queued": 0, "blocked": 0, "replies": 0}
        self.next_poll_s = MIN_POLL_S

    async def resolve_chat_id(self) -> str:
        if not self.live_chat_id and self.video_id:
            self.live_chat_id = await self.client.live_chat_id_for_video(self.video_id)
        if not self.live_chat_id and self.client.has_oauth:
            self.live_chat_id = await self.client.live_chat_id_for_active_broadcast()
        if not self.live_chat_id:
            raise YouTubeError(404, "liveChatNotFound", "set YOUTUBE_LIVE_CHAT_ID or YOUTUBE_VIDEO_ID, or OAuth")
        return self.live_chat_id

    def interval(self, polling_ms: int | None) -> float:
        """Seconds until the next poll, respecting Google's hint and the daily quota budget."""
        google_s = (polling_ms or 0) / 1000
        remaining_polls = max(1, (self.client.quota.remaining() - self.client.quota.reserve) // self.client.list_cost)
        budget_s = self.client.quota.seconds_to_reset() / remaining_polls * max(1, self.active_pollers())
        return min(MAX_POLL_S, max(MIN_POLL_S, google_s, budget_s))

    async def _ingest(self, item: dict[str, Any]) -> None:
        message = to_message(item)
        if message is None or message["is_owner"] or not message["author_channel_id"]:
            return
        if message["published_at"] and message["published_at"] < self.started_at - BACKLOG_GRACE_S:
            return
        if self.store.seen(message["id"]):
            return
        self.stats["received"] += 1
        verdict = await self.filter.judge(message["author_channel_id"], message["text"])
        if self.store.add(station_id=self.station_id, message=message, verdict=verdict):
            self.stats["queued" if verdict.ok else "blocked"] += 1

    async def poll_once(self) -> float:
        """One list call; returns the number of seconds to wait before the next one."""
        await self.resolve_chat_id()
        page = await self.client.list_messages(self.live_chat_id, self.page_token)
        self.stats["polls"] += 1
        self.page_token = page.get("nextPageToken", "") or self.page_token
        for item in page.get("items") or []:
            await self._ingest(item)
        if page.get("offlineAt"):
            raise YouTubeError(410, "liveChatEnded", "the broadcast went offline")
        if self.replies:
            await self.post_replies()
        self.next_poll_s = self.interval(page.get("pollingIntervalMillis"))
        return self.next_poll_s

    async def post_replies(self) -> int:
        posted = 0
        for due in self.store.replies_due(self.station_id):
            try:
                await self.client.insert_message(self.live_chat_id, reply_text(due["nick"], due["answer"]))
            except QuotaExhausted:
                break
            self.store.mark_replied(due["id"])
            posted += 1
        self.stats["replies"] += posted
        return posted

    async def run(self) -> None:
        self.state, errors = "running", 0
        while self.state == "running":
            try:
                wait = await self.poll_once()
                errors, self.last_error = 0, ""
            except asyncio.CancelledError:
                raise
            except YouTubeError as error:
                self.last_error = str(error)
                errors += 1
                if error.reason in STOP_REASONS or isinstance(error, QuotaExhausted) or errors >= MAX_CONSECUTIVE_ERRORS:
                    log.warning("youtube chat %s stopped: %s", self.station_id, error)
                    self.state = "stopped"
                    return
                wait = ERROR_BACKOFF_S
            except Exception as error:  # network trouble: retry with backoff
                self.last_error = f"{type(error).__name__}: {error}"
                errors += 1
                if errors >= MAX_CONSECUTIVE_ERRORS:
                    self.state = "stopped"
                    return
                wait = ERROR_BACKOFF_S
            await self.sleep(wait)

    def status(self) -> dict[str, Any]:
        return {"state": self.state, "live_chat_found": bool(self.live_chat_id), "last_error": self.last_error,
                "next_poll_s": round(self.next_poll_s, 1), "replies_enabled": self.replies, **self.stats}
