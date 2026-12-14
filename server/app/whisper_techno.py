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
    {
        "id": "lenne-schranz",
        "name": "Hard Groove Schranz",
        "tagline": "152 BPM, pętle tomów i szeptane wokale w kółko",
        "bpm": 152, "density": 0.90, "brightness": 0.38,
        "prompt": (
            "Hypnotic hard groove schranz-influenced techno 152 BPM, relentless kick, looping percussive tom grooves, "
            "repetitive whispered and shouted vocal loops, raw driving energy, dark warehouse, no melody"
        ),
    },
]


# Owner-approved Lyria samples 2026-12-14 (not whisper stations, same recorder path, no VOCALIZATION).
CLASSIC_STATIONS: list[dict[str, Any]] = [
    {
        "id": "timeless-detroit",
        "name": "Timeless Detroit",
        "tagline": "Czysty Detroit 132: 909, ciepły analogowy bas, soul przyszłości",
        "bpm": 132, "density": 0.70, "brightness": 0.45, "record_priority": 6,
        "prompt": (
            "Timeless classic Detroit techno 132 BPM, pristine Roland 909 kick and open hats, deep warm analog bass "
            "pulse, soulful futuristic atmosphere, crisp clean high fidelity mix, hypnotic and elegant, Underground "
            "Resistance era, no cheesy melodies, no vocals"
        ),
    },
    {
        "id": "timeless-dub-techno",
        "name": "Dub Techno",
        "tagline": "125, głęboka stopa, staby odpływające w delayu",
        "bpm": 125, "density": 0.55, "brightness": 0.30,
        "prompt": (
            "Timeless deep dub techno 125 BPM in the style of Basic Channel, deep round kick, warm sub bass, "
            "echoing filtered chord stabs drifting in delay and reverb, vinyl hiss, hypnotic and spacious, pristine "
            "warm analog quality, no vocals"
        ),
    },
    {
        "id": "dnb-rollers-minimal",
        "name": "DnB Minimal Rollers",
        "tagline": "172, głęboki sub i hipnotyczny two-step",
        "bpm": 172, "density": 0.75, "brightness": 0.38,
        "prompt": (
            "Minimal rolling drum and bass 172 BPM, deep sub bass rollers, crisp shuffling two-step breakbeat, "
            "hypnotic repetitive groove, dubby whispered vocal chops in the background, dark and smooth, no melody"
        ),
    },
]
CLASSIC_NEGATIVE = ("cheesy melodies, trance arpeggios, euphoric pop chords, screeching leads, noise risers, "
                    "EDM drops, guitars, lo-fi, muddy mix")
CLASSIC_IDS: frozenset[str] = frozenset(st["id"] for st in CLASSIC_STATIONS)
for _sort, _station in enumerate(CLASSIC_STATIONS, start=40):
    _station.update({"group_id": "techno-rave", "category": "energia", "host": "Rafał", "sort_order": _sort,
                     "enabled": True, "is_builtin": True})

for _sort, _station in enumerate(WHISPER_TECHNO_STATIONS, start=20):
    _station.update({"group_id": "techno-rave", "category": "energia", "host": "Rafał", "sort_order": _sort,
                     "enabled": True, "is_builtin": True})

WHISPER_TECHNO_IDS: frozenset[str] = frozenset(st["id"] for st in WHISPER_TECHNO_STATIONS)


def whisper_spec_extras(station_id: str) -> dict[str, Any]:
    """Negative prompt and VOCALIZATION flag for the recorder."""
    if station_id in CLASSIC_IDS:
        extra: dict[str, Any] = {"negative": CLASSIC_NEGATIVE}
        station = next(st for st in CLASSIC_STATIONS if st["id"] == station_id)
        if "record_priority" in station:
            extra["record_priority"] = station["record_priority"]
        return extra
    if station_id not in WHISPER_TECHNO_IDS:
        return {}
    return {"negative": WHISPER_TECHNO_NEGATIVE, "vocal": True}
