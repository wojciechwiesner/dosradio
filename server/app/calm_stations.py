"""Calm stations: "Sen" (sleep) and "Masaż i Spa" (salon massage room), plus the two ASMR stations.

Mirrors src/radio/calmStations.ts. Owner requests 2026-12-08:
- sleep music: hypnotic, slow, minimal, no drums, no vocals, optional delta/theta isochronic layer;
- massage room: Kobido, Hot Stones, Relax, optional alpha layer off by default;
- ASMR: stations with a whispering host, music quiet and soft (pads, rain, gentle textures).

Everything stays consonant: every station is locked to one Lyria `scale` (a major key and its
relative minor) and the prompts ask for major pentatonic melodies only. Drums are muted in
Lyria (`muteDrums`), the negative prompt bans vocals, dissonance and sudden transients.
The pulse carrier sits on the key root (2nd or 3rd octave, below the tone notch band) so the
layer never clashes with the music.
"""
from __future__ import annotations

from typing import Any

from .brainwave_pulse import note_hz

SLEEP_GROUP_ID = "sen"
SPA_GROUP_ID = "spa"

SLEEP_GROUP: dict[str, Any] = {
    "id": SLEEP_GROUP_ID,
    "name": "Sen",
    "tagline": "Hipnotyczne drony, powolne pady i szept na dobranoc",
    "color": "#4f46e5",
    "sort_order": 2,
}
SPA_GROUP: dict[str, Any] = {
    "id": SPA_GROUP_ID,
    "name": "Masaż i Spa",
    "tagline": "Kobido, gorące kamienie, relaks i szept ASMR do gabinetu",
    "color": "#0d9488",
    "sort_order": 3,
}

CALM_NEGATIVE = (
    "vocals, singing, voice, lyrics, choir, drums, percussion, beat, kick, snare, hi-hats, "
    "dissonance, out of tune notes, atonal, clashing chords, sudden transients, loud hits, "
    "distortion, harsh noise, bright leads, tempo changes"
)
CONSONANT_TAIL = (
    "strictly in one key, consonant major pentatonic harmony only, no dissonance, no sudden transients, "
    "very soft attack, long smooth fades, no drums, no vocals, instrumental"
)


def _pulse(mode: str, beat_hz: float, root: str, octave: int, level_db: float, enabled: bool) -> dict[str, Any]:
    return {
        "mode": mode,
        "beat_hz": beat_hz,
        "carrier_hz": round(note_hz(root, octave), 2),
        "level_db": level_db,
        "fade_in_s": 30.0,
        "enabled": enabled,
    }


def _station(sid: str, name: str, tagline: str, group: str, host: str, scale: str, prompt: str,
             pulse: dict[str, Any], bpm: int = 60, density: float = 0.15, brightness: float = 0.25) -> dict[str, Any]:
    return {
        "id": sid, "name": name, "tagline": tagline, "group_id": group, "category": "chill",
        "host": host, "bpm": bpm, "density": density, "brightness": brightness,
        "prompt": f"{prompt}, {CONSONANT_TAIL}", "negative": CALM_NEGATIVE,
        "scale": scale, "mute_drums": True, "pulse": pulse,
    }


CALM_BUILTIN_STATIONS: list[dict[str, Any]] = [
    _station(
        "sen-delta", "Głęboki Sen", "Drony i powolne pady, delikatny puls delta 2,5 Hz",
        SLEEP_GROUP_ID, "Tymon", "A_MAJOR_G_FLAT_MINOR",
        "Hypnotic deep sleep ambient drone in A major, warm sustained low drone on A, slowly evolving soft "
        "pads breathing in and out, sparse distant felt piano notes from the A major pentatonic, endless reverb tail",
        _pulse("isochronic", 2.5, "A", 2, -32.0, True), density=0.1, brightness=0.2,
    ),
    _station(
        "sen-theta", "Senne Fale", "Miękkie fale padów i spokojny puls theta 5 Hz",
        SLEEP_GROUP_ID, "Tymon", "D_MAJOR_B_MINOR",
        "Slow dreamy sleep ambient in D major, gentle wave-like swells of warm analog pads, soft sine bass on D, "
        "delicate glass-like chimes far away playing the D major pentatonic, floating weightless calm",
        _pulse("isochronic", 5.0, "D", 3, -33.0, True), density=0.14, brightness=0.24,
    ),
    _station(
        "asmr-sen", "ASMR Sen", "Szept na dobranoc, ciepłe pady i cichy deszcz",
        SLEEP_GROUP_ID, "Tymon", "F_MAJOR_D_MINOR",
        "Very quiet ASMR sleep soundscape in F major, soft gentle rain on a window, warm muffled pads, tiny soft "
        "music box notes from the F major pentatonic, cosy blanket intimacy, extremely calm and low volume",
        _pulse("isochronic", 2.0, "F", 2, -34.0, False), density=0.08, brightness=0.18,
    ),
    _station(
        "spa-kobido", "Kobido", "Japoński masaż twarzy: miękkie koto, shakuhachi i woda",
        SPA_GROUP_ID, "Nina", "D_MAJOR_B_MINOR",
        "Japanese spa music for a Kobido facial massage, soft gently plucked koto in the D major pentatonic, "
        "breathy calm shakuhachi-like flute phrases, quiet flowing water, warm pads, zen tea garden serenity",
        _pulse("isochronic", 9.0, "D", 3, -36.0, False), bpm=62, density=0.2, brightness=0.3,
    ),
    _station(
        "spa-gorace-kamienie", "Gorące Kamienie", "Ciepłe pady, misy i powolny oddech do masażu",
        SPA_GROUP_ID, "Nina", "C_MAJOR_A_MINOR",
        "Warm spa music for a hot stone massage in C major, deep warm sustained pads, soft singing bowl tones "
        "tuned to C, gentle harp arpeggios in the C major pentatonic, slow breathing rhythm, earthy cosy warmth",
        _pulse("isochronic", 8.0, "C", 3, -36.0, False), bpm=60, density=0.18, brightness=0.28,
    ),
    _station(
        "spa-relaks", "Spa Relaks", "Spokojny fortepian, pady i szum fal w gabinecie",
        SPA_GROUP_ID, "Nina", "G_MAJOR_E_MINOR",
        "Relaxing spa massage music in G major, soft slow felt piano melody in the G major pentatonic, warm "
        "string pads, distant gentle ocean waves, airy and clean, peaceful wellness salon atmosphere",
        _pulse("isochronic", 10.0, "G", 2, -36.0, False), bpm=64, density=0.22, brightness=0.32,
    ),
    _station(
        "asmr-szept", "ASMR Szept", "Szept z bliska, deszcz i delikatne tekstury",
        SPA_GROUP_ID, "Nina", "B_FLAT_MAJOR_G_MINOR",
        "Gentle ASMR soundscape in B flat major, very soft close textures, light rain, soft brushing and "
        "rustling textures, warm low pads, rare tiny bell notes from the B flat major pentatonic, quiet and intimate",
        _pulse("isochronic", 9.0, "Bb", 2, -36.0, False), bpm=60, density=0.1, brightness=0.2,
    ),
]

for _group in (SLEEP_GROUP_ID, SPA_GROUP_ID):
    for _sort, _station_row in enumerate(st for st in CALM_BUILTIN_STATIONS if st["group_id"] == _group):
        _station_row["sort_order"] = _sort

CALM_STATION_IDS: frozenset[str] = frozenset(st["id"] for st in CALM_BUILTIN_STATIONS)
ASMR_STATION_IDS: frozenset[str] = frozenset({"asmr-sen", "asmr-szept"})

_RECORDER_KEYS = ("prompt", "bpm", "density", "brightness", "negative", "scale", "mute_drums", "pulse")
CALM_RECORDER_SPECS: dict[str, dict[str, Any]] = {
    st["id"]: {key: st[key] for key in _RECORDER_KEYS} for st in CALM_BUILTIN_STATIONS
}


def calm_spec_extras(station_id: str) -> dict[str, Any]:
    """Negative prompt, key, muted drums and pulse layer the recorder needs on top of the catalog fields."""
    spec = CALM_RECORDER_SPECS.get(station_id)
    if not spec:
        return {}
    return {key: spec[key] for key in ("negative", "scale", "mute_drums", "pulse")}
