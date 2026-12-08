"""Admin endpoints for YouTube Live: key status, start/stop per channel, chat moderation queue.

All routes sit under ``/radio-api/admin/youtube`` and use the same admin guard as admin_api.py.
No route ever returns a stream key, API key or OAuth secret; only "set" / "missing".
"""
from __future__ import annotations

from typing import Any, Callable

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .youtube_config import STATION_ID_RE
from .youtube_service import YouTubeLiveService
from .youtube_store import QUEUE_STATUSES, STATUS_REVIEW

COMMENT_ID_PREFIX = "yt"  # ids from comments._token("yt"); get() joins youtube_comment_meta


class StartRequest(BaseModel):
    chat: bool = True


class BanRequest(BaseModel):
    reason: str = Field(default="", max_length=200)


def build_youtube_router(service: YouTubeLiveService, require_admin: Callable[..., Any]) -> APIRouter:
    router = APIRouter(prefix="/radio-api/admin/youtube")

    def _station(station_id: str) -> str:
        if not STATION_ID_RE.match(station_id or "") or service.station_lookup(station_id) is None:
            raise HTTPException(404, "Nie ma takiej stacji")
        return station_id

    def _comment(comment_id: str) -> dict[str, Any]:
        found = service.store.get(comment_id) if comment_id.startswith(COMMENT_ID_PREFIX) else None
        if found is None:
            raise HTTPException(404, "Nie ma takiego komentarza z YouTube")
        return found

    @router.get("/status")
    def youtube_status(station_id: str = "", _admin: dict = Depends(require_admin)) -> dict[str, Any]:
        data = service.status()
        if station_id and not any(ch["station_id"] == station_id for ch in data["channels"]):
            data["channels"].append(service.channel_status(_station(station_id)))
        return data

    @router.post("/channels/{station_id}/start")
    async def youtube_start(station_id: str, body: StartRequest | None = None,
                            _admin: dict = Depends(require_admin)) -> dict[str, Any]:
        try:
            result = await service.start(_station(station_id), chat=(body or StartRequest()).chat)
        except ValueError as error:
            raise HTTPException(409, str(error)) from error
        return {"ok": True, **result}

    @router.post("/channels/{station_id}/stop")
    async def youtube_stop(station_id: str, _admin: dict = Depends(require_admin)) -> dict[str, Any]:
        return {"ok": True, **await service.stop(_station(station_id))}

    @router.post("/channels/{station_id}/chat/start")
    def youtube_chat_start(station_id: str, _admin: dict = Depends(require_admin)) -> dict[str, Any]:
        try:
            return {"ok": True, "chat": service.start_chat(_station(station_id))}
        except ValueError as error:
            raise HTTPException(409, str(error)) from error

    @router.post("/channels/{station_id}/chat/stop")
    async def youtube_chat_stop(station_id: str, _admin: dict = Depends(require_admin)) -> dict[str, Any]:
        await service.stop_chat(_station(station_id))
        return {"ok": True}

    @router.get("/channels/{station_id}/frame.png")
    def youtube_frame(station_id: str, _admin: dict = Depends(require_admin)) -> FileResponse:
        path = service.restreams.refresh_frame(_station(station_id))
        return FileResponse(path, media_type="image/png", headers={"cache-control": "no-store"})

    @router.get("/queue")
    def youtube_queue(status: str = STATUS_REVIEW, station_id: str = "", limit: int = 50,
                      _admin: dict = Depends(require_admin)) -> dict[str, Any]:
        if status and status not in QUEUE_STATUSES:
            raise HTTPException(400, "Nieznany status")
        return {"items": service.store.queue(status, station_id, limit), "bans": service.store.bans()}

    @router.post("/comments/{comment_id}/approve")
    def youtube_approve(comment_id: str, admin: dict = Depends(require_admin)) -> dict[str, Any]:
        _comment(comment_id)
        if not service.store.approve(comment_id, admin.get("email", "")):
            raise HTTPException(409, "Ten komentarz został już oceniony")
        return {"ok": True, "comment": service.store.get(comment_id)}

    @router.post("/comments/{comment_id}/reject")
    def youtube_reject(comment_id: str, admin: dict = Depends(require_admin)) -> dict[str, Any]:
        _comment(comment_id)
        if not service.store.reject(comment_id, admin.get("email", "")):
            raise HTTPException(409, "Ten komentarz został już oceniony")
        return {"ok": True, "comment": service.store.get(comment_id)}

    @router.post("/comments/{comment_id}/ban")
    def youtube_ban(comment_id: str, body: BanRequest | None = None,
                    admin: dict = Depends(require_admin)) -> dict[str, Any]:
        found = _comment(comment_id)
        rejected = service.store.ban(found["author_channel_id"], author_name=found["nick"],
                                     reason=(body or BanRequest()).reason, admin=admin.get("email", ""))
        return {"ok": True, "rejected": rejected}

    @router.delete("/bans/{author_channel_id}")
    def youtube_unban(author_channel_id: str, _admin: dict = Depends(require_admin)) -> dict[str, Any]:
        if not service.store.unban(author_channel_id):
            raise HTTPException(404, "Ten autor nie jest zablokowany")
        return {"ok": True}

    return router
