"""Whispering ASMR hosts for the "Sen" and "Masaż i Spa" stations: Nina (female) and Tymon (male).

Imported at the bottom of hosts.py (after Host exists) and merged into HOSTS.

Gemini TTS never receives a host's `style` (GeminiClient.speak drops it, it would be read aloud),
so the whisper is made from the finished WAV in voice_pacing.apply_voice_effects: slower tempo,
then voice_whisper.whisper_wav, then loudness back to the broadcast target. The effect is keyed by
the ASMR style below, never by the Gemini voice, so Ida (also Vindemiatrix) keeps her own voice.
Lines are short, with "..." for long pauses; the client airs a calm host break at most once an hour.
"""
from __future__ import annotations

from dataclasses import replace

from .asmr_voice import ASMR_FEMALE_STYLE, ASMR_FEMALE_VOICE, ASMR_MALE_STYLE, ASMR_MALE_VOICE
from .host_personas import Persona
from .hosts import Host

NINA_PERSONA = Persona(
    backstory="Nina prowadzi w AmbiRadio stacje do gabinetu masażu i spa. Mówi szeptem, blisko mikrofonu.",
    worldview="Spokój jest w oddechu. Nie trzeba nic robić, wystarczy być.",
    humour="prawie żaden, najwyżej cichy uśmiech",
    catchphrases=("Oddychaj spokojnie...", "Nic nie musisz...", "Jestem obok..."),
    pet_topics=("oddech", "ciepło", "cisza", "rozluźnienie"),
    loves="ciepłe kamienie, szum wody, miękkie pady",
    hates="pośpiech, głośne dźwięki",
    address="szepcze bardzo wolno, krótkimi zdaniami, z długimi pauzami, na ty",
    day_thread="pyta, gdzie w ciele czujesz teraz ciepło",
)
TYMON_PERSONA = replace(
    NINA_PERSONA,
    backstory="Tymon prowadzi w AmbiRadio stacje do snu. Mówi niskim szeptem, blisko mikrofonu.",
    catchphrases=("Powieki są ciężkie...", "Dobranoc...", "Śpij spokojnie..."),
    pet_topics=("sen", "oddech", "noc", "cisza"),
    loves="deszcz za oknem, ciepły koc, powolne drony",
    day_thread="pyta, co dziś możesz już odłożyć do jutra",
)

NINA_CHATTER = (
    "Oddychaj spokojnie... Nic nie musisz...",
    "Ramiona opadają... coraz niżej...",
    "Ciepło rozlewa się powoli... po całym ciele...",
    "Jestem obok... Po prostu słuchaj...",
    "Wdech... i powolny wydech...",
    "Ta chwila jest tylko dla ciebie...",
    "Dłonie są ciężkie... i ciepłe...",
    "Cisza też jest muzyką... posłuchaj...",
)
TYMON_CHATTER = (
    "Powieki są ciężkie... Możesz je zamknąć...",
    "Noc jest długa... Masz dużo czasu...",
    "Oddech zwalnia... sam z siebie...",
    "Wszystko inne poczeka do jutra...",
    "Ciepły koc... cichy deszcz... dobranoc...",
    "Śpij spokojnie... Jestem tu...",
    "Ciało robi się ciężkie... i miękkie...",
    "Każdy wydech zabiera trochę zmęczenia...",
)


def _whisper_host(name: str, voice: str, style: str, label: str, greeting: str,
                  chatter: tuple[str, ...], persona: Persona) -> Host:
    return Host(
        name, voice, style, label, greeting,
        f"{label}... AmbiRadio...",
        jingles=(
            f"{label}... AmbiRadio... {name} jest obok...",
            f"Słuchasz AmbiRadio... {label}...",
            f"AmbiRadio... {label}... oddychaj spokojnie...",
            f"{label}... cicho i blisko... AmbiRadio...",
        ),
        chatter=chatter,
        persona=replace(persona, backstory=f"{persona.backstory} Teraz: {label}."),
    )


def _nina(label: str, greeting: str) -> Host:
    return _whisper_host("Nina", ASMR_FEMALE_VOICE, ASMR_FEMALE_STYLE, label, greeting, NINA_CHATTER, NINA_PERSONA)


def _tymon(label: str, greeting: str) -> Host:
    return _whisper_host("Tymon", ASMR_MALE_VOICE, ASMR_MALE_STYLE, label, greeting, TYMON_CHATTER, TYMON_PERSONA)


CALM_HOSTS: dict[str, Host] = {
    "sen-delta": _tymon("Głęboki Sen", "Tu Tymon... Głęboki Sen... Połóż się wygodnie... Ja już będę cicho..."),
    "sen-theta": _tymon("Senne Fale", "Tu Tymon... Senne Fale... Niech fale niosą cię powoli... w sen..."),
    "asmr-sen": _tymon("ASMR Sen", "Tu Tymon... ASMR Sen... Słyszysz deszcz?... Zamknij oczy... dobranoc..."),
    "spa-kobido": _nina("Kobido", "Tu Nina... Kobido... Twarz się rozluźnia... Oddychaj spokojnie..."),
    "spa-gorace-kamienie": _nina("Gorące Kamienie", "Tu Nina... Gorące Kamienie... Ciepło powoli wchodzi głęboko..."),
    "spa-relaks": _nina("Spa Relaks", "Tu Nina... Spa Relaks... Nic nie musisz... Po prostu bądź..."),
    "asmr-szept": _nina("ASMR Szept", "Tu Nina... ASMR Szept... Jestem blisko... Posłuchaj ciszy..."),
}
