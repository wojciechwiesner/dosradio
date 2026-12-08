"""Minimal YouTube Data API v3 client for live chat: API key or OAuth refresh token, with a quota ledger.

Only the calls AmbiRadio needs: find the live chat id, list chat messages, insert a chat message.
The HTTP transport is an injected ``httpx.AsyncClient`` so tests can mock every response.
"""
from __future__ import annotations

import datetime as dt
import time
from collections.abc import Mapping
from typing import Any, Callable

import httpx

try:
    from zoneinfo import ZoneInfo
    PACIFIC = ZoneInfo("America/Los_Angeles")   # YouTube quota resets at midnight Pacific Time
except Exception:  # pragma: no cover - tzdata missing
    PACIFIC = dt.timezone(dt.timedelta(hours=-8))

API_BASE = "https://www.googleapis.com/youtube/v3"
TOKEN_URL = "https://oauth2.googleapis.com/token"
HTTP_TIMEOUT_S = 15.0
TOKEN_EARLY_REFRESH_S = 60
COST_LIST_CHAT = 5             # liveChatMessages.list (tune via YOUTUBE_CHAT_LIST_COST if Google changes it)
COST_READ = 1                  # videos.list / liveBroadcasts.list
COST_INSERT = 50               # liveChatMessages.insert
CHAT_PAGE_SIZE = 200


class YouTubeError(RuntimeError):
    def __init__(self, status: int, reason: str, message: str = "") -> None:
        super().__init__(f"YouTube API {status} {reason}: {message}".strip())
        self.status = status
        self.reason = reason


class QuotaExhausted(YouTubeError):
    def __init__(self) -> None:
        super().__init__(429, "localQuotaExhausted", "daily quota budget used up")


class QuotaTracker:
    """Counts units spent per Pacific-time day so polling never burns the whole project quota."""

    def __init__(self, daily_limit: int, reserve: int = 0, clock: Callable[[], float] = time.time) -> None:
        self.daily_limit = daily_limit
        self.reserve = reserve
        self.clock = clock
        self.day = self._day()
        self.used = 0

    def _day(self) -> str:
        return dt.datetime.fromtimestamp(self.clock(), PACIFIC).strftime("%Y-%m-%d")

    def _roll(self) -> None:
        today = self._day()
        if today != self.day:
            self.day, self.used = today, 0

    def remaining(self) -> int:
        self._roll()
        return max(0, self.daily_limit - self.used)

    def can_spend(self, units: int, *, use_reserve: bool = False) -> bool:
        floor = 0 if use_reserve else self.reserve
        return self.remaining() - units >= floor

    def spend(self, units: int) -> None:
        self._roll()
        self.used += units

    def seconds_to_reset(self) -> float:
        now = dt.datetime.fromtimestamp(self.clock(), PACIFIC)
        midnight = (now + dt.timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        return max(1.0, (midnight - now).total_seconds())

    def status(self) -> dict[str, Any]:
        return {"day": self.day, "used": self.used, "limit": self.daily_limit, "remaining": self.remaining(),
                "reserve": self.reserve, "resets_in_s": int(self.seconds_to_reset())}


class YouTubeClient:
    def __init__(
        self,
        http: httpx.AsyncClient,
        quota: QuotaTracker,
        *,
        api_key: str = "",
        oauth: Mapping[str, str] | None = None,
        list_cost: int = COST_LIST_CHAT,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.http = http
        self.quota = quota
        self.api_key = api_key
        self.oauth = dict(oauth or {})
        self.list_cost = list_cost
        self.clock = clock
        self._token = ""
        self._token_expires = 0.0

    @property
    def has_oauth(self) -> bool:
        return all(self.oauth.get(k) for k in ("client_id", "client_secret", "refresh_token"))

    async def _access_token(self) -> str:
        if self._token and self.clock() < self._token_expires - TOKEN_EARLY_REFRESH_S:
            return self._token
        data = {"grant_type": "refresh_token", "client_id": self.oauth["client_id"],
                "client_secret": self.oauth["client_secret"], "refresh_token": self.oauth["refresh_token"]}
        response = await self.http.post(TOKEN_URL, data=data, timeout=HTTP_TIMEOUT_S)
        if response.status_code != 200:
            raise YouTubeError(response.status_code, "oauthRefreshFailed", "could not refresh the OAuth access token")
        body = response.json()
        self._token = body.get("access_token", "")
        self._token_expires = self.clock() + float(body.get("expires_in", 3600))
        return self._token

    async def _auth(self, *, need_oauth: bool) -> tuple[dict[str, str], dict[str, str]]:
        """Headers and params for a request. Keys travel in headers, never in logged URLs."""
        if self.has_oauth:
            return {"Authorization": f"Bearer {await self._access_token()}"}, {}
        if need_oauth:
            raise YouTubeError(401, "oauthRequired", "this call needs an OAuth refresh token")
        if not self.api_key:
            raise YouTubeError(401, "noCredentials", "set YOUTUBE_API_KEY or the YOUTUBE_OAUTH_* variables")
        return {"x-goog-api-key": self.api_key}, {}

    async def _call(self, method: str, path: str, cost: int, *, params: dict[str, Any] | None = None,
                    body: dict[str, Any] | None = None, need_oauth: bool = False, use_reserve: bool = False) -> dict[str, Any]:
        if not self.quota.can_spend(cost, use_reserve=use_reserve):
            raise QuotaExhausted()
        headers, auth_params = await self._auth(need_oauth=need_oauth)
        self.quota.spend(cost)
        response = await self.http.request(method, f"{API_BASE}/{path}", params={**(params or {}), **auth_params},
                                           json=body, headers=headers, timeout=HTTP_TIMEOUT_S)
        if response.status_code >= 400:
            raise _error_from(response)
        return response.json()

    async def live_chat_id_for_video(self, video_id: str) -> str:
        data = await self._call("GET", "videos", COST_READ, params={"part": "liveStreamingDetails", "id": video_id})
        items = data.get("items") or []
        return (items[0].get("liveStreamingDetails") or {}).get("activeLiveChatId", "") if items else ""

    async def live_chat_id_for_active_broadcast(self) -> str:
        data = await self._call("GET", "liveBroadcasts", COST_READ, need_oauth=True,
                                params={"part": "snippet", "broadcastStatus": "active", "broadcastType": "all"})
        items = data.get("items") or []
        return (items[0].get("snippet") or {}).get("liveChatId", "") if items else ""

    async def list_messages(self, live_chat_id: str, page_token: str = "") -> dict[str, Any]:
        params = {"liveChatId": live_chat_id, "part": "snippet,authorDetails", "maxResults": CHAT_PAGE_SIZE}
        if page_token:
            params["pageToken"] = page_token
        return await self._call("GET", "liveChat/messages", self.list_cost, params=params)

    async def insert_message(self, live_chat_id: str, text: str) -> dict[str, Any]:
        body = {"snippet": {"liveChatId": live_chat_id, "type": "textMessageEvent",
                            "textMessageDetails": {"messageText": text}}}
        return await self._call("POST", "liveChat/messages", COST_INSERT, params={"part": "snippet"},
                                body=body, need_oauth=True, use_reserve=True)


def _error_from(response: httpx.Response) -> YouTubeError:
    try:
        error = response.json().get("error", {})
        reason = ((error.get("errors") or [{}])[0]).get("reason", "") or error.get("status", "")
        return YouTubeError(response.status_code, reason or "httpError", error.get("message", ""))
    except Exception:
        return YouTubeError(response.status_code, "httpError")
