"""YouTube chat messages inside the listener comment pipeline (``listener_comments``).

Each chat message becomes a ``listener_comments`` row with ``source='youtube'``:
- passed the filter      -> status ``review``     (admin queue, never aired, never shown)
- rejected by the filter -> status ``yt_blocked`` (kept for audit with the reason)
- admin approved         -> status ``pending``    (the normal host-break flow may read it)
- admin rejected         -> status ``rejected``

YouTube-only data (message id, author channel, reply state) lives in ``youtube_comment_meta``,
bans in ``youtube_bans``.
"""
from __future__ import annotations

import time
from typing import Any, Callable

from .comments import ANON_NICK, MAX_NICK, MIN_SCORE, _token, ensure_source_column, score_comment
from .comments import SCHEMA as COMMENTS_SCHEMA
from .db import Database
from .hosts import host_for
from .youtube_moderation import ChatVerdict

SOURCE = "youtube"
STATUS_REVIEW = "review"
STATUS_BLOCKED = "yt_blocked"
STATUS_APPROVED = "pending"
STATUS_REJECTED = "rejected"
QUEUE_STATUSES = (STATUS_REVIEW, STATUS_BLOCKED, STATUS_APPROVED, STATUS_REJECTED, "aired", "quiet")
QUEUE_LIMIT = 100
REPLY_WINDOW_S = 30 * 60       # only reply to messages aired within this window
OVERLAY_WINDOW_S = 20 * 60     # newest approved message older than this is not shown on the frame
RECENT_TEXTS = 30

SCHEMA = """
CREATE TABLE IF NOT EXISTS youtube_comment_meta (
    comment_id TEXT PRIMARY KEY,
    yt_message_id TEXT NOT NULL UNIQUE,
    channel TEXT NOT NULL,
    author_channel_id TEXT NOT NULL,
    author_name TEXT NOT NULL DEFAULT '',
    reason TEXT NOT NULL DEFAULT '',
    reviewed_by TEXT NOT NULL DEFAULT '',
    reviewed_at INTEGER NOT NULL DEFAULT 0,
    reply_posted_at INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_ytm_author ON youtube_comment_meta(author_channel_id);
CREATE TABLE IF NOT EXISTS youtube_bans (
    author_channel_id TEXT PRIMARY KEY,
    author_name TEXT NOT NULL DEFAULT '',
    reason TEXT NOT NULL DEFAULT '',
    banned_by TEXT NOT NULL DEFAULT '',
    created_at INTEGER NOT NULL
);
"""

SELECT_JOINED = """SELECT c.*, m.yt_message_id, m.channel, m.author_channel_id, m.author_name, m.reason,
                          m.reviewed_by, m.reviewed_at, m.reply_posted_at
                   FROM listener_comments c JOIN youtube_comment_meta m ON m.comment_id = c.id"""


class YouTubeCommentStore:
    def __init__(self, db: Database, clock: Callable[[], float] = time.time) -> None:
        self.db = db
        self.clock = clock
        with self.db.connect() as conn:
            conn.executescript(COMMENTS_SCHEMA)
            ensure_source_column(conn)
            conn.executescript(SCHEMA)

    # ---------- ingest ----------
    def seen(self, yt_message_id: str) -> bool:
        with self.db.connect() as conn:
            row = conn.execute("SELECT 1 FROM youtube_comment_meta WHERE yt_message_id = ?", (yt_message_id,)).fetchone()
        return row is not None

    def _recent_texts(self, conn: Any, station_id: str) -> list[str]:
        rows = conn.execute(
            "SELECT text FROM listener_comments WHERE station_id = ? ORDER BY created_at DESC LIMIT ?",
            (station_id, RECENT_TEXTS),
        ).fetchall()
        return [row["text"] for row in rows]

    def add(self, *, station_id: str, message: dict[str, Any], verdict: ChatVerdict) -> str | None:
        """Store one chat message. Returns the comment id, or None when the message was already stored."""
        if self.seen(message["id"]):
            return None
        host = host_for(station_id)
        comment_id = _token("yt")
        text = verdict.text if verdict.ok else (message.get("text") or "")[:200]
        nick = (message.get("author_name") or ANON_NICK)[:MAX_NICK]
        with self.db.connect() as conn:
            score = score_comment(text, self._recent_texts(conn, station_id), host.station_label, host.name) if verdict.ok else 0.0
            if verdict.llm_score is not None:
                score = round((score + verdict.llm_score) / 2, 3)
            conn.execute(
                """INSERT INTO listener_comments
                   (id, station_id, host_name, actor_key, ip_hash, nick, text, score, status, created_at, source)
                   VALUES (?, ?, ?, ?, '', ?, ?, ?, ?, ?, ?)""",
                (comment_id, station_id, host.name, f"yt:{message['author_channel_id']}", nick, text, score,
                 STATUS_REVIEW if verdict.ok else STATUS_BLOCKED, int(self.clock()), SOURCE),
            )
            conn.execute(
                """INSERT INTO youtube_comment_meta (comment_id, yt_message_id, channel, author_channel_id, author_name, reason)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (comment_id, message["id"], station_id, message["author_channel_id"], nick, verdict.reason),
            )
        return comment_id

    # ---------- admin queue ----------
    def queue(self, status: str = STATUS_REVIEW, station_id: str = "", limit: int = QUEUE_LIMIT) -> list[dict[str, Any]]:
        clauses, params = ["c.source = ?"], [SOURCE]
        if status:
            clauses.append("c.status = ?")
            params.append(status)
        if station_id:
            clauses.append("c.station_id = ?")
            params.append(station_id)
        sql = f"{SELECT_JOINED} WHERE {' AND '.join(clauses)} ORDER BY c.created_at DESC LIMIT ?"
        with self.db.connect() as conn:
            rows = conn.execute(sql, (*params, max(1, min(limit, QUEUE_LIMIT)))).fetchall()
        return [self._public(row) for row in rows]

    @staticmethod
    def _public(row: Any) -> dict[str, Any]:
        return {
            "id": row["id"], "station_id": row["station_id"], "nick": row["nick"], "text": row["text"],
            "status": row["status"], "score": row["score"], "reason": row["reason"], "created_at": row["created_at"],
            "author_channel_id": row["author_channel_id"], "reviewed_by": row["reviewed_by"],
            "reviewed_at": row["reviewed_at"] or None, "reply_posted_at": row["reply_posted_at"] or None,
        }

    def get(self, comment_id: str) -> dict[str, Any] | None:
        with self.db.connect() as conn:
            row = conn.execute(f"{SELECT_JOINED} WHERE c.id = ?", (comment_id,)).fetchone()
        return self._public(row) if row else None

    def _review(self, comment_id: str, status: str, admin: str, extra_sql: str = "", extra: tuple = ()) -> bool:
        now = int(self.clock())
        with self.db.connect() as conn:
            changed = conn.execute(
                f"UPDATE listener_comments SET status = ?{extra_sql} WHERE id = ? AND source = ? AND status IN (?, ?)",
                (status, *extra, comment_id, SOURCE, STATUS_REVIEW, STATUS_BLOCKED),
            ).rowcount
            if changed:
                conn.execute("UPDATE youtube_comment_meta SET reviewed_by = ?, reviewed_at = ? WHERE comment_id = ?",
                             (admin, now, comment_id))
        return bool(changed)

    def approve(self, comment_id: str, admin: str = "") -> bool:
        """Hand the message to the host-break flow. created_at moves to approval time so it counts as fresh."""
        return self._review(comment_id, STATUS_APPROVED, admin, ", score = MAX(score, ?), created_at = ?",
                            (MIN_SCORE, int(self.clock())))

    def reject(self, comment_id: str, admin: str = "") -> bool:
        return self._review(comment_id, STATUS_REJECTED, admin)

    # ---------- bans ----------
    def is_banned(self, author_channel_id: str) -> bool:
        with self.db.connect() as conn:
            row = conn.execute("SELECT 1 FROM youtube_bans WHERE author_channel_id = ?", (author_channel_id,)).fetchone()
        return row is not None

    def ban(self, author_channel_id: str, *, author_name: str = "", reason: str = "", admin: str = "") -> int:
        """Ban an author and reject everything of theirs still waiting. Returns how many messages were rejected."""
        now = int(self.clock())
        with self.db.connect() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO youtube_bans (author_channel_id, author_name, reason, banned_by, created_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (author_channel_id, author_name, reason, admin, now),
            )
            return conn.execute(
                """UPDATE listener_comments SET status = ? WHERE source = ? AND actor_key = ? AND status IN (?, ?, ?)""",
                (STATUS_REJECTED, SOURCE, f"yt:{author_channel_id}", STATUS_REVIEW, STATUS_BLOCKED, STATUS_APPROVED),
            ).rowcount

    def unban(self, author_channel_id: str) -> bool:
        with self.db.connect() as conn:
            return bool(conn.execute("DELETE FROM youtube_bans WHERE author_channel_id = ?", (author_channel_id,)).rowcount)

    def bans(self) -> list[dict[str, Any]]:
        with self.db.connect() as conn:
            rows = conn.execute("SELECT * FROM youtube_bans ORDER BY created_at DESC").fetchall()
        return [dict(row) for row in rows]

    # ---------- overlay + replies ----------
    def latest_on_screen(self, station_id: str) -> dict[str, Any] | None:
        """Newest admin-approved (or already aired) YouTube message for the video frame."""
        since = int(self.clock()) - OVERLAY_WINDOW_S
        with self.db.connect() as conn:
            row = conn.execute(
                f"""{SELECT_JOINED} WHERE c.source = ? AND c.station_id = ? AND c.status IN ('pending', 'aired')
                    AND c.created_at >= ? ORDER BY c.created_at DESC LIMIT 1""",
                (SOURCE, station_id, since),
            ).fetchone()
        return self._public(row) if row else None

    def replies_due(self, station_id: str) -> list[dict[str, Any]]:
        """Aired YouTube messages whose host answer was not posted back to the chat yet."""
        since = int(self.clock()) - REPLY_WINDOW_S
        with self.db.connect() as conn:
            rows = conn.execute(
                f"""SELECT c.id, c.nick, b.text AS answer FROM listener_comments c
                    JOIN youtube_comment_meta m ON m.comment_id = c.id JOIN host_breaks b ON b.id = c.break_id
                    WHERE c.source = ? AND c.station_id = ? AND c.status = 'aired' AND c.aired_at >= ?
                    AND m.reply_posted_at = 0 ORDER BY c.aired_at""",
                (SOURCE, station_id, since),
            ).fetchall()
        return [dict(row) for row in rows]

    def mark_replied(self, comment_id: str) -> None:
        with self.db.connect() as conn:
            conn.execute("UPDATE youtube_comment_meta SET reply_posted_at = ? WHERE comment_id = ?",
                         (int(self.clock()), comment_id))
