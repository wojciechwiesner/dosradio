"""Chat poller against a mocked YouTube API: chat id lookup, ingest, interval, quota, stop reasons, replies."""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import Database  # noqa: E402
from app.youtube_chat import MIN_POLL_S, ChatPoller, reply_text, to_message  # noqa: E402
from app.youtube_client import QuotaExhausted, QuotaTracker, YouTubeClient, YouTubeError  # noqa: E402
from app.youtube_moderation import ChatFilter  # noqa: E402
from app.youtube_store import YouTubeCommentStore  # noqa: E402

API_KEY = "test-api-key-not-real"
NOW = 1_790_000_000.0
STATION = "dos-groove"


def chat_item(msg_id: str, text: str, author: str = "UCfan", *, owner: bool = False, published: str = "2026-09-21T12:00:00Z"):
    return {"id": msg_id, "snippet": {"type": "textMessageEvent", "publishedAt": published,
                                      "textMessageDetails": {"messageText": text}},
            "authorDetails": {"channelId": author, "displayName": f"Fan {author}", "isChatOwner": owner}}


class FakeYouTube:
    """Records requests; answers videos.list and liveChat/messages pages in order."""

    def __init__(self, pages: list[dict], chat_id: str = "CHAT123") -> None:
        self.pages = pages
        self.chat_id = chat_id
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path
        if path.endswith("/videos"):
            return httpx.Response(200, json={"items": [{"liveStreamingDetails": {"activeLiveChatId": self.chat_id}}]})
        if path.endswith("/token"):
            return httpx.Response(200, json={"access_token": "ya29.fake", "expires_in": 3600})
        if path.endswith("/liveChat/messages") and request.method == "POST":
            return httpx.Response(200, json={"id": "posted"})
        if path.endswith("/liveChat/messages"):
            page = self.pages.pop(0) if self.pages else {"items": [], "pollingIntervalMillis": 5000}
            if "status" in page:
                return httpx.Response(page["status"], json={"error": {"message": "x", "errors": [{"reason": page["reason"]}]}})
            return httpx.Response(200, json=page)
        return httpx.Response(404, json={})


def make(tmp_path: Path, pages: list[dict], *, quota: int = 10_000, oauth: dict | None = None, replies: bool = False):
    fake = FakeYouTube(pages)
    http = httpx.AsyncClient(transport=httpx.MockTransport(fake))
    tracker = QuotaTracker(quota, reserve=0, clock=lambda: NOW)
    client = YouTubeClient(http, tracker, api_key=API_KEY, oauth=oauth, clock=lambda: NOW)
    store = YouTubeCommentStore(Database(tmp_path / "t.db"), clock=lambda: NOW)
    sleeps: list[float] = []

    async def sleep(seconds: float) -> None:
        sleeps.append(seconds)

    poller = ChatPoller(station_id=STATION, client=client, store=store, chat_filter=ChatFilter(is_banned=store.is_banned),
                        video_id="VID1", replies=replies, clock=lambda: 0.0, sleep=sleep)
    return poller, fake, store, sleeps


def test_poll_once_resolves_chat_and_queues_messages(tmp_path: Path) -> None:
    page = {"nextPageToken": "P2", "pollingIntervalMillis": 8000, "items": [
        chat_item("m1", "Jaki to utwór leci teraz?"),
        chat_item("m2", "wejdź na www.spam.com", author="UCspam"),
        chat_item("m3", "Wiadomość od właściciela", owner=True),
        {"id": "m4", "snippet": {"type": "superChatEvent"}, "authorDetails": {"channelId": "UCx"}},
    ]}
    poller, fake, store, _ = make(tmp_path, [page])
    wait = asyncio.run(poller.poll_once())
    assert poller.live_chat_id == "CHAT123"
    assert poller.page_token == "P2"
    assert poller.stats["queued"] == 1 and poller.stats["blocked"] == 1
    assert [c["text"] for c in store.queue("review")] == ["Jaki to utwór leci teraz?"]
    assert store.queue("yt_blocked")[0]["reason"] == "link"
    assert wait >= 8.0
    chat_call = fake.requests[-1]
    assert chat_call.url.params["liveChatId"] == "CHAT123"
    assert chat_call.headers["x-goog-api-key"] == API_KEY
    assert API_KEY not in str(chat_call.url)  # key travels in a header, not the URL


def test_page_token_is_sent_and_duplicates_skipped(tmp_path: Path) -> None:
    pages = [{"nextPageToken": "P2", "items": [chat_item("m1", "Pozdrawiam z Gdańska")]},
             {"nextPageToken": "P3", "items": [chat_item("m1", "Pozdrawiam z Gdańska")]}]
    poller, fake, store, _ = make(tmp_path, pages)
    asyncio.run(poller.poll_once())
    asyncio.run(poller.poll_once())
    assert fake.requests[-1].url.params["pageToken"] == "P2"
    assert len(store.queue("review")) == 1


def test_interval_respects_google_hint_and_quota_budget(tmp_path: Path) -> None:
    poller, _, _, _ = make(tmp_path, [])
    assert poller.interval(1000) >= MIN_POLL_S          # floor
    assert poller.interval(30_000) >= 30.0              # Google hint wins when larger
    poller.client.quota.used = poller.client.quota.daily_limit - 50  # 10 polls left today
    assert poller.interval(1000) > 60.0                 # spread the rest until the Pacific reset


def test_quota_exhaustion_stops_poller(tmp_path: Path) -> None:
    poller, _, _, _ = make(tmp_path, [], quota=3)       # less than one list call
    asyncio.run(poller.run())
    assert poller.state == "stopped"
    assert "localQuotaExhausted" in poller.last_error


def test_chat_ended_stops_and_transient_error_retries(tmp_path: Path) -> None:
    pages = [{"status": 500, "reason": "backendError"}, {"status": 403, "reason": "liveChatEnded"}]
    poller, _, _, sleeps = make(tmp_path, pages)
    asyncio.run(poller.run())
    assert poller.state == "stopped"
    assert len(sleeps) == 1                             # one backoff after the 500, then stop on liveChatEnded
    assert "liveChatEnded" in poller.last_error


def test_offline_broadcast_stops(tmp_path: Path) -> None:
    poller, _, _, _ = make(tmp_path, [{"items": [], "offlineAt": "2026-09-21T13:00:00Z"}])
    asyncio.run(poller.run())
    assert poller.state == "stopped"


def test_quota_tracker_reserve_and_day_roll() -> None:
    now = [NOW]
    tracker = QuotaTracker(100, reserve=50, clock=lambda: now[0])
    assert tracker.can_spend(50) and not tracker.can_spend(51)
    assert tracker.can_spend(100, use_reserve=True)
    tracker.spend(90)
    assert tracker.remaining() == 10
    now[0] += 86_400
    assert tracker.remaining() == 100


def test_insert_requires_oauth() -> None:
    http = httpx.AsyncClient(transport=httpx.MockTransport(FakeYouTube([])))
    client = YouTubeClient(http, QuotaTracker(10_000), api_key=API_KEY)
    with pytest.raises(YouTubeError) as caught:
        asyncio.run(client.insert_message("CHAT", "hej"))
    assert caught.value.reason == "oauthRequired"
    with pytest.raises(QuotaExhausted):
        asyncio.run(YouTubeClient(http, QuotaTracker(1), api_key=API_KEY).list_messages("CHAT"))


def test_replies_post_aired_answer_once(tmp_path: Path) -> None:
    oauth = {"client_id": "cid", "client_secret": "sec", "refresh_token": "ref"}
    poller, fake, store, _ = make(tmp_path, [{"items": [chat_item("m1", "Co sądzisz o jazzie?")]}], oauth=oauth, replies=True)
    asyncio.run(poller.poll_once())
    comment_id = store.queue("review")[0]["id"]
    with store.db.connect() as conn:
        conn.execute("INSERT INTO host_breaks (id, station_id, kind, text, created_at) VALUES ('b1', ?, 'comment', ?, ?)",
                     (STATION, "Jazz to wolność, dzięki za pytanie.", int(NOW)))
        conn.execute("UPDATE listener_comments SET status='aired', aired_at=?, break_id='b1' WHERE id=?", (int(NOW), comment_id))
    assert asyncio.run(poller.post_replies()) == 1
    assert asyncio.run(poller.post_replies()) == 0
    posted = [r for r in fake.requests if r.method == "POST" and r.url.path.endswith("/liveChat/messages")]
    body = json.loads(posted[0].content)
    assert body["snippet"]["textMessageDetails"]["messageText"].startswith("@Fan UCfan Jazz to wolność")
    assert posted[0].headers["authorization"] == "Bearer ya29.fake"


def test_message_helpers() -> None:
    assert to_message({"snippet": {"type": "chatEndedEvent"}}) is None
    assert len(reply_text("nick", "słowo " * 80)) <= 200


def test_backlog_from_before_start_is_skipped(tmp_path: Path) -> None:
    poller, _, store, _ = make(tmp_path, [{"items": [chat_item("old", "Stara wiadomość sprzed startu")]}])
    poller.started_at = NOW  # published 2026-09-21T12:00Z is long before this
    asyncio.run(poller.poll_once())
    assert store.queue("") == []
