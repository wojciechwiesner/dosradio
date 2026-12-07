"""Radio stacja relacyjna: opowiada na żywo nad czym pracujemy i jakie kroki kolejne.

LLM dostarcza wyłącznie ustrukturyzowaną propozycję (co robimy, kroki, blokery) — nie
modyfikuje żadnego stanu ani nie wykonuje operacji arytmetycznych (zgodnie z MLOps
validation cascade z global.md). TTS renderuje relację do WAV i emituje jako segmento
stacji radiowej.
"""
from __future__ import annotations

import hashlib
import json
import re
import secrets
import time
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from .auth import AccessService, client_ip
from .config import public_base_url
from .db import Database
from .moderation import moderate_many

SCHEMA = """
CREATE TABLE IF NOT EXISTS radio_projects (
    slug TEXT PRIMARY KEY,
    owner_key TEXT NOT NULL,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    current_project TEXT NOT NULL DEFAULT '',
    current_task TEXT NOT NULL DEFAULT '',
    next_steps TEXT NOT NULL DEFAULT '',
    blockers TEXT NOT NULL DEFAULT '',
    tts_audio_path TEXT NOT NULL DEFAULT '',
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_radio_projects_updated ON radio_projects(updated_at DESC);
"""

DEFAULT_STATION = {
    "slug": "projekty",
    "name": "Radio Projekty",
    "description": "Na żywo z tego, nad czym pracujemy — co zrobiliśmy i co będzie dalej.",
    "current_project": "",
    "current_task": "",
    "next_steps": "",
    "blockers": "",
    "host": "Kuba",
    "bpm": 90,
    "density": 0.45,
    "brightness": 0.4,
}


def _slugify(text: str) -> str:
    slug = "".join(c if c.isalnum() else "-" for c in text.lower()).strip("-")
    return slug or "projekty"


def _slug_unique(service: "RadioProjectService", slug: str) -> str:
    candidate = slug
    i = 2
    while service.get(slug=candidate) is not None:
        candidate = f"{slug}-{i}"
        i += 1
    return candidate


def resolve_actor_key(request: Request, access: AccessService | None = None, db: Database | None = None) -> str:
    ip = client_ip({k.lower(): v for k, v in request.headers.items()}, request.client.host if request.client else None)
    if access is not None and db is not None:
        current = access.resolve(request.cookies, ip)
        if current.registered and current.email:
            u = db.find_user_by_email(current.email)
            if u is not None and u["id"] is not None:
                return f"u:{u['id']}"
    cid = re.sub(r"[^a-zA-Z0-9_-]", "", (request.headers.get("x-client-id") or ""))[:64]
    if cid:
        return f"c:{cid}"
    return "ip:" + hashlib.sha256(ip.encode()).hexdigest()[:16]


class RadioProjectService:
    def __init__(self, db: Database) -> None:
        self.db = db
        self._init_db()

    def _init_db(self) -> None:
        with self.db.connect() as conn:
            conn.executescript(SCHEMA)

    def get(self, slug: str | None = None) -> dict[str, Any] | None:
        if slug is None:
            slug = DEFAULT_STATION["slug"]
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM radio_projects WHERE slug = ?", (slug,)).fetchone()
        return dict(row) if row else None

    def create_or_update(self, owner_key: str, data: dict[str, Any]) -> dict[str, Any]:
        existing = self.get(data.get("slug") or DEFAULT_STATION["slug"])
        now = time.time()
        if existing is None:
            slug = _slug_unique(self, data.get("slug") or DEFAULT_STATION["slug"])
            with self.db.connect() as conn:
                conn.execute(
                    """INSERT INTO radio_projects
                       (slug, owner_key, name, description, current_project, current_task,
                        next_steps, blockers, tts_audio_path, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (slug, owner_key,
                     data.get("name", DEFAULT_STATION["name"])[:80],
                     data.get("description", DEFAULT_STATION["description"])[:600],
                     data.get("current_project", "")[:200],
                     data.get("current_task", "")[:200],
                     data.get("next_steps", "")[:400],
                     data.get("blockers", "")[:200],
                     "",
                     now),
                )
            return self.get(slug)
        with self.db.connect() as conn:
            conn.execute(
                """UPDATE radio_projects SET
                       name = ?, description = ?, current_project = ?, current_task = ?,
                       next_steps = ?, blockers = ?, updated_at = ?
                     WHERE slug = ?""",
                (data.get("name", existing["name"])[:80],
                 data.get("description", existing["description"])[:600],
                 data.get("current_project", existing["current_project"])[:200],
                 data.get("current_task", existing["current_task"])[:200],
                 data.get("next_steps", existing["next_steps"])[:400],
                 data.get("blockers", existing["blockers"])[:200],
                 now,
                 existing["slug"]),
            )
        return self.get(existing["slug"])

    def set_tts_audio(self, slug: str, path: str) -> None:
        with self.db.connect() as conn:
            conn.execute("UPDATE radio_projects SET tts_audio_path = ?, updated_at = ? WHERE slug = ?",
                         (path, time.time(), slug))


class RadioProjectCreate(BaseModel):
    slug: str | None = None
    name: str | None = None
    description: str | None = None
    current_project: str | None = None
    current_task: str | None = None
    next_steps: str | None = None
    blockers: str | None = None


class RadioProjectLog(BaseModel):
    current_task: str | None = None
    next_steps: str | None = None
    blockers: str | None = None


def build_radio_projects_router(service: RadioProjectService, access: AccessService | None = None, speak=None, audio_dir: Path | None = None) -> APIRouter:
    router = APIRouter()
    _audio_dir = audio_dir or (Path.home() / ".local" / "share" / "dosradio" / "audio" / "projects")

    @router.get("/radio-api/projects/station")
    async def get_station(request: Request) -> dict[str, Any]:
        station = service.get()
        if station is None:
            return DEFAULT_STATION | {"slug": DEFAULT_STATION["slug"]}
        return station

    @router.post("/radio-api/projects/station")
    async def set_station(body: RadioProjectCreate, request: Request) -> dict[str, Any]:
        owner = resolve_actor_key(request, access)
        data = {k: v for k, v in body.model_dump().items() if v is not None}
        station = service.create_or_update(owner, data)
        return {"station": station}

    @router.post("/radio-api/projects/log")
    async def log_entry(body: RadioProjectLog, request: Request) -> dict[str, Any]:
        owner = resolve_actor_key(request, access)
        station = service.get()
        if station is None:
            station = service.create_or_update(owner, DEFAULT_STATION)
        station = service.create_or_update(owner, {
            "slug": station["slug"],
            "current_task": body.current_task or station["current_task"],
            "next_steps": body.next_steps or station["next_steps"],
            "blockers": body.blockers or station["blockers"],
        })
        return {"station": station, "logged_at": time.time()}

    @router.get("/radio-api/projects/tts.wav")
    async def tts_audio(request: Request) -> Response:
        if speak is None:
            raise HTTPException(503, "TTS nie jest skonfigurowany")
        station = service.get()
        if station is None:
            raise HTTPException(404, "Brak stacji relacyjnej")
        text_parts = []
        if station.get("current_project"):
            text_parts.append(f"Projekt: {station['current_project']}")
        if station.get("current_task"):
            text_parts.append(f"Aktualnie: {station['current_task']}")
        if station.get("next_steps"):
            text_parts.append(f"Kolejne kroki: {station['next_steps']}")
        if station.get("blockers"):
            text_parts.append(f"Blokery: {station['blockers']}")
        if not text_parts:
            text_parts.append("Brak relacji z prac. Dodaj wpis przez endpoint /radio-api/projects/log.")
        text = ". ".join(text_parts) + "."
        audio = await speak(text, station.get("host", "Kuba"), "neutral")
        slug_hash = hashlib.sha256(text.encode()).hexdigest()[:12]
        out_dir = _audio_dir
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"{slug_hash}.wav"
        out_path.write_bytes(audio)
        service.set_tts_audio(station["slug"], str(out_path))
        return Response(content=audio, media_type="audio/wav")

    return router
