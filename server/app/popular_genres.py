"""Popular genres ("Popularne Gatunki"): the mainstream genres most people listen to.

Mirrors src/radio/popularStations.ts. Picked from listening-share research (IFPI Engaging with
Music, Luminate year-end, Spotify Wrapped PL / OLiS) crossed with measured Lyria RealTime takes:
every prompt here was recorded on the server and judged blind by an audio model before release.

Lyria RealTime cannot sing words. Stations with ``vocal: True`` run in VOCALIZATION mode, which
adds wordless vocal hums/oohs/chops as an instrument; only stations where the blind judge heard
clean wordless vocals use it (reggaeton, pop and soul vocals came out robotic, so they stay
instrumental). Country was dropped: two blind listens heard latin jazz and chillhop instead. Every station carries its own negative prompt, because the global
default ("vocals, singing") would fight the vocal stations and the genre-specific exclusions
(no house kick on reggaeton, no hip-hop beat on bossa nova) keep Lyria from drifting.
"""
from __future__ import annotations

from typing import Any

POPULAR_GROUP_ID = "popularne"

POPULAR_GROUP: dict[str, Any] = {
    "id": POPULAR_GROUP_ID,
    "name": "Popularne Gatunki",
    "tagline": "Pop, hip-hop, R&B, rock, latino, afrobeats, soul, disco i reggae",
    "color": "#8b5cf6",
    "sort_order": 0,  # first: the genres most listeners look for
}

POPULAR_BUILTIN_STATIONS: list[dict[str, Any]] = [
    {
        "id": "dance-pop-hity",
        "name": "Dance Pop Hity",
        "tagline": "Radiowa energia, błyszczące syntezatory i wielkie refreny",
        "category": "energia",
        "bpm": 120,
        "density": 0.68,
        "brightness": 0.72,
        "host": "Max",
        "vocal": False,
        "prompt": (
            "Upbeat modern dance-pop radio hit instrumental, four-on-the-floor kick with bright claps, punchy synth bass, "
            "sparkling plucked synth hooks and shimmering pads, catchy euphoric major chord progression, glossy polished "
            "radio-ready production, feel-good summer energy, big lifted chorus-like sections, instrumental"
        ),
        "negative": "vocals, singing, lyrics, rap, lo-fi, distorted guitars, dark mood, muddy mix",
    },
    {
        "id": "boom-bap-bity",
        "name": "Boom Bap Bity",
        "tagline": "Zakurzone bębny, soulowe sample i bujanie głową jak w latach 90.",
        "category": "fokus",
        "bpm": 90,
        "density": 0.55,
        "brightness": 0.45,
        "host": "Marta",
        "vocal": False,
        "prompt": (
            "Classic 90s East Coast boom bap hip hop beat, dusty sampled drum break with punchy kick and cracking snare, "
            "warm round bass line, chopped soul piano and jazzy horn stabs, subtle vinyl crackle, head-nodding MPC swing, "
            "confident gritty mood, crisp warm analog mixdown, instrumental"
        ),
        "negative": "vocals, rap, lyrics, spoken word, EDM drops, distorted guitars, trap hi-hat rolls",
    },
    {
        "id": "trap-rnb-noc",
        "name": "Trap & R&B Nocą",
        "tagline": "Głębokie 808, mroczne pady i miękkie wokale bez słów",
        "category": "noc",
        "bpm": 140,
        "density": 0.45,
        "brightness": 0.38,
        "host": "Szymon",
        "vocal": True,
        "prompt": (
            "Moody late-night trap R&B, deep rolling 808 bass, crisp trap hi-hats and snappy claps, lush dark synth pads, "
            "reverb-drenched electric piano, wordless soulful vocal hums and airy oohs with pitched vocal chops, slow "
            "half-time groove, intimate atmosphere, polished modern production with wide stereo space"
        ),
        "negative": "lyrics, rap, spoken words, distorted guitars, bright EDM leads, harsh noise",
    },
    {
        "id": "nu-disco-parkiet",
        "name": "Nu-Disco Parkiet",
        "tagline": "Kula dyskotekowa, funkowy bas, smyczki i wokalne ochy",
        "category": "energia",
        "bpm": 118,
        "density": 0.65,
        "brightness": 0.68,
        "host": "Tadek",
        "vocal": True,
        "prompt": (
            "Groovy nu-disco and disco funk, tight four-on-the-floor drums with open hi-hats, octave-jumping disco bass, "
            "funky clean rhythm guitar licks, lush string stabs, warm analog synths, wordless soulful diva vocal oohs and "
            "hums, filtered French-touch sweeps, glittering mirror-ball mood, polished warm production"
        ),
        "negative": "lyrics, rap, trap 808, distorted guitars, harsh EDM drops",
    },
    {
        "id": "reggaeton-calor",
        "name": "Reggaeton Calor",
        "tagline": "Rytm dembow, gorąca noc i latynoski puls do tańca",
        "category": "energia",
        "bpm": 94,
        "density": 0.65,
        "brightness": 0.58,
        "host": "Lena",
        "vocal": False,  # VOCALIZATION came out as robotic gibberish in a blind listen
        "prompt": (
            "Latin reggaeton instrumental, classic dembow rhythm, punchy kick and snare pattern, deep bass, tropical marimba "
            "and bright synth plucks, catchy nylon guitar hook, summer party dance groove, polished modern Latin urban "
            "production, instrumental"
        ),
        "negative": "vocals, singing, lyrics, rap verses, rock guitars, four-on-the-floor house kick, harsh distortion",
    },
    {
        "id": "afrobeats-slonce",
        "name": "Afrobeats Słońce",
        "tagline": "Bujające perkusje z Lagos i złota godzina w rytmie afrobeats",
        "category": "chill",
        "bpm": 106,
        "density": 0.58,
        "brightness": 0.62,
        "host": "Zosia",
        "vocal": False,
        "prompt": (
            "Smooth modern Afrobeats instrumental, bouncy syncopated percussion with shakers, congas and talking drum, "
            "warm round bass, highlife-inspired clean guitar riffs, soft marimba and kalimba melodies, relaxed sunny Lagos "
            "groove, polished warm production, carefree golden-hour mood, instrumental"
        ),
        "negative": "vocals, singing, lyrics, rap, distorted guitars, four-on-the-floor techno kick, dark mood",
    },
    {
        "id": "soul-motown",
        "name": "Soul & Motown",
        "tagline": "Dęciaki, Hammond i tamburyn — klasyczny soul pełen radości",
        "category": "chill",
        "bpm": 104,
        "density": 0.6,
        "brightness": 0.58,
        "host": "Helena",
        "vocal": False,
        "prompt": (
            "Vintage 1960s Motown soul instrumental, tambourine-driven live backbeat drums, melodic busy bass guitar, warm "
            "Hammond organ, brass horn section stabs with trumpet and baritone sax, sweeping strings, clean jangly guitar, "
            "joyful uplifting groove, warm analog tape recording with natural room ambience, instrumental"
        ),
        "negative": "vocals, singing, lyrics, synthesizers, 808, electronic drums, distorted guitars",
    },
    {
        "id": "bossa-nova-kawiarnia",
        "name": "Bossa Nova Kawiarnia",
        "tagline": "Gitara nylonowa, miotełki i kawa nad brzegiem Rio",
        "category": "chill",
        "bpm": 130,
        "density": 0.35,
        "brightness": 0.55,
        "host": "Helena",
        "vocal": False,
        "prompt": (
            "Bossa Nova, classic Brazilian bossa nova from Rio de Janeiro, intimate nylon-string acoustic guitar with "
            "syncopated bossa chord comping, soft brushed snare and rim clicks, warm upright bass, airy flute melody and "
            "light vibraphone, breezy seaside cafe mood, warm close-miked acoustic recording, instrumental"
        ),
        "negative": "vocals, electronic drums, hip hop beat, vinyl crackle, synths, distortion, heavy bass",
    },
    {
        "id": "reggae-plaza",
        "name": "Reggae Plaża",
        "tagline": "One drop, gitara na offbeat i słońce prosto z Kingston",
        "category": "chill",
        "bpm": 76,
        "density": 0.5,
        "brightness": 0.55,
        "host": "Tadek",
        "vocal": False,
        "prompt": (
            "Laid-back roots reggae, one-drop drum groove with rim shots, deep round melodic bass lines, offbeat skank "
            "guitar chops and bubbling Hammond organ, warm horn section melodies, light hand percussion, sunny positive "
            "island vibe, warm analog 1970s Kingston studio sound, relaxed swaying feel, instrumental"
        ),
        "negative": "heavy dub echo, vocals, EDM, distorted guitars, trap hi-hats",
    },
    {
        "id": "indie-gitarowo",
        "name": "Indie Gitarowo",
        "tagline": "Jasne gitary, nostalgia i popołudnie w trasie",
        "category": "fokus",
        "bpm": 122,
        "density": 0.58,
        "brightness": 0.62,
        "host": "Rafał",
        "vocal": False,
        "prompt": (
            "Upbeat indie rock, jangly bright clean electric guitars with chorus and reverb, melodic picked bass guitar, "
            "steady live drum kit with open hi-hats, nostalgic bittersweet chord progressions, gentle driving momentum, "
            "garage band warmth, sunny afternoon road-trip mood, instrumental"
        ),
        "negative": "heavy distortion, metal, EDM drops, vocals, trap, orchestral, synthesizers",
    },
    {
        "id": "rock-klasyka",
        "name": "Rock Klasyka",
        "tagline": "Bluesowe riffy, Hammond i energia koncertu z lat 70.",
        "category": "energia",
        "bpm": 120,
        "density": 0.7,
        "brightness": 0.6,
        "host": "Wiktor",
        "vocal": False,
        "prompt": (
            "Classic 1970s blues rock band, crunchy mildly overdriven electric guitar riffs, bluesy lead guitar licks, "
            "driving live drum kit with big snare and crash cymbals, solid bass guitar, Hammond organ swells, energetic "
            "stadium groove, warm analog tape sound, raw live-band performance, instrumental"
        ),
        "negative": "extreme distortion, metal, screaming, EDM, synthesizers, vocals",
    },
]

for _sort, _station in enumerate(POPULAR_BUILTIN_STATIONS):
    _station["group_id"] = POPULAR_GROUP_ID
    _station["sort_order"] = _sort

POPULAR_STATION_IDS: frozenset[str] = frozenset(st["id"] for st in POPULAR_BUILTIN_STATIONS)

# Voice donors: each new station borrows the voice and manner of an existing host.
POPULAR_BORROWED_HOSTS: dict[str, tuple[str, str]] = {
    "dance-pop-hity": ("club-dance", "Dance Pop Hity"),
    "boom-bap-bity": ("trip-hop", "Boom Bap Bity"),
    "trap-rnb-noc": ("nocny-dub", "Trap i R&B Nocą"),
    "nu-disco-parkiet": ("groove-funk", "Nu-Disco Parkiet"),
    "reggaeton-calor": ("liquid-dnb", "Reggaeton Calor"),
    "afrobeats-slonce": ("poranna-kawa", "Afrobeats Słońce"),
    "soul-motown": ("warm-jazz", "Soul i Motown"),
    "bossa-nova-kawiarnia": ("warm-jazz", "Bossa Nova Kawiarnia"),
    "reggae-plaza": ("groove-funk", "Reggae Plaża"),
    "indie-gitarowo": ("micro-house", "Indie Gitarowo"),
    "rock-klasyka": ("raw-techno", "Rock Klasyka"),
}

POPULAR_RECORDER_SPECS: dict[str, dict[str, Any]] = {
    st["id"]: {
        "prompt": st["prompt"],
        "bpm": st["bpm"],
        "density": st["density"],
        "brightness": st["brightness"],
        "negative": st["negative"],
        "vocal": st["vocal"],
    }
    for st in POPULAR_BUILTIN_STATIONS
}


def popular_spec_extras(station_id: str) -> dict[str, Any]:
    """Negative prompt and vocal flag the recorder needs on top of the editable catalog fields."""
    spec = POPULAR_RECORDER_SPECS.get(station_id)
    if not spec:
        return {}
    return {"negative": spec["negative"], "vocal": spec["vocal"]}
