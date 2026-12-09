"""Approve / reject / ban flow, the hand-off into the host-break pipeline, and the admin router."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi import FastAPI, HTTPException, Request
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.comments import CommentService  # noqa: E402
from app.db import Database  # noqa: E402
from app.youtube_api import build_youtube_router  # noqa: E402
from app.youtube_moderation import ChatVerdict  # noqa: E402
from app.youtube_service import YouTubeLiveService  # noqa: E402
from app.youtube_store import YouTubeCommentStore  # noqa: E402

STATION = "dos-groove"
ADMIN_TOKEN = "admin-test-token"
SECRET_KEY = "super-secret-stream-key"


class Clock:
    def __init__(self) -> None:
        self.now = 1_790_000_000.0

    def __call__(self) -> float:
        return self.now


def message(msg_id: str, author: str = "UCfan", text: str = "Jaki to utwór?") -> dict:
    return {"id": msg_id, "author_channel_id": author, "author_name": f"Fan {author}", "text": text}


def test_review_queue_never_reaches_air_until_approved(tmp_path: Path) -> None:
    db, clock = Database(tmp_path / "t.db"), Clock()
    comments = CommentService(db, clock=clock)
    store = YouTubeCommentStore(db, clock=clock)
    comment_id = store.add(station_id=STATION, message=message("m1"), verdict=ChatVerdict(True, "Jaki to utwór?"))
    assert store.add(station_id=STATION, message=message("m1"), verdict=ChatVerdict(True, "x")) is None  # dedupe
    assert comments._best_pending(STATION) is None        # review status is invisible to the host
    assert comments.feed(STATION) == []                    # and to the public feed
    clock.now += 3600                                      # admin approves an hour later
    assert store.approve(comment_id, "admin@x")
    row = comments._best_pending(STATION)
    assert row is not None and row["id"] == comment_id     # still fresh: created_at moved to approval time
    assert comments.public(row)["source"] == "youtube"
    assert not store.approve(comment_id)                   # second review is refused
    assert store.latest_on_screen(STATION)["id"] == comment_id


def test_reject_and_ban(tmp_path: Path) -> None:
    store = YouTubeCommentStore(Database(tmp_path / "t.db"), clock=Clock())
    first = store.add(station_id=STATION, message=message("m1", "UCbad"), verdict=ChatVerdict(True, "pierwsza"))
    second = store.add(station_id=STATION, message=message("m2", "UCbad"), verdict=ChatVerdict(False, "", "caps"))
    other = store.add(station_id=STATION, message=message("m3", "UCok"), verdict=ChatVerdict(True, "dobra"))
    assert store.reject(other)
    assert store.get(other)["status"] == "rejected"
    assert store.ban("UCbad", author_name="Fan UCbad", admin="admin@x") == 2
    assert store.is_banned("UCbad")
    assert {store.get(first)["status"], store.get(second)["status"]} == {"rejected"}
    assert store.unban("UCbad") and not store.is_banned("UCbad")


def test_web_comments_keep_web_source(tmp_path: Path) -> None:
    db = Database(tmp_path / "t.db")
    comments = CommentService(db)
    with db.connect() as conn:
        conn.execute("""INSERT INTO listener_comments (id, station_id, host_name, actor_key, text, created_at)
                        VALUES ('c_web', ?, 'Ania', 'a', 'hej', 1)""", (STATION,))
        row = conn.execute("SELECT * FROM listener_comments WHERE id='c_web'").fetchone()
    assert comments.public(row)["source"] == "web"


def make_client(tmp_path: Path) -> tuple[TestClient, YouTubeLiveService]:
    def require_admin(request: Request) -> dict:
        if request.headers.get("x-admin-token") != ADMIN_TOKEN:
            raise HTTPException(401, "auth")
        return {"admin": True, "email": "admin@x"}

    async def silence(_sid: str):
        yield b""

    service = YouTubeLiveService(db=Database(tmp_path / "t.db"), audio_source=silence,
                                 station_lookup=lambda sid: {"id": sid, "name": "Dos Groove"} if sid == STATION else None,
                                 work_dir=tmp_path / "yt", env={"YOUTUBE_STREAM_KEY_DOS_GROOVE": SECRET_KEY})
    app = FastAPI()
    app.include_router(build_youtube_router(service, require_admin))
    return TestClient(app, headers={"x-admin-token": ADMIN_TOKEN}), service


def test_admin_router_status_never_leaks_key(tmp_path: Path) -> None:
    client, _ = make_client(tmp_path)
    assert TestClient(client.app).get("/radio-api/admin/youtube/status").status_code == 401
    body = client.get("/radio-api/admin/youtube/status").json()
    assert SECRET_KEY not in str(body)
    channel = body["channels"][0]
    assert channel["station_id"] == STATION and channel["key"] == "set" and channel["key_source"] == "channel"
    assert body["credentials"]["api_key"] is False and body["quota"]["limit"] == 10_000
    assert client.get("/radio-api/admin/youtube/status?station_id=nope").status_code == 404
    frame = client.get(f"/radio-api/admin/youtube/channels/{STATION}/frame.png")
    assert frame.status_code == 200 and frame.content[:4] == b"\x89PNG"


def test_admin_router_queue_actions(tmp_path: Path) -> None:
    client, service = make_client(tmp_path)
    ok_id = service.store.add(station_id=STATION, message=message("m1"), verdict=ChatVerdict(True, "Jaki to utwór?"))
    bad_id = service.store.add(station_id=STATION, message=message("m2", "UCbad"), verdict=ChatVerdict(True, "hmm"))
    queue = client.get("/radio-api/admin/youtube/queue").json()["items"]
    assert {item["id"] for item in queue} == {ok_id, bad_id}
    assert client.post(f"/radio-api/admin/youtube/comments/{ok_id}/approve").json()["comment"]["status"] == "pending"
    assert client.post(f"/radio-api/admin/youtube/comments/{ok_id}/approve").status_code == 409
    assert client.post(f"/radio-api/admin/youtube/comments/{bad_id}/ban", json={"reason": "spam"}).json()["rejected"] == 1
    assert client.get("/radio-api/admin/youtube/queue").json()["bans"][0]["author_channel_id"] == "UCbad"
    assert client.post("/radio-api/admin/youtube/comments/c_other/reject").status_code == 404
    assert client.get("/radio-api/admin/youtube/queue?status=bogus").status_code == 400
    assert client.delete("/radio-api/admin/youtube/bans/UCbad").json() == {"ok": True}


def test_chat_start_without_credentials_is_409(tmp_path: Path) -> None:
    client, _ = make_client(tmp_path)
    response = client.post(f"/radio-api/admin/youtube/channels/{STATION}/chat/start")
    assert response.status_code == 409
    assert client.post("/radio-api/admin/youtube/channels/nope/start").status_code == 404


@pytest.mark.parametrize("env, expected", [
    ({}, False),
    ({"YOUTUBE_API_KEY": "k"}, False),
    ({"YOUTUBE_API_KEY": "k", "YOUTUBE_VIDEO_ID": "v"}, True),
    ({"YOUTUBE_OAUTH_CLIENT_ID": "a", "YOUTUBE_OAUTH_CLIENT_SECRET": "b", "YOUTUBE_OAUTH_REFRESH_TOKEN": "c"}, True),
])
def test_chat_possible(tmp_path: Path, env: dict, expected: bool) -> None:
    service = YouTubeLiveService(db=Database(tmp_path / "t.db"), audio_source=lambda sid: None,
                                 station_lookup=lambda sid: None, work_dir=tmp_path, env=env)
    assert service.chat_possible(STATION) is expected
