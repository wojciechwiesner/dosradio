"""Kids stations ("Dla dzieci"): group, three gentle instrumental stations and kid-safe rules.

Mirrors src/radio/kidsStations.ts. The stations are seeded into the catalog like the other
builtin stations and recorded by the Lyria recorder through STATION_SPECS. Every kids station
carries its own negative prompt (no vocals, nothing harsh or scary). News breaks, ads/spots and
listener comment readouts are switched off on these stations; the host only says short,
gentle lines (see KIDS_HOST_RULES).
"""
from __future__ import annotations

from typing import Any

KIDS_GROUP_ID = "dzieci"
KIDS_NEGATIVE = "vocals, singing, harsh noise, distortion, aggressive drums, scary"
LULLABY_STATION_ID = "dzieci-usypianki"

KIDS_GROUP: dict[str, Any] = {
    "id": KIDS_GROUP_ID,
    "name": "Dla dzieci",
    "tagline": "Wesoła zabawa, bajkowe przygody i usypianki",
    "color": "#f6a5c0",
    "sort_order": 9,
}

KIDS_BUILTIN_STATIONS: list[dict[str, Any]] = [
    {
        "id": "dzieci-zabawa",
        "name": "Wesoła zabawa",
        "tagline": "Ukulele, dzwonki i marimba do wspólnej zabawy",
        "group_id": KIDS_GROUP_ID,
        "category": "energia",
        "bpm": 110,
        "density": 0.45,
        "brightness": 0.7,
        "host": "Zosia",
        "prompt": (
            "bright playful children's music, cheerful ukulele strumming, sparkling glockenspiel melody, "
            "bouncy wooden marimba, light hand claps, happy sunny playground mood, gentle and friendly, instrumental"
        ),
        "negative": KIDS_NEGATIVE,
        "sort_order": 0,
    },
    {
        "id": "dzieci-przygoda",
        "name": "Bajkowa przygoda",
        "tagline": "Pizzicato, flet i klarnet jak z baśni",
        "group_id": KIDS_GROUP_ID,
        "category": "chill",
        "bpm": 96,
        "density": 0.4,
        "brightness": 0.55,
        "host": "Zosia",
        "prompt": (
            "whimsical fairy tale orchestral music for children, playful string pizzicato, light flute and clarinet melodies, "
            "soft harp, curious magical adventure mood, warm and gentle, instrumental"
        ),
        "negative": KIDS_NEGATIVE,
        "sort_order": 1,
    },
    {
        "id": LULLABY_STATION_ID,
        "name": "Usypianki",
        "tagline": "Pozytywka, celesta i ciepłe plamy na dobranoc",
        "group_id": KIDS_GROUP_ID,
        "category": "noc",
        "bpm": 62,
        "density": 0.2,
        "brightness": 0.3,
        "host": "Zosia",
        "prompt": (
            "soft lullaby for children falling asleep, delicate music box melody, gentle celesta, warm soft pads, "
            "slow and calm, no percussion, soothing bedtime, instrumental"
        ),
        "negative": f"{KIDS_NEGATIVE}, drums, percussion",
        "sort_order": 2,
    },
]

KIDS_STATION_IDS: frozenset[str] = frozenset(st["id"] for st in KIDS_BUILTIN_STATIONS)

KIDS_RECORDER_SPECS: dict[str, dict[str, Any]] = {
    st["id"]: {
        "prompt": st["prompt"],
        "bpm": st["bpm"],
        "density": st["density"],
        "brightness": st["brightness"],
        "negative": st["negative"],
    }
    for st in KIDS_BUILTIN_STATIONS
}

KIDS_HOST_RULES = (
    "To jest stacja dla dzieci. Mów łagodnie, prostą polszczyzną, jak do dziecka w wieku 3-8 lat, "
    "1-2 krótkie zdania, najwyżej 30 słów. Bez wiadomości, polityki, reklam, promocji, linków, pieniędzy, "
    "zakupów, przemocy, strachu i tematów dla dorosłych. Bez pytań o dane osobowe. "
    "Możesz zachęcić do zabawy, wyobraźni, przytulenia misia albo spokojnego oddechu."
)


def is_kids_station(station_id: str | None) -> bool:
    return bool(station_id) and station_id in KIDS_STATION_IDS


def negative_prompt_for(station_id: str | None, spec: dict | None = None) -> str:
    """Per-station negative prompt for Lyria; kids stations never fall back to the adult default."""
    if spec and spec.get("negative"):
        return str(spec["negative"])
    if station_id in KIDS_RECORDER_SPECS:
        return str(KIDS_RECORDER_SPECS[station_id]["negative"])
    return "vocals, singing, harsh noise, distortion"
