"""Bedtime story generator ("Bajka na dobranoc") for the kids stations.

POST /radio-api/kids/story takes optional hero / place / theme / child_name (each at most 40
characters, moderated and sanitized), a length of 3, 5 or 8 minutes and a lullaby flag.
Gemini writes a gentle Polish bedtime story for ages 3-8, the existing TTS chain narrates it in
the calm voice of the kids host, and the result is stored like a podcast: a manifest plus one
WAV part per paragraph under <data>/kids_stories/<story_id>/. The player plays the parts over
the "Usypianki" music bed through the same voice-bed path as Plus podcasts.

Stories are cached by their normalized parameters, so a replay is free. Quota: 1 new story a
day for free listeners, 5 for Plus (the 6 h trial counts as Plus), stored in the podcast quota
table under the `kids:` key prefix. The child's name is never logged and never stored in the
manifest metadata (it only appears inside the story text).
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import shutil
import time
import unicodedata
from pathlib import Path
from typing import Any, Awaitable, Callable, Literal, Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from .auth import AccessService, client_ip
from .custom_radios import resolve_actor_key
from .db import Database
from .kids import LULLABY_STATION_ID
from .kids_hosts import KIDS_STYLE, KIDS_VOICE
from .moderation import _fold, moderate
from .podcast_quota import PodcastQuota

log = logging.getLogger("dosradio.kids_story")

FIELD_MAX = 40
LENGTHS = (3, 5, 8)
WORDS_PER_MINUTE = 95  # slow, calm bedtime narration
FREE_DAILY_STORIES = 1
PLUS_DAILY_STORIES = 5
KEY_PREFIX = "kids:"
MANIFEST_VERSION = 1
MAX_STORIES_KEPT = 200
MIN_PARAGRAPHS = 3
NARRATOR = "Zosia"

LIMIT_FREE = "Dziś była już darmowa bajka. Kolejna jutro albo z AmbiRadio Plus (5 bajek dziennie)."
LIMIT_PLUS = "Na dziś to już 5 bajek. Kolejne jutro."
REJECT_KIDS = "Wybierz inny, łagodniejszy pomysł na bajkę."
REJECT_NAME = "Imię może mieć tylko litery, spację i myślnik."

# Ideas that do not belong in a bedtime story for small children (matched on folded text).
# Stems match the start of a word; the short words only match whole words ("wino" must not catch "winogrona").
KIDS_BLOCKED_STEMS: tuple[str, ...] = (
    "krew", "krwaw", "zabij", "zabic", "zabil", "zabojc", "morder", "smierc", "umier", "zwlok", "pistolet", "karabin",
    "wojn", "straszn", "horror", "upior", "zombie", "demon", "diabel", "pieklo", "seks", "porn", "narkot", "alkohol",
    "wodk", "papieros", "blood", "killer", "weapon",
)
KIDS_BLOCKED_WORDS: frozenset[str] = frozenset({
    "bron", "broni", "bronia", "noz", "noza", "nozem", "bomba", "bomby", "bombe", "trup", "trupy", "piwo", "piwa",
    "wino", "sex", "kill", "gun", "guns", "war", "death", "dead",
})
_NAME_RE = re.compile(r"^[^\W\d_]+(?:[ -][^\W\d_]+)*$")
_STORY_ID_RE = re.compile(r"^k-[a-f0-9]{16}$")
_PART_RE = re.compile(r"^v\d{2}\.wav$")

SAFETY_RULES = (
    "Zasady bezpieczeństwa (obowiązkowe): bajka dla dzieci w wieku 3-8 lat. Ciepła, łagodna i kojąca. "
    "Bez przemocy, walki, broni, krwi, strachu, potworów, które straszą, zagrożenia, śmierci, chorób, kar i krzyku. "
    "Bez treści dla dorosłych, polityki, reklam, marek, zakupów, pieniędzy, linków i pytań o dane osobowe. "
    "Żadne zwierzę ani postać nie cierpi. Ewentualny kłopot jest malutki i rozwiązuje się życzliwością. "
    "Zakończenie jest spokojne: tempo zwalnia, zdania stają się krótsze i cichsze, bohater zasypia bezpiecznie, "
    "a bajka łagodnie zaprasza dziecko do snu."
)


class KidsStoryRequest(BaseModel):
    hero: Optional[str] = Field(None, max_length=FIELD_MAX)
    place: Optional[str] = Field(None, max_length=FIELD_MAX)
    theme: Optional[str] = Field(None, max_length=FIELD_MAX)
    child_name: Optional[str] = Field(None, max_length=FIELD_MAX)
    minutes: Literal[3, 5, 8] = 5
    lullaby: bool = False


def _kids_blocked(text: str) -> bool:
    words = re.findall(r"[a-z]+", _fold(text))
    return any(word in KIDS_BLOCKED_WORDS or word.startswith(KIDS_BLOCKED_STEMS) for word in words)


def sanitize_field(raw: Optional[str], *, name: bool = False) -> str:
    """Moderated, single-line value ('' when empty). Raises ValueError with a friendly message."""
    if raw is None or not raw.strip():
        return ""
    result = moderate(re.sub(r"<[^>]*>", " ", raw), max_len=FIELD_MAX, allow_empty=True)  # tags go whole
    if not result.ok:
        raise ValueError(result.message)
    text = re.sub(r"\s+", " ", result.text).strip(" .,;:!?-")
    if not text:
        return ""
    if name:
        if not _NAME_RE.match(text):
            raise ValueError(REJECT_NAME)
        return " ".join(part[:1].upper() + part[1:] for part in text.split(" "))
    if _kids_blocked(text):
        raise ValueError(REJECT_KIDS)
    return text


def normalize_key(value: str) -> str:
    return re.sub(r"\s+", " ", _fold(value)).strip()


def story_id_for(hero: str, place: str, theme: str, child_name: str, minutes: int, lullaby: bool) -> str:
    raw = "|".join([normalize_key(hero), normalize_key(place), normalize_key(theme), normalize_key(child_name),
                    str(minutes), "1" if lullaby else "0"])
    return "k-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def build_story_prompt(hero: str, place: str, theme: str, child_name: str, minutes: int, lullaby: bool) -> str:
    words = minutes * WORDS_PER_MINUTE
    paragraphs = max(MIN_PARAGRAPHS + 1, min(12, round(words / 75)))
    lines = [
        "Napisz po polsku bajkę na dobranoc do przeczytania na głos spokojnym, ciepłym głosem w radiu AmbiRadio.",
        f"Bohater: {hero}." if hero else "Bohatera wybierz sam: miłe, łagodne zwierzątko albo przyjazna postać.",
        f"Miejsce: {place}." if place else "Miejsce wybierz sam: spokojne i przytulne.",
        f"Temat bajki: {theme}." if theme else "Temat wybierz sam, na przykład przyjaźń, dobroć albo spokojny sen.",
    ]
    if child_name:
        lines.append(
            f"Dziecko, które słucha, ma na imię {child_name}. Użyj tego imienia naturalnie, dwa lub trzy razy, "
            "na przykład jako przyjaciela bohatera albo w ciepłym zwrocie na początku i na końcu."
        )
    lines += [
        f"Długość: około {words} słów (około {minutes} minut czytania), {paragraphs} akapitów.",
        SAFETY_RULES,
        "Język prosty, obrazowy, krótkie zdania, dużo ciepła, delikatne powtórzenia jak w kołysance.",
        "Bez emoji, bez markdownu, bez nagłówków, bez didaskaliów, bez cudzysłowów wokół całego tekstu.",
    ]
    if lullaby:
        lines.append("Po bajce zagra cicha usypianka: ostatnie zdanie niech życzy dobrej nocy i zostawia ciszę na muzykę.")
    lines.append('Zwróć WYŁĄCZNIE JSON: {"title":"krótki tytuł","paragraphs":["akapit 1","akapit 2","..."]}')
    return "\n".join(lines)


def _clean_paragraph(text: str) -> str:
    text = unicodedata.normalize("NFC", str(text or ""))
    text = re.sub(r"[\U0001F000-\U0001FAFF☀-➿]", "", text)
    text = re.sub(r"https?://\S+|www\.\S+", "", text)
    text = re.sub(r"[*#_<>\[\]{}]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def parse_story(reply: str) -> tuple[str, list[str]]:
    start, end = reply.find("{"), reply.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("story reply has no JSON object")
    parsed = json.loads(reply[start:end + 1])
    title = _clean_paragraph(parsed.get("title") or "")[:80] or "Bajka na dobranoc"
    paragraphs = [p for p in (_clean_paragraph(x) for x in parsed.get("paragraphs", []) if isinstance(x, str)) if len(p) >= 20]
    if len(paragraphs) < MIN_PARAGRAPHS:
        raise ValueError(f"story unusable: {len(paragraphs)} paragraphs")
    return title, paragraphs


ChatFn = Callable[[str], Awaitable[str]]
SpeakFn = Callable[[str, str, str], Awaitable[bytes]]


class KidsStoryService:
    """Cache + generation. `client` needs `chat(prompt)` and `speak(text, voice, style)`."""

    def __init__(self, client: Any, stories_dir: Path) -> None:
        self.client = client
        self.dir = stories_dir
        self.dir.mkdir(parents=True, exist_ok=True)
        self._locks: dict[str, asyncio.Lock] = {}

    def _dir_for(self, story_id: str) -> Path:
        if not _STORY_ID_RE.match(story_id):
            raise FileNotFoundError(story_id)
        return self.dir / story_id

    def load_manifest(self, story_id: str) -> dict | None:
        try:
            path = self._dir_for(story_id) / "manifest.json"
        except FileNotFoundError:
            return None
        if not path.exists():
            return None
        try:
            manifest = json.loads(path.read_text())
        except Exception:
            return None
        return manifest if manifest.get("version") == MANIFEST_VERSION else None

    def part_path(self, story_id: str, file_name: str) -> Path:
        if not _PART_RE.match(file_name):
            raise FileNotFoundError(file_name)
        path = self._dir_for(story_id) / file_name
        if not path.exists():
            raise FileNotFoundError(file_name)
        return path

    async def story(self, story_id: str, hero: str, place: str, theme: str, child_name: str,
                    minutes: int, lullaby: bool) -> dict:
        lock = self._locks.setdefault(story_id, asyncio.Lock())
        async with lock:  # one generation per parameter set; a second click waits and gets the cache
            cached = self.load_manifest(story_id)
            if cached is not None:
                return cached
            workdir = self._dir_for(story_id)
            if workdir.exists():
                shutil.rmtree(workdir, ignore_errors=True)
            workdir.mkdir(parents=True)
            try:
                manifest = await self._generate(story_id, hero, place, theme, child_name, minutes, lullaby, workdir)
            except Exception:
                shutil.rmtree(workdir, ignore_errors=True)
                raise
            self._evict_old()
            return manifest

    async def _generate(self, story_id: str, hero: str, place: str, theme: str, child_name: str,
                        minutes: int, lullaby: bool, workdir: Path) -> dict:
        reply = await self.client.chat(build_story_prompt(hero, place, theme, child_name, minutes, lullaby))
        title, paragraphs = parse_story(reply)
        texts = [f"{title}.", *paragraphs]
        parts: list[dict] = []
        for index, text in enumerate(texts):
            file_name = f"v{index:02d}.wav"
            try:
                audio = await self.client.speak(text, KIDS_VOICE, KIDS_STYLE)
            except Exception as error:
                log.warning("kids story %s: tts part %d failed: %s", story_id, index, type(error).__name__)
                continue
            (workdir / file_name).write_bytes(audio)
            parts.append({
                "kind": "voice",
                "section": "title" if index == 0 else ("outro" if index == len(texts) - 1 else "story"),
                "speaker": NARRATOR,
                "text": text,
                "file": file_name,
                "url": f"/radio-api/kids/story/{story_id}/{file_name}",
            })
        if sum(1 for part in parts if part["section"] != "title") < 1:
            raise RuntimeError("kids story produced no voice parts")
        manifest = {
            "id": story_id,
            "version": MANIFEST_VERSION,
            "kind": "kids_story",
            "title": title,
            "summary": paragraphs[0][:200],
            "station": LULLABY_STATION_ID,
            "minutes": minutes,
            "lullaby": lullaby,
            "personalized": bool(child_name),
            "created_at": time.time(),
            "hosts": [NARRATOR],
            "parts": parts,
        }
        tmp = workdir / "manifest.json.tmp"
        tmp.write_text(json.dumps(manifest, ensure_ascii=False))
        tmp.replace(workdir / "manifest.json")
        log.info("kids story %s generated: %d parts, %d min", story_id, len(parts), minutes)  # no child name here
        return manifest

    def _evict_old(self) -> None:
        stories = sorted((p for p in self.dir.iterdir() if p.is_dir()), key=lambda p: p.stat().st_mtime, reverse=True)
        for old in stories[MAX_STORIES_KEPT:]:
            shutil.rmtree(old, ignore_errors=True)


class KidsStoryQuota:
    """Daily story allowance on top of the podcast quota table, under the `kids:` key prefix."""

    def __init__(self, quota: PodcastQuota) -> None:
        self.quota = quota

    @staticmethod
    def limit_for(plus: bool) -> int:
        return PLUS_DAILY_STORIES if plus else FREE_DAILY_STORIES

    @staticmethod
    def key(actor_key: str) -> str:
        return KEY_PREFIX + actor_key

    def status(self, actor_key: str, plus: bool) -> dict:
        limit = self.limit_for(plus)
        used = self.quota.used_today(self.key(actor_key))
        return {"limit": limit, "used": used, "remaining": max(0, limit - used), "plus": plus,
                "reset_at": self.quota.reset_at()}

    def reserve(self, actor_key: str, plus: bool) -> int | None:
        return self.quota.reserve_counted(self.key(actor_key), self.limit_for(plus))

    def release(self, reservation: int | None) -> None:
        self.quota.release(reservation)

    def limit_response(self, plus: bool) -> JSONResponse:
        return JSONResponse(status_code=429, content={"detail": LIMIT_PLUS if plus else LIMIT_FREE,
                                                      "reset_at": self.quota.reset_at()})


def build_kids_router(*, access: AccessService, db: Database, service: KidsStoryService,
                      quota: PodcastQuota, require_access: Callable[[Request], None]) -> APIRouter:
    router = APIRouter(prefix="/radio-api/kids", tags=["kids"])
    kids_quota = KidsStoryQuota(quota)

    def _caller(request: Request) -> tuple[str, bool]:
        require_access(request)  # 402 when the trial is over and there is no account
        ip = client_ip({k.lower(): v for k, v in request.headers.items()},
                       request.client.host if request.client else None)
        plus = bool(access.resolve(request.cookies, ip).plus)  # the 6 h trial counts as Plus
        return resolve_actor_key(request, access, db), plus

    @router.get("/quota")
    def story_quota(request: Request) -> dict:
        actor, plus = _caller(request)
        return kids_quota.status(actor, plus)

    @router.post("/story")
    async def create_story(body: KidsStoryRequest, request: Request) -> Any:
        actor, plus = _caller(request)
        try:
            hero = sanitize_field(body.hero)
            place = sanitize_field(body.place)
            theme = sanitize_field(body.theme)
            child_name = sanitize_field(body.child_name, name=True)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        story_id = story_id_for(hero, place, theme, child_name, body.minutes, body.lullaby)
        reservation = 0  # replaying a cached story is free
        if service.load_manifest(story_id) is None:
            reservation = kids_quota.reserve(actor, plus)
            if reservation is None:
                return kids_quota.limit_response(plus)
        try:
            manifest = await service.story(story_id, hero, place, theme, child_name, body.minutes, body.lullaby)
        except Exception as error:
            kids_quota.release(reservation)  # a failed run does not use up the day
            log.warning("kids story generation failed: %s", type(error).__name__)
            raise HTTPException(502, "Nie udało się napisać bajki. Spróbuj ponownie za chwilę.") from error
        return {**manifest, "quota": kids_quota.status(actor, plus)}

    @router.get("/story/{story_id}")
    def get_story(story_id: str, request: Request) -> dict:
        require_access(request)
        manifest = service.load_manifest(story_id)
        if manifest is None:
            raise HTTPException(404, "Nie ma takiej bajki.")
        return manifest

    @router.get("/story/{story_id}/{file_name}")
    def story_part(story_id: str, file_name: str, request: Request) -> FileResponse:
        require_access(request)
        try:
            path = service.part_path(story_id, file_name)
        except FileNotFoundError:
            raise HTTPException(404, "Nie ma takiego fragmentu.")
        return FileResponse(path, media_type="audio/wav", headers={"cache-control": "private, max-age=86400"})

    return router
