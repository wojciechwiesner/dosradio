"""Moderation for YouTube live chat before anything reaches the AmbiRadio host.

Order of checks (cheapest first, every step deterministic except the last):
1. banned author (admin ban list)
2. raw links, e-mails, phone numbers, @handles -> reject (chat links are almost always spam)
3. shared word list from ``moderation.moderate`` (abuse, spam words, empty)
4. shouting: mostly capital letters
5. spam shape: repeated words, duplicate text from the same author, author flooding
6. too short to read on air
7. optional LLM judge (``moderation.LLMModerator``), which fails open

A message that passes every step is NOT aired automatically: it lands in the admin
review queue (status ``review``). Only an admin approval moves it to ``pending``.
"""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass
from typing import Callable

from .moderation import EMAIL_RE, HANDLE_RE, PHONE_RE, URL_RE, LLMModerator, _fold, moderate

MAX_CHAT_TEXT = 200            # YouTube chat messages are capped at 200 characters
MIN_CHAT_CHARS = 4             # shorter texts ("hej", "xd") are not worth reading on air
CAPS_MIN_LETTERS = 8           # shouting check only applies to texts with this many letters
CAPS_MAX_RATIO = 0.7           # above this share of capitals the message is shouting
REPEAT_WORD_LIMIT = 3          # the same word more than this many times is spam
DUPLICATE_WINDOW_S = 10 * 60   # identical text from one author within this window is spam
FLOOD_WINDOW_S = 60            # author flooding window
FLOOD_MAX_MESSAGES = 4         # max messages per author per flood window
AUTHOR_HISTORY = 20            # remembered messages per author

REASON_LABELS = {
    "banned": "Autor zablokowany",
    "link": "Link lub dane kontaktowe",
    "abuse": "Wulgaryzmy lub obelgi",
    "spam": "Spam lub reklama",
    "empty": "Pusta wiadomość",
    "caps": "Pisane wielkimi literami",
    "repeat": "Powtarzane słowa",
    "duplicate": "Ta sama wiadomość ponownie",
    "flood": "Zbyt wiele wiadomości naraz",
    "short": "Za krótka do przeczytania",
    "llm": "Odrzucone przez sędziego LLM",
}


@dataclass(frozen=True)
class ChatVerdict:
    ok: bool
    text: str                      # cleaned text (empty when rejected)
    reason: str = ""               # machine code from REASON_LABELS, empty when ok
    llm_score: float | None = None  # 0-1 interest score from the LLM judge, when it answered


def caps_ratio(text: str) -> float:
    letters = [ch for ch in text if ch.isalpha()]
    if len(letters) < CAPS_MIN_LETTERS:
        return 0.0
    return sum(1 for ch in letters if ch.isupper()) / len(letters)


def has_repeated_words(text: str) -> bool:
    counts: dict[str, int] = {}
    for word in _fold(text).split():
        counts[word] = counts.get(word, 0) + 1
        if counts[word] > REPEAT_WORD_LIMIT:
            return True
    return False


def has_contact_data(raw: str) -> bool:
    return any(pattern.search(raw or "") for pattern in (URL_RE, EMAIL_RE, PHONE_RE, HANDLE_RE))


class ChatFilter:
    """Deterministic chat filter with per-author memory, plus an optional LLM judge."""

    def __init__(
        self,
        llm: LLMModerator | None = None,
        is_banned: Callable[[str], bool] | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.llm = llm
        self.is_banned = is_banned or (lambda _author: False)
        self.clock = clock
        self._history: dict[str, deque[tuple[float, str]]] = {}

    def _author_spam(self, author_id: str, folded: str) -> str:
        now = self.clock()
        history = self._history.setdefault(author_id, deque(maxlen=AUTHOR_HISTORY))
        recent = [(at, text) for at, text in history if now - at < DUPLICATE_WINDOW_S]
        history.append((now, folded))
        if any(text == folded for _at, text in recent):
            return "duplicate"
        if sum(1 for at, _text in recent if now - at < FLOOD_WINDOW_S) >= FLOOD_MAX_MESSAGES:
            return "flood"
        return ""

    def check(self, author_id: str, raw: str) -> ChatVerdict:
        """Steps 1-6: no network, no LLM. Same input and history always give the same verdict."""
        if self.is_banned(author_id):
            return ChatVerdict(False, "", "banned")
        if has_contact_data(raw):
            return ChatVerdict(False, "", "link")
        base = moderate(raw, max_len=MAX_CHAT_TEXT)
        if not base.ok:
            return ChatVerdict(False, "", base.reason or "spam")
        text = base.text
        if caps_ratio(text) > CAPS_MAX_RATIO:
            return ChatVerdict(False, "", "caps")
        if has_repeated_words(text):
            return ChatVerdict(False, "", "repeat")
        author_reason = self._author_spam(author_id, _fold(text))
        if author_reason:
            return ChatVerdict(False, "", author_reason)
        if len(text) < MIN_CHAT_CHARS:
            return ChatVerdict(False, "", "short")
        return ChatVerdict(True, text)

    async def judge(self, author_id: str, raw: str) -> ChatVerdict:
        """Full cascade: deterministic filter, then the LLM judge when configured."""
        verdict = self.check(author_id, raw)
        if not verdict.ok or self.llm is None:
            return verdict
        ok, score = await self.llm.review(verdict.text)
        if not ok:
            return ChatVerdict(False, "", "llm", score)
        return ChatVerdict(True, verdict.text, "", score)
