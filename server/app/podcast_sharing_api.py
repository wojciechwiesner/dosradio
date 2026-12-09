"""HTTP routes for podcast sharing (see podcast_sharing.py for the rules).

    POST   /radio-api/plus/podcast/{id}/share     {email?} -> link token (+ delivered to that account)
    POST   /radio-api/plus/podcast/{id}/publish   -> filter verdict (public | review | rejected)
    DELETE /radio-api/plus/podcast/{id}/publish   -> back to private
    DELETE /radio-api/plus/podcasts/shared/{id}   -> remove a podcast someone sent me
    GET    /radio-api/podcasts/shared?q=          -> public list + search (open to everyone)
    GET    /radio-api/podcasts/shared/{token}     -> one shared podcast (title, author; no audio)
    POST   /radio-api/podcasts/shared/{token}/claim -> add it to my list (signed-in account)
    GET    /radio-api/admin/podcasts?status=      -> moderation list
    POST   /radio-api/admin/podcasts/{token}      {status: public|hidden}
Audio itself stays behind Plus at /radio-api/plus/podcast/{id}/*.
"""
from __future__ import annotations

from typing import Any, Callable

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .auth import AccessService, client_ip
from .db import Database
from .podcast import PodcastService
from .podcast_sharing import PodcastSharing

LOGIN_MESSAGE = "Zaloguj się, żeby udostępniać podcasty i zapisywać udostępnione na swojej liście."
NOT_YOURS = "Udostępnić możesz tylko podcast ze swojej listy."
SHARE_PATH = "/?podcast="


class ShareBody(BaseModel):
    email: str = Field(default="", max_length=200)
    display_name: str = Field(default="", max_length=40)


class PublishBody(BaseModel):
    display_name: str = Field(default="", max_length=40)


class AdminPodcastBody(BaseModel):
    status: str = Field(pattern="^(public|hidden)$")
    reason: str = Field(default="", max_length=160)


def build_podcast_sharing_router(access: AccessService, db: Database, podcasts: PodcastService,
                                 sharing: PodcastSharing, require_admin: Callable[..., Any],
                                 owns_episode: Callable[[int, str], bool]) -> APIRouter:
    router = APIRouter()

    def account(request: Request) -> tuple[int, str]:
        """(user id, display name) of a signed-in account; Plus is not needed to share or save."""
        ip = client_ip({k.lower(): v for k, v in request.headers.items()},
                       request.client.host if request.client else None)
        current = access.resolve(request.cookies, ip)
        if current.registered and current.email:
            user = db.find_user_by_email(current.email)
            if user is not None:
                return int(user["id"]), current.email.split("@")[0][:40]
        raise HTTPException(401, LOGIN_MESSAGE)

    def own(user_id: int, episode_id: str) -> None:
        if podcasts.load_manifest(episode_id) is None or not owns_episode(user_id, episode_id):
            raise HTTPException(404, NOT_YOURS)

    def name_of(explicit: str, fallback: str) -> str:
        return (explicit or "").strip()[:40] or fallback

    @router.post("/radio-api/plus/podcast/{episode_id}/share")
    def share(episode_id: str, body: ShareBody, request: Request) -> dict[str, Any]:
        user_id, fallback = account(request)
        own(user_id, episode_id)
        name = name_of(body.display_name, fallback)
        link = sharing.link(user_id, episode_id, name)
        delivered = False
        email = body.email.strip().lower()
        if email:
            target = db.find_user_by_email(email)
            if target is not None:
                delivered = sharing.deliver(int(target["id"]), episode_id, user_id, name, link["token"])
        return {"token": link["token"], "share_path": f"{SHARE_PATH}{link['token']}", "delivered": delivered,
                "status": link["status"]}

    @router.post("/radio-api/plus/podcast/{episode_id}/publish")
    async def publish(episode_id: str, request: Request, body: PublishBody | None = None) -> dict[str, Any]:
        user_id, fallback = account(request)
        own(user_id, episode_id)
        result = await sharing.publish(user_id, episode_id, name_of(body.display_name if body else "", fallback))
        return {**result, "share_path": f"{SHARE_PATH}{result['token']}"}

    @router.delete("/radio-api/plus/podcast/{episode_id}/publish")
    def unpublish(episode_id: str, request: Request) -> dict[str, Any]:
        user_id, _ = account(request)
        return {"ok": sharing.unpublish(user_id, episode_id)}

    @router.delete("/radio-api/plus/podcasts/shared/{episode_id}")
    def remove_received(episode_id: str, request: Request) -> dict[str, Any]:
        user_id, _ = account(request)
        sharing.remove_from_inbox(user_id, episode_id)
        return {"ok": True}

    @router.get("/radio-api/podcasts/shared")
    def shared_list(q: str = "", limit: int = 30) -> dict[str, Any]:
        return {"podcasts": sharing.search(q[:80], limit), "query": q[:80]}

    @router.get("/radio-api/podcasts/shared/{token}")
    def shared_one(token: str) -> dict[str, Any]:
        row = sharing.by_token(token)
        if row is None or row["status"] == "hidden" or podcasts.load_manifest(row["episode_id"]) is None:
            raise HTTPException(404, "Nie ma takiego podcastu.")
        return {"podcast": sharing.public_view(row)}

    @router.post("/radio-api/podcasts/shared/{token}/claim")
    def claim(token: str, request: Request) -> dict[str, Any]:
        user_id, _ = account(request)
        row = sharing.claim(token, user_id)
        if row is None:
            raise HTTPException(404, "Nie ma takiego podcastu.")
        sharing.count_play(token)
        return {"podcast": sharing.public_view(row), "own": int(row["owner_id"]) == user_id}

    @router.get("/radio-api/admin/podcasts")
    def admin_list(status: str = "", _: dict[str, Any] = Depends(require_admin)) -> dict[str, Any]:
        return {"podcasts": sharing.admin_list(status)}

    @router.post("/radio-api/admin/podcasts/{token}")
    def admin_set(token: str, body: AdminPodcastBody, _: dict[str, Any] = Depends(require_admin)) -> dict[str, Any]:
        if not sharing.admin_set(token, body.status, body.reason):
            raise HTTPException(404, "Nie ma takiego podcastu.")
        return {"ok": True, "status": body.status}

    return router
