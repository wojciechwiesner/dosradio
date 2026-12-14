"""Whisper techno stations (owner request 2026-12-14): dark, fast, hypnotic techno with whispered vocal textures.

Recorded by the Lyria recorder in VOCALIZATION mode (wordless whispers and breaths as texture), grouped with
the other techno stations in "Techno i Rave". Prompts were auditioned as 60 s Lyria samples the same day.
No melodic leads, pads or risers (owner taste: mid band is chops/stabs/percussion only).
"""
from __future__ import annotations

from typing import Any

WHISPER_TECHNO_NEGATIVE = (
    "melodic synth leads, piano, lush pads, trance arpeggios, euphoric chords, pop chorus, lyrics, "
    "screeching leads, noise risers, EDM drops, guitars, lo-fi"
)

WHISPER_TECHNO_STATIONS: list[dict[str, Any]] = [
    {
        "id": "hypno-szept",
        "name": "Hypno Szept",
        "tagline": "Tunelowy puls 136 i oddechowe szepty na offbeacie",
        "bpm": 136, "density": 0.70, "brightness": 0.30,
        "prompt": (
            "Dark hypnotic techno 136 BPM, deep rolling sub-bass pulse, tunnel-like repetitive groove, breathy whispered "
            "female voice fragments in the background, echoing whisper chops on the offbeat, tight hi-hats, no melody"
        ),
    },
    {
        "id": "warehouse-szept",
        "name": "Warehouse Szept",
        "tagline": "Ciężka stopa 142, metal i zimne szepty w delayu",
        "bpm": 142, "density": 0.80, "brightness": 0.28,
        "prompt": (
            "Dark warehouse techno 142 BPM, heavy rumbling kick, industrial metallic percussion, cold whispered male "
            "spoken-word fragments drenched in delay, menacing hypnotic loop, raw and powerful, no melody"
        ),
    },
    {
        "id": "bounce-szept",
        "name": "Bounce Szept",
        "tagline": "Skoczny shuffle 138, gumowy bas i chopy szeptów",
        "bpm": 138, "density": 0.78, "brightness": 0.40,
        "prompt": (
            "Bouncy groovy tech techno 138 BPM, punchy kick, swung shuffling hi-hats, rubbery rolling bassline, "
            "pitched whispered vocal chops, raw vinyl dub stabs with heavy sidechain pumping, driving and danceable, no melody"
        ),
    },
    {
        "id": "hard-hypno-szept",
        "name": "Hard Hypno Szept",
        "tagline": "Szybkie 150, przesterowana stopa i szeptana mantra",
        "bpm": 150, "density": 0.85, "brightness": 0.35,
        "prompt": (
            "Fast hard hypnotic techno 150 BPM, pounding distorted kick, relentless rolling percussion, looping "
            "whispered mantra hidden in reverb, dark and intense, modern Berlin peak-time, no melody"
        ),
    },
]

for _sort, _station in enumerate(WHISPER_TECHNO_STATIONS, start=20):
    _station.update({"group_id": "techno-rave", "category": "energia", "host": "Rafał", "sort_order": _sort,
                     "enabled": True, "is_builtin": True})

WHISPER_TECHNO_IDS: frozenset[str] = frozenset(st["id"] for st in WHISPER_TECHNO_STATIONS)


def whisper_spec_extras(station_id: str) -> dict[str, Any]:
    """Negative prompt and VOCALIZATION flag for the recorder."""
    if station_id not in WHISPER_TECHNO_IDS:
        return {}
    return {"negative": WHISPER_TECHNO_NEGATIVE, "vocal": True}
