"""Podcast sharing: send to one person (link or e-mail), or publish to everyone ("Udostępnione").

Rules:
- Only podcasts already on the sharer's list ("Moje podcasty") can be shared.
- A private share lands on the recipient's list as ``source = "shared"`` with the sender's name.
- Publishing to everyone goes through a filter on the PUBLIC text only (title, summary, the
  sharer's display name; never the topic, which can carry private dedications or page text):
  1. shared word list (``moderation.moderate``) -> rejected
  2. adult/sensitive stems -> waits for an admin (``review``)
  3. LLM judge -> ok: ``public``; says no: ``rejected``; no answer: ``review`` (fails closed)
  Admin can hide / show any public podcast; hidden ones vanish from the list and search.
- Listing and search are open to everyone; playing still needs Plus (/radio-api/plus/podcast/*).
- Shared and public episodes are kept on disk (PodcastService eviction skips them).
"""
from __future__ import annotations

import json
import logging
import re
import secrets
import sqlite3
import time
from typing import Any, Awaitable, Callable

from .db import Database
from .moderation import _fold, moderate

log = logging.getLogger("dosradio.podcast_sharing")

STATUS_PUBLIC = "public"
STATUS_REVIEW = "review"
STATUS_REJECTED = "rejected"
STATUS_HIDDEN = "hidden"
STATUS_PRIVATE = "private"  # link share only, not on the public list
PUBLIC_STATUSES = (STATUS_PUBLIC, STATUS_REVIEW, STATUS_REJECTED, STATUS_HIDDEN)

MAX_PROTECTED_EPISODES = 400   # disk guard: shared/public episodes kept beyond the normal cap
MAX_INBOX = 60
SEARCH_LIMIT = 50
TOKEN_PREFIX = "sp_"
_TOKEN_RE = re.compile(r"^sp_[A-Za-z0-9_-]{8,40}$")

# Folded stems that send a public podcast to the admin instead of straight to the list.
REVIEW_STEMS: tuple[str, ...] = (
    "anal", "odbyt", "seks", "sex", "erot", "porn", "nago", "naked", "orgazm", "penis", "wagin", "vagin",
    "narkot", "drug", "samobo", "suicid", "przemoc", "zabic", "zabij", "bron palna",
)

MSG_REJECTED = "Ten podcast nie może trafić do udostępnionych dla wszystkich. Możesz nadal wysłać go znajomemu."
MSG_REVIEW = "Podcast czeka na krótką akceptację. Pojawi się u wszystkich, gdy ją przejdzie."
MSG_PUBLIC = "Podcast jest udostępniony wszystkim."

LLM_PROMPT = (
    "Oceń, czy ten podcast może być publicznie widoczny na liście w radiu dla szerokiej publiczności "
    "(także młodzieży). Odrzuć treści seksualne, wulgarne, nienawistne, nawołujące do przemocy, "
    "reklamy/spam i dane osobowe. Odpowiedz wyłącznie JSON: {{\"ok\": true|false, \"reason\": \"krótko\"}}.\n\n"
    "Tytuł: {title}\nOpis: {summary}\nAutor: {author}"
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS podcast_shares (
    owner_id INTEGER NOT NULL,
    episode_id TEXT NOT NULL,
    token TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL DEFAULT 'private',
    title TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    owner_name TEXT NOT NULL DEFAULT '',
    search_text TEXT NOT NULL DEFAULT '',
    reason TEXT NOT NULL DEFAULT '',
    plays INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL,
    published_at REAL,
    PRIMARY KEY (owner_id, episode_id)
);
CREATE INDEX IF NOT EXISTS idx_podcast_shares_status ON podcast_shares(status, published_at);
CREATE TABLE IF NOT EXISTS podcast_inbox (
    recipient_id INTEGER NOT NULL,
    episode_id TEXT NOT NULL,
    from_id INTEGER NOT NULL,
    from_name TEXT NOT NULL DEFAULT '',
    token TEXT NOT NULL DEFAULT '',
    added_at REAL NOT NULL,
    PRIMARY KEY (recipient_id, episode_id)
);
"""

GenerateText = Callable[[str, str], Awaitable[str]]
LoadManifest = Callable[[str], "dict | None"]


def fold_search(text: str) -> str:
    return re.sub(r"\s+", " ", _fold(text or "")).strip()


def needs_review(text: str) -> bool:
    folded = fold_search(text)
    return any(stem in folded for stem in REVIEW_STEMS)


class PodcastSharing:
    def __init__(self, db: Database, load_manifest: LoadManifest, generate: GenerateText | None = None) -> None:
        self.db = db
        self.load_manifest = load_manifest
        self.generate = generate
        with db.connect() as conn:
            conn.executescript(SCHEMA)

    # --- helpers -------------------------------------------------------------------------
    def _row(self, owner_id: int, episode_id: str) -> dict[str, Any] | None:
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM podcast_shares WHERE owner_id = ? AND episode_id = ?",
                               (owner_id, episode_id)).fetchone()
        return dict(row) if row else None

    def by_token(self, token: str) -> dict[str, Any] | None:
        if not _TOKEN_RE.match(token or ""):
            return None
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM podcast_shares WHERE token = ?", (token,)).fetchone()
        return dict(row) if row else None

    def _ensure(self, owner_id: int, episode_id: str, owner_name: str) -> dict[str, Any]:
        """Share row for (owner, episode), created as a private link share on first use."""
        row = self._row(owner_id, episode_id)
        if row is not None:
            return row
        manifest = self.load_manifest(episode_id) or {}
        title = str(manifest.get("title") or "")[:160]
        summary = str(manifest.get("summary") or "")[:400]
        token = TOKEN_PREFIX + secrets.token_urlsafe(12)
        with self.db.connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO podcast_shares (owner_id, episode_id, token, status, title, summary, owner_name, "
                "search_text, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (owner_id, episode_id, token, STATUS_PRIVATE, title, summary, owner_name[:40],
                 fold_search(f"{title} {summary} {owner_name}"), time.time()),
            )
        return self._row(owner_id, episode_id) or {}

    @staticmethod
    def public_view(row: dict[str, Any]) -> dict[str, Any]:
        return {"id": row["episode_id"], "title": row["title"], "summary": row["summary"],
                "owner_name": row["owner_name"], "token": row["token"], "plays": int(row.get("plays") or 0),
                "published_at": row.get("published_at") or row["created_at"]}

    # --- private sharing -------------------------------------------------------------------
    def link(self, owner_id: int, episode_id: str, owner_name: str) -> dict[str, Any]:
        row = self._ensure(owner_id, episode_id, owner_name)
        return {"token": row["token"], "status": row["status"]}

    def deliver(self, recipient_id: int, episode_id: str, from_id: int, from_name: str, token: str) -> bool:
        """Put a podcast on someone's list. Own podcasts and missing episodes are skipped."""
        if recipient_id == from_id or self.load_manifest(episode_id) is None:
            return False
        with self.db.connect() as conn:
            conn.execute(
                "INSERT INTO podcast_inbox (recipient_id, episode_id, from_id, from_name, token, added_at) "
                "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(recipient_id, episode_id) DO UPDATE SET "
                "added_at = excluded.added_at, from_name = excluded.from_name, token = excluded.token",
                (recipient_id, episode_id, from_id, from_name[:40], token, time.time()),
            )
            conn.execute(
                "DELETE FROM podcast_inbox WHERE recipient_id = ? AND episode_id NOT IN ("
                "SELECT episode_id FROM podcast_inbox WHERE recipient_id = ? ORDER BY added_at DESC LIMIT ?)",
                (recipient_id, recipient_id, MAX_INBOX),
            )
        return True

    def claim(self, token: str, recipient_id: int) -> dict[str, Any] | None:
        row = self.by_token(token)
        if row is None or row["status"] == STATUS_HIDDEN:
            return None
        self.deliver(recipient_id, row["episode_id"], int(row["owner_id"]), row["owner_name"], row["token"])
        return row

    def inbox(self, recipient_id: int) -> list[dict[str, Any]]:
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT episode_id, from_name, token, added_at FROM podcast_inbox WHERE recipient_id = ? "
                "ORDER BY added_at DESC LIMIT ?",
                (recipient_id, MAX_INBOX),
            ).fetchall()
        return [dict(r) for r in rows]

    def remove_from_inbox(self, recipient_id: int, episode_id: str) -> None:
        with self.db.connect() as conn:
            conn.execute("DELETE FROM podcast_inbox WHERE recipient_id = ? AND episode_id = ?", (recipient_id, episode_id))

    def owner_states(self, owner_id: int) -> dict[str, dict[str, Any]]:
        with self.db.connect() as conn:
            rows = conn.execute("SELECT episode_id, token, status FROM podcast_shares WHERE owner_id = ?",
                                (owner_id,)).fetchall()
        return {r["episode_id"]: {"token": r["token"], "status": r["status"]} for r in rows}

    # --- public list -------------------------------------------------------------------------
    async def _judge(self, title: str, summary: str, author: str) -> tuple[str, str]:
        """(status, reason) for the public text. Fails closed to review when no LLM answers."""
        if self.generate is None:
            return STATUS_REVIEW, "brak sędziego LLM"
        try:
            reply = await self.generate(LLM_PROMPT.format(title=title, summary=summary, author=author), "moderation")
            match = re.search(r"\{.*?\}", reply or "", re.DOTALL)
            data = json.loads(match.group(0)) if match else None
        except Exception as error:  # quota, network, bad JSON
            log.warning("podcast public judge failed: %s: %s", type(error).__name__, error)
            return STATUS_REVIEW, "sędzia LLM niedostępny"
        if not isinstance(data, dict) or "ok" not in data:
            return STATUS_REVIEW, "niejasna odpowiedź sędziego"
        if bool(data.get("ok")):
            return STATUS_PUBLIC, ""
        return STATUS_REJECTED, str(data.get("reason") or "sędzia LLM")[:160]

    async def publish(self, owner_id: int, episode_id: str, owner_name: str) -> dict[str, Any]:
        row = self._ensure(owner_id, episode_id, owner_name)
        if row["status"] == STATUS_HIDDEN:
            return {"status": STATUS_HIDDEN, "message": MSG_REJECTED, "token": row["token"]}
        name = owner_name.strip()[:40] or row["owner_name"]
        public_text = f"{row['title']}\n{row['summary']}\n{name}"
        verdict = moderate(public_text, max_len=700)
        if not verdict.ok:
            status, reason = STATUS_REJECTED, verdict.reason or "filtr słów"
        elif needs_review(public_text):
            status, reason = STATUS_REVIEW, "temat wrażliwy"
        else:
            status, reason = await self._judge(row["title"], row["summary"], name)
        with self.db.connect() as conn:
            conn.execute(
                "UPDATE podcast_shares SET status = ?, reason = ?, owner_name = ?, search_text = ?, "
                "published_at = COALESCE(published_at, ?) WHERE owner_id = ? AND episode_id = ?",
                (status, reason, name, fold_search(f"{row['title']} {row['summary']} {name}"), time.time(),
                 owner_id, episode_id),
            )
        message = {STATUS_PUBLIC: MSG_PUBLIC, STATUS_REVIEW: MSG_REVIEW}.get(status, MSG_REJECTED)
        return {"status": status, "message": message, "token": row["token"]}

    def unpublish(self, owner_id: int, episode_id: str) -> bool:
        with self.db.connect() as conn:
            cur = conn.execute(
                "UPDATE podcast_shares SET status = ? WHERE owner_id = ? AND episode_id = ? AND status != ?",
                (STATUS_PRIVATE, owner_id, episode_id, STATUS_HIDDEN),
            )
        return cur.rowcount > 0

    def search(self, query: str = "", limit: int = SEARCH_LIMIT) -> list[dict[str, Any]]:
        """Public podcasts, newest first; ``query`` matches every word in title/summary/author."""
        words = [w for w in fold_search(query).split(" ") if w][:6]
        sql = "SELECT * FROM podcast_shares WHERE status = ?"
        args: list[Any] = [STATUS_PUBLIC]
        for word in words:
            sql += " AND search_text LIKE ? ESCAPE '\\'"
            args.append("%" + word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%")
        sql += " ORDER BY published_at DESC LIMIT ?"
        args.append(max(1, min(limit, SEARCH_LIMIT)))
        with self.db.connect() as conn:
            rows = [dict(r) for r in conn.execute(sql, args).fetchall()]
        seen: set[str] = set()
        out = []
        for row in rows:  # the same episode published by two people shows once
            if row["episode_id"] in seen or self.load_manifest(row["episode_id"]) is None:
                continue
            seen.add(row["episode_id"])
            out.append(self.public_view(row))
        return out

    def count_play(self, token: str) -> None:
        with self.db.connect() as conn:
            conn.execute("UPDATE podcast_shares SET plays = plays + 1 WHERE token = ?", (token,))

    # --- admin ---------------------------------------------------------------------------------
    def admin_list(self, status: str = "") -> list[dict[str, Any]]:
        sql = "SELECT * FROM podcast_shares WHERE status IN (?, ?, ?, ?)"
        args: list[Any] = list(PUBLIC_STATUSES)
        if status in PUBLIC_STATUSES:
            sql, args = "SELECT * FROM podcast_shares WHERE status = ?", [status]
        with self.db.connect() as conn:
            rows = conn.execute(sql + " ORDER BY COALESCE(published_at, created_at) DESC LIMIT 200", args).fetchall()
        return [{**self.public_view(dict(r)), "owner_id": r["owner_id"], "status": r["status"], "reason": r["reason"]}
                for r in rows]

    def admin_set(self, token: str, status: str, reason: str = "") -> bool:
        if status not in (STATUS_PUBLIC, STATUS_HIDDEN):
            raise ValueError(status)
        with self.db.connect() as conn:
            cur = conn.execute("UPDATE podcast_shares SET status = ?, reason = ?, published_at = COALESCE(published_at, ?) "
                               "WHERE token = ?", (status, reason[:160], time.time(), token))
        return cur.rowcount > 0

    # --- disk guard ----------------------------------------------------------------------------
    def protected_ids(self) -> set[str]:
        """Episodes someone else can still open: shared links, public list, inboxes."""
        try:
            with self.db.connect() as conn:
                rows = conn.execute(
                    "SELECT episode_id FROM (SELECT episode_id, created_at AS t FROM podcast_shares "
                    "UNION ALL SELECT episode_id, added_at AS t FROM podcast_inbox) "
                    "GROUP BY episode_id ORDER BY MAX(t) DESC LIMIT ?",
                    (MAX_PROTECTED_EPISODES,),
                ).fetchall()
        except sqlite3.OperationalError:
            return set()
        return {r["episode_id"] for r in rows}
