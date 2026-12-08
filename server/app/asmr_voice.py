"""Voices, styles and pacing of the whispering ASMR hosts (calm_hosts.py).

Kept apart from calm_hosts so voice_pacing can import them without loading hosts.py (which
imports calm_hosts at its bottom). The whisper is keyed by style, so Ida keeps Vindemiatrix untouched.
"""
from __future__ import annotations

ASMR_FEMALE_VOICE = "Vindemiatrix"  # gentle, the same base voice as Ida, but whispered
ASMR_MALE_VOICE = "Charon"  # deeper male voice, unused by every other host
ASMR_FEMALE_STYLE = (
    "a soft close-mic ASMR whisper, breathy and intimate, very slow, long pauses between short phrases"
)
ASMR_MALE_STYLE = (
    "a deep soft close-mic ASMR whisper, breathy and calm, very slow, long pauses between short phrases"
)
ASMR_STYLES: frozenset[str] = frozenset({ASMR_FEMALE_STYLE, ASMR_MALE_STYLE})
ASMR_TEMPO = 0.84  # 16% slower than the TTS default
ASMR_PITCH_SEMITONES = {ASMR_FEMALE_VOICE: 0.0, ASMR_MALE_VOICE: -1.0}
