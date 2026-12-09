"""YouTube chat moderation cascade: deterministic filter first, LLM judge last, fail-open LLM."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.moderation import LLMModerator  # noqa: E402
from app.youtube_moderation import ChatFilter, caps_ratio, has_repeated_words  # noqa: E402


class Clock:
    def __init__(self) -> None:
        self.now = 1_790_000_000.0

    def __call__(self) -> float:
        return self.now


def run(coro):
    return asyncio.run(coro)


@pytest.mark.parametrize("text, reason", [
    ("wejdź na www.kasyno-bonus.com teraz", "link"),
    ("pisz na jan@example.com", "link"),
    ("dzwoń 600 700 800", "link"),
    ("sprawdź @kanal_promo", "link"),
    ("ty kurwa", "abuse"),
    ("Super promocja bitcoin dla wszystkich", "spam"),
    ("NAJLEPSZE RADIO NA ŚWIECIE", "caps"),
    ("graj graj graj graj dalej", "repeat"),
    ("hej", "short"),
    ("", "empty"),
])
def test_deterministic_rejections(text: str, reason: str) -> None:
    verdict = ChatFilter().check("UCauthor", text)
    assert not verdict.ok
    assert verdict.reason == reason


def test_clean_message_passes() -> None:
    verdict = ChatFilter().check("UCauthor", "Jaki to utwór leci teraz? Piękny klimat!")
    assert verdict.ok
    assert verdict.text.startswith("Jaki to utwór")


def test_banned_author_is_rejected_before_anything_else() -> None:
    verdict = ChatFilter(is_banned=lambda author: author == "UCbad").check("UCbad", "Miły komentarz o muzyce")
    assert verdict.reason == "banned"


def test_duplicate_and_flood_per_author() -> None:
    clock = Clock()
    chat = ChatFilter(clock=clock)
    assert chat.check("UCa", "Pozdrawiam z Krakowa").ok
    clock.now += 5
    assert chat.check("UCa", "pozdrawiam z krakowa").reason == "duplicate"
    assert chat.check("UCb", "Pozdrawiam z Krakowa").ok  # other author is fine
    for i in range(4):  # FLOOD_MAX_MESSAGES are allowed, the next one is flood
        clock.now += 2
        chat.check("UCc", f"Wiadomość numer {i} o muzyce")
    clock.now += 2
    assert chat.check("UCc", "Kolejna wiadomość o muzyce").reason == "flood"
    clock.now += 3600
    assert chat.check("UCa", "Pozdrawiam z Krakowa").ok  # duplicate window expired


def test_caps_and_repeat_helpers() -> None:
    assert caps_ratio("OK") == 0.0  # too few letters to judge
    assert caps_ratio("TO JEST GŁOŚNO") > 0.7
    assert not has_repeated_words("la la la")
    assert has_repeated_words("la la la la")


def test_llm_judge_runs_last_and_can_reject() -> None:
    prompts: list[str] = []

    async def generate(prompt: str, feature: str) -> str:
        prompts.append(prompt)
        return '{"ok": false, "score": 1}'

    chat = ChatFilter(LLMModerator(generate))
    assert run(chat.judge("UCa", "hej")).reason == "short"
    assert prompts == []  # deterministic rejection never costs an LLM call
    verdict = run(chat.judge("UCa", "Agitacja polityczna w komentarzu"))
    assert verdict.reason == "llm"
    assert len(prompts) == 1


def test_llm_failure_fails_open_to_review_queue() -> None:
    async def generate(prompt: str, feature: str) -> str:
        raise RuntimeError("llm down")

    verdict = run(ChatFilter(LLMModerator(generate)).judge("UCa", "Pozdrawiam całą ekipę radia"))
    assert verdict.ok
    assert verdict.llm_score is None


def test_llm_score_is_returned() -> None:
    async def generate(prompt: str, feature: str) -> str:
        return '{"ok": true, "score": 8}'

    verdict = run(ChatFilter(LLMModerator(generate)).judge("UCa", "Co sądzisz o nowym albumie?"))
    assert verdict.ok and verdict.llm_score == pytest.approx(0.8)
