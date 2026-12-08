"""Vocal stations ("Wokale i Klimaty"): genres that live on the voice.

Mirrors src/radio/vocalStations.ts. Owner request 2026-12-08: Dreamy, Rap, 90s Eurodance and more
vocal stations (he hears and likes the vocals in Hard Dance).

Every station here runs Lyria RealTime in VOCALIZATION mode ("steer prompts to regions of latent
space more likely to generate music with vocals", @google/genai MusicGenerationMode). Lyria cannot
sing real words: what comes out are vocal hooks, chops, oohs and rap-like cadences as an instrument.
That is why the negative prompts never contain "vocals"/"singing" and the prompts never end with
"instrumental", while "lyrics" stays excluded where clear words would only come out as gibberish.
"""
from __future__ import annotations

from typing import Any

VOCAL_GROUP_ID = "vocal-moods"

VOCAL_GROUP: dict[str, Any] = {
    "id": VOCAL_GROUP_ID,
    "name": "Wokale i Klimaty",
    "tagline": "Dreamy, rap, eurodance 90s, vocal house, trance i hard dance z wokalem",
    "color": "#ec4899",
    "sort_order": 1,  # right after "Popularne Gatunki"
}

VOCAL_BUILTIN_STATIONS: list[dict[str, Any]] = [
    {
        "id": "dreamy-chmury",
        "name": "Dreamy Chmury",
        "tagline": "Dream pop, mgliste pady i eteryczne wokale w pogłosie",
        "category": "chill",
        "bpm": 92,
        "density": 0.4,
        "brightness": 0.52,
        "host": "Ida",
        "prompt": (
            "Dreamy dream pop and dreamwave, soft airy female vocals floating in lush reverb, ethereal breathy vocal "
            "harmonies and wordless oohs, shimmering chorus-drenched guitars, warm hazy reverb pads, gentle slow drum "
            "machine groove, soft analog synth bass, weightless nostalgic twilight mood, washed-out lo-fi shoegaze haze"
        ),
        "negative": "lyrics, rap, harsh distortion, aggressive drums, EDM drops, metal, screaming",
    },
    {
        "id": "rap-flow",
        "name": "Rap Flow",
        "tagline": "Rapowy flow, ciężki bit i wokalne chopy na pierwszym planie",
        "category": "energia",
        "bpm": 92,
        "density": 0.6,
        "brightness": 0.5,
        "host": "Marta",
        "prompt": (
            "Hip hop track with a male rapper, rhythmic rap vocal delivery up front, confident rap cadence and flow "
            "over the beat, hype vocal ad-libs and chopped vocal hooks, hard-hitting punchy drums with crisp snare, "
            "deep bass, dark piano loop and sampled strings, modern rap production, head-nodding groove"
        ),
        "negative": "singing choir, opera, EDM drops, four-on-the-floor house kick, distorted guitars, ambient pads",
    },
    {
        "id": "eurodance-90s",
        "name": "Eurodance 90s",
        "tagline": "Wielkie żeńskie refreny, rapowa zwrotka i syntezatory z lat 1993-1997",
        "category": "energia",
        "bpm": 136,
        "density": 0.74,
        "brightness": 0.72,
        "host": "Max",
        "prompt": (
            "Classic 1990s Eurodance hit, 1993-1997 European dance anthem, 136 BPM four-on-the-floor kick with offbeat "
            "open hi-hats, bouncy octave synth bass, big detuned Euro synth lead riffs and stabs, powerful female diva "
            "vocal hook in the chorus, energetic male rap verse vibe, euphoric minor key, bright 90s rave piano"
        ),
        "negative": "lo-fi, trap 808, distorted guitars, slow tempo, dark ambient",
    },
    {
        "id": "vocal-house-diva",
        "name": "Vocal House Diva",
        "tagline": "Klubowy house z potężnym głosem diwy i pianinem",
        "category": "energia",
        "bpm": 124,
        "density": 0.66,
        "brightness": 0.66,
        "host": "Zosia",
        "prompt": (
            "Uplifting vocal house and 90s diva house, powerful soulful female diva vocals and gospel vocal hooks, "
            "classic house piano chords, four-on-the-floor kick with shuffled hi-hats and claps, rolling warm bass "
            "line, euphoric peak-time club energy, polished warm production"
        ),
        "negative": "rap, trap 808, distorted guitars, dark techno, harsh noise",
    },
    {
        "id": "vocal-trance-euforia",
        "name": "Vocal Trance Euforia",
        "tagline": "Anielski wokal, supersaw i wielki break o świcie",
        "category": "energia",
        "bpm": 138,
        "density": 0.7,
        "brightness": 0.64,
        "host": "Lena",
        "prompt": (
            "Euphoric uplifting vocal trance, angelic ethereal female vocals soaring over the breakdown, emotional "
            "vocal melody, huge supersaw chords, rolling offbeat trance bass, driving four-on-the-floor kick, plucked "
            "arpeggios, big reverb, sunrise festival mood"
        ),
        "negative": "rap, trap 808, distorted guitars, lo-fi, dark industrial, harsh noise",
    },
    {
        "id": "soulful-deep-house",
        "name": "Soulful Deep House",
        "tagline": "Ciepły deep house, Rhodes i miękki soulowy wokal",
        "category": "chill",
        "bpm": 120,
        "density": 0.52,
        "brightness": 0.5,
        "host": "Helena",
        "prompt": (
            "Soulful vocal deep house, warm smooth soulful female vocals and soft vocal harmonies, jazzy Rhodes "
            "electric piano chords, deep round bass line, steady swung four-on-the-floor groove with soft percussion, "
            "warm late-night lounge mood, smooth polished analog production"
        ),
        "negative": "rap, trap 808, distorted guitars, harsh EDM drops, aggressive techno",
    },
    {
        "id": "hard-dance-vocal",
        "name": "Hard Dance Vocal",
        "tagline": "Twardy wykop, reverse-bass i wokalne hooki na szczycie nocy",
        "category": "energia",
        "bpm": 150,
        "density": 0.82,
        "brightness": 0.58,
        "host": "Wiktor",
        "prompt": (
            "High-energy European hard dance with vocals, 150 BPM, punchy reverse-bass and driving rave kick, "
            "anthemic female vocal hooks and chopped vocal shouts, euphoric hardstyle melody leads, energetic offbeat "
            "stabs, crisp open hi-hats, relentless peak-time club drive"
        ),
        "negative": "lo-fi, slow tempo, acoustic guitar, jazz, ambient, muddy mix",
    },
]

for _sort, _station in enumerate(VOCAL_BUILTIN_STATIONS):
    _station["group_id"] = VOCAL_GROUP_ID
    _station["sort_order"] = _sort
    _station["vocal"] = True  # every station in this group runs in VOCALIZATION mode

VOCAL_STATION_IDS: frozenset[str] = frozenset(st["id"] for st in VOCAL_BUILTIN_STATIONS)

# Voice donors: each station borrows the voice and manner of an existing host (host field matches).
VOCAL_BORROWED_HOSTS: dict[str, tuple[str, str]] = {
    "dreamy-chmury": ("deep-ambient", "Dreamy Chmury"),
    "rap-flow": ("trip-hop", "Rap Flow"),
    "eurodance-90s": ("club-dance", "Eurodance 90s"),
    "vocal-house-diva": ("poranna-kawa", "Vocal House Diva"),
    "vocal-trance-euforia": ("liquid-dnb", "Vocal Trance Euforia"),
    "soulful-deep-house": ("warm-jazz", "Soulful Deep House"),
    "hard-dance-vocal": ("raw-techno", "Hard Dance Vocal"),
}

VOCAL_RECORDER_SPECS: dict[str, dict[str, Any]] = {
    st["id"]: {
        "prompt": st["prompt"],
        "bpm": st["bpm"],
        "density": st["density"],
        "brightness": st["brightness"],
        "negative": st["negative"],
        "vocal": True,
    }
    for st in VOCAL_BUILTIN_STATIONS
}


def vocal_spec_extras(station_id: str) -> dict[str, Any]:
    """Negative prompt and vocal flag the recorder needs on top of the editable catalog fields."""
    spec = VOCAL_RECORDER_SPECS.get(station_id)
    if not spec:
        return {}
    return {"negative": spec["negative"], "vocal": True}
