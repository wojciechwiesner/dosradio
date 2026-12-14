"""Background worker that records Lyria RealTime into 30-second Opus segments.

Runs DOSRADIO_RECORDER_SESSIONS parallel sessions (default 1; Google allows ~9-11 per key),
each worker on a different station, always picking the emptiest one, to fill each up to 100 hours.
Encodes raw PCM (48kHz, 16-bit stereo) on the fly via ffmpeg to libopus 96kbps.
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import random
import subprocess
from pathlib import Path

import websockets

from .archive import ArchiveRegistry, TARGET_SEGMENT_SECONDS
from .brainwave_pulse import PulseLayer, pulse_from_dict
from .tone_clean import tone_notch_chain

log = logging.getLogger("dosradio.recorder")
LYRIA_URL = "wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1alpha.GenerativeService.BidiGenerateMusic?key="
BYTES_PER_SECOND = 48000 * 2 * 2  # 48kHz, 16-bit, stereo = 192,000 bytes/sec
TARGET_CHUNK_BYTES = int(TARGET_SEGMENT_SECONDS * BYTES_PER_SECOND)
SEGMENTS_PER_SESSION = 6  # three minutes; a measured 3-minute session held its tone
DEFAULT_RECORDER_CONCURRENCY = 1
# Google allows ~9-11 parallel Lyria sessions per API key (measured 2026-11-05). With GEMINI_API_KEYS the recorder
# spreads workers over the keys, so the cap covers two keys; keep DOSRADIO_RECORDER_SESSIONS <= 9 x number of keys.
MAX_RECORDER_CONCURRENCY = 22
WORKER_START_STAGGER_SECONDS = 3
IDLE_RETRY_SECONDS = 30
ERROR_BACKOFF_SECONDS = 10
BASE_TEMPERATURE = 1.0
TEMPERATURE_JITTER = 0.05

# Prompt dictionary matching src/radio/stations.ts
STATION_SPECS: dict[str, dict] = {
    "dos-groove": {
        "prompt": "minimal deep tech groove, soft dub chords, steady four-on-the-floor kick, focused work music, instrumental",
        "bpm": 122, "density": 0.45, "brightness": 0.45,
    },
    "poranna-kawa": {
        "prompt": "bright uplifting deep house, warm chords, crisp hi-hats, sunny morning groove, instrumental",
        "bpm": 120, "density": 0.55, "brightness": 0.65,
    },
    "lofi-nauka": {
        "prompt": "lo-fi hip hop beat, dusty vinyl crackle, mellow jazzy piano chords, soft boom bap drums, study music, instrumental",
        "bpm": 82, "density": 0.40, "brightness": 0.35,
    },
    "minimal-techno": {
        "prompt": "hypnotic minimal techno, rolling sub bass, tight percussion, subtle dub stabs, deep club groove, instrumental",
        "bpm": 126, "density": 0.55, "brightness": 0.40,
    },
    "trip-hop": {
        "prompt": "trip-hop downtempo, dusty vinyl drums, deep sub bass, moody Rhodes, late evening, instrumental",
        "bpm": 92, "density": 0.40, "brightness": 0.30,
    },
    "nocny-dub": {
        "prompt": "ambient dub, sparse soft percussion, deep warm pads, night drive, instrumental",
        "bpm": 84, "density": 0.25, "brightness": 0.20,
    },
    # New requested stations:
    "liquid-dnb": {
        "prompt": "liquid drum and bass, rolling atmospheric breakbeat, warm deep sub bass, lush soulful pads, smooth liquid vibes, instrumental",
        "bpm": 174, "density": 0.60, "brightness": 0.55,
    },
    "deep-ambient": {
        "prompt": "pure deep ambient soundscape, weightless evolving drone, warm tape texture, gentle meditative space, floating modular chords, instrumental",
        "bpm": 60, "density": 0.20, "brightness": 0.25,
    },
    "micro-house": {
        "prompt": "microhouse, intricate Romanian minimal groove, subtle clicking percussion, delicate warm dub chords, hypnotic low-end roll, instrumental",
        "bpm": 124, "density": 0.50, "brightness": 0.40,
    },
    "deep-tech": {
        "prompt": "deep tech house, rolling deep bassline, steady four-on-the-floor kick, restrained percussion, dark warm groove, instrumental",
        "bpm": 124, "density": 0.50, "brightness": 0.35,
    },
    "dub-techno": {
        "prompt": "dub techno, deep echoing chords, washed out delay, soft kick, spacious hypnotic low end, instrumental",
        "bpm": 122, "density": 0.40, "brightness": 0.30,
    },
    "detroit-techno": {
        "prompt": "detroit techno, machine drum groove, string synth stabs, soulful minor chords, futurist club pulse, instrumental",
        "bpm": 128, "density": 0.55, "brightness": 0.50,
    },
    "deep-house": {
        "prompt": "deep house, warm rounded bass, soft soulful chords, gentle swing hats, late night groove, instrumental",
        "bpm": 122, "density": 0.50, "brightness": 0.45,
    },
    "organic-house": {
        "prompt": "organic house, hand percussion, warm wooden texture, soft tribal groove, earthy deep bass, instrumental",
        "bpm": 120, "density": 0.50, "brightness": 0.45,
    },
    "tech-house": {
        "prompt": "tech house, driving groovy bassline, crisp claps, steady kick, club floor energy, instrumental",
        "bpm": 126, "density": 0.60, "brightness": 0.55,
    },
    "melodic-house": {
        "prompt": "melodic house, long evolving melody, deep warm bass, wide atmospheric pads, uplifting but restrained, instrumental",
        "bpm": 122, "density": 0.55, "brightness": 0.60,
    },
    "progressive-house": {
        "prompt": "progressive house, gradual build, layered synths, rolling bass, wide euphoric peak, instrumental",
        "bpm": 126, "density": 0.60, "brightness": 0.65,
    },
    "drum-and-bass": {
        "prompt": "drum and bass, fast breakbeat, deep rolling sub bass, tight snare, dark energy, instrumental",
        "bpm": 174, "density": 0.70, "brightness": 0.50,
    },
    "trance": {
        "prompt": "trance, bright rolling bassline, supersaw melody, steady kick, euphoric lift, instrumental",
        "bpm": 138, "density": 0.65, "brightness": 0.75,
    },
    "afro-house": {
        "prompt": "afro house, syncopated percussion, warm marimba, deep groovy bass, sunny dancefloor, instrumental",
        "bpm": 122, "density": 0.60, "brightness": 0.60,
    },
    "raw-techno": {
        "prompt": "Raw warehouse techno, 138 BPM, overdriven analog 909 kickdrum, dark industrial rumble sub-bass, metallic percussive loops, sidechained vinyl stabs, hypnotic relentless groove, no melodic synth leads, instrumental",
        "bpm": 138, "density": 0.80, "brightness": 0.35,
    },
    "club-dance": {
        "prompt": "energetic club dance, pumping modern tech house groove, tight groovy bassline, crisp snappy claps, euphoric uplifting vibe, instrumental",
        "bpm": 128, "density": 0.65, "brightness": 0.65,
    },
    "warm-jazz": {
        "prompt": "smooth night jazz lounge, soft brushed drums, acoustic upright bass, mellow Fender Rhodes chords, warm gentle trumpet nuances, instrumental",
        "bpm": 86, "density": 0.45, "brightness": 0.40,
    },
    "stoa": {
        "prompt": "calm contemplative neoclassical ambient, slow solo cello and soft felt piano, warm string drones, sparse and dignified, reflective stoic mood, instrumental",
        "bpm": 66, "density": 0.25, "brightness": 0.3,
    },
    "groove-funk": {
        "prompt": "infectious neo funk groove, bouncy slap bassline, tight rhythm guitar chops, warm vintage clavinet, upbeat soulful strut, instrumental",
        "bpm": 112, "density": 0.65, "brightness": 0.60,
    },
    "stranger-synth": {
        "prompt": "1980s retro dark analog synthwave soundtrack, Stranger Things style pulsing Roland Juno-60 arpeggio, warm Moog sub bass, vintage Prophet-5 pads, nocturnal mystery tension, instrumental",
        "bpm": 108, "density": 0.50, "brightness": 0.42,
    },
    "muzyka-filmowa": {
        "prompt": "epic cinematic film score, sweeping orchestral strings, noble French horns, felt piano motif, Hans Zimmer and Johann Johannsson inspired emotional soundstage, wide dynamic atmosphere, instrumental",
        "bpm": 76, "density": 0.45, "brightness": 0.45,
    },
    "cyber-noir": {
        "prompt": "Blade Runner inspired futuristic neo-noir soundtrack, Vangelis CS-80 brass swells, rain-soaked ambient pads, slow deep electronic pulse, moody sci-fi horizon, instrumental",
        "bpm": 72, "density": 0.35, "brightness": 0.35,
    },
    "muzyka-klasyczna": {
        "prompt": "refined classical chamber music, expressive string quartet, warm concert grand piano, lyrical cello counterpoint, natural concert hall acoustics, instrumental",
        "bpm": 72, "density": 0.35, "brightness": 0.45,
    },
    "instrumentalna-akustyczna": {
        "prompt": "intimate acoustic instrumental, warm fingerstyle steel-string and nylon guitar, upright double bass, delicate brushed percussion, organic wooden studio warmth, instrumental",
        "bpm": 88, "density": 0.38, "brightness": 0.50,
    },
    "etno-world": {
        "prompt": "organic ethno world fusion, hypnotic handpan and oud melodies, warm talking drum and frame drum groove, desert duduk phrases, earthy global acoustic textures, instrumental",
        "bpm": 96, "density": 0.48, "brightness": 0.48,
    },
    "slowianski-folk": {
        "prompt": "modern Slavic and Carpathian acoustic folk instrumental, lyrical fiddle, warm acoustic guitar, wooden flute, gentle frame drum pulse, misty mountain twilight mood, instrumental",
        "bpm": 94, "density": 0.45, "brightness": 0.50,
    },
}

from .catalog_extra import EXTRA_RECORDER_SPECS  # noqa: E402
from .kids import KIDS_RECORDER_SPECS, negative_prompt_for  # noqa: E402

STATION_SPECS.update(EXTRA_RECORDER_SPECS)
STATION_SPECS.update(KIDS_RECORDER_SPECS)  # "Dla dzieci": gentle instrumental, own negative prompt

from .popular_genres import POPULAR_RECORDER_SPECS  # noqa: E402

from .vocal_stations import VOCAL_RECORDER_SPECS  # noqa: E402

STATION_SPECS.update(POPULAR_RECORDER_SPECS)  # "Popularne Gatunki": own negative prompt, some with wordless vocals
STATION_SPECS.update(VOCAL_RECORDER_SPECS)  # "Wokale i Klimaty": every station in VOCALIZATION mode

from .calm_stations import CALM_RECORDER_SPECS  # noqa: E402

STATION_SPECS.update(CALM_RECORDER_SPECS)  # "Sen" and "Masaż i Spa": one key, muted drums, optional pulse layer


def recorder_concurrency_from_env() -> int:
    """Parallel Lyria sessions from DOSRADIO_RECORDER_SESSIONS, clamped to 1..MAX_RECORDER_CONCURRENCY."""
    raw = os.environ.get("DOSRADIO_RECORDER_SESSIONS", "").strip()
    try:
        value = int(raw) if raw else DEFAULT_RECORDER_CONCURRENCY
    except ValueError:
        log.warning("Invalid DOSRADIO_RECORDER_SESSIONS=%r, using %d", raw, DEFAULT_RECORDER_CONCURRENCY)
        value = DEFAULT_RECORDER_CONCURRENCY
    return min(max(value, 1), MAX_RECORDER_CONCURRENCY)


def music_generation_config(spec: dict) -> dict:
    """Lyria config for one recording session; vocal stations add wordless vocals (VOCALIZATION mode)."""
    config = {
        "bpm": spec["bpm"],
        "density": spec["density"],
        "brightness": spec["brightness"],
        "guidance": 4.0,
        "temperature": session_temperature(),
    }
    if spec.get("vocal"):
        config["musicGenerationMode"] = "VOCALIZATION"
    if spec.get("scale"):
        config["scale"] = spec["scale"]  # calm stations: every note in one consonant key
    if spec.get("mute_drums"):
        config["muteDrums"] = True
    return config


def pulse_layer_for(spec: dict) -> PulseLayer | None:
    """Isochronic/binaural layer for stations that enable one; a broken config only logs and records without it."""
    try:
        pulse_spec = pulse_from_dict(spec.get("pulse"))
    except (TypeError, ValueError) as error:
        log.warning("pulse layer skipped: %s", error)
        return None
    return PulseLayer(pulse_spec) if pulse_spec else None


def session_temperature() -> float:
    """Slightly different temperature per Lyria session, so consecutive sessions do not sound cloned."""
    jitter = round(random.uniform(-TEMPERATURE_JITTER, TEMPERATURE_JITTER), 3)
    jitter = max(-TEMPERATURE_JITTER, min(TEMPERATURE_JITTER, jitter))  # rounding must not leave the band
    return BASE_TEMPERATURE + jitter


FADE_SECONDS = 0.5  # only at a session boundary, where two recordings meet


def encode_pcm_to_opus(pcm_bytes: bytes, rate: int = 48000, channels: int = 2, bitrate: str = "96k", fade_in: bool = False, fade_out: bool = False) -> bytes:
    """Encode raw interleaved PCM (s16le) to OGG/Opus using ffmpeg, notching steady tones first."""
    notches = tone_notch_chain(pcm_bytes, channels, rate)
    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "error",
        "-f", "s16le", "-ar", str(rate), "-ac", str(channels),
        "-i", "pipe:0",
    ]
    filters = []
    if fade_in:
        filters.append(f"afade=t=in:d={FADE_SECONDS}")
    if fade_out:
        filters.append(f"afade=t=out:d={FADE_SECONDS}")
    if notches:
        filters.append(notches)
    if filters:
        cmd += ["-af", ",".join(filters)]
    cmd += [
        "-c:a", "libopus", "-b:a", bitrate, "-vbr", "on",
        "-f", "ogg", "pipe:1",
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    stdout, stderr = proc.communicate(pcm_bytes)
    if proc.returncode != 0 or not stdout:
        raise RuntimeError(f"ffmpeg failed (exit {proc.returncode}): {stderr.decode()[:200]}")
    return stdout


class StationRecorder:
    def __init__(
        self,
        api_key: str,
        archives: ArchiveRegistry,
        specs_provider=None,
        on_segment_recorded=None,
        concurrency: int | None = None,
        api_keys: list[str] | None = None,
    ) -> None:
        self.concurrency = max(1, concurrency if concurrency is not None else recorder_concurrency_from_env())
        self.active_stations: set[str] = set()
        self.session_failures = 0
        self.api_key = api_key
        # Each Google project has its own Lyria quota; worker i uses keys[i % len(keys)] so sessions spread evenly.
        self.api_keys: list[str] = [k for k in (api_keys or []) if k] or [api_key]
        self.archives = archives
        self.specs_provider = specs_provider
        self.on_segment_recorded = on_segment_recorded
        self.running = False
        self.current_station: str | None = None
        self.total_recorded_segments = 0

    def _active_specs(self) -> dict[str, dict]:
        if self.specs_provider is not None:
            try:
                dynamic = self.specs_provider()
                if dynamic:
                    return dynamic
            except Exception as err:
                log.warning("Catalog specs_provider failed, falling back to static specs: %s", err)
        return STATION_SPECS

    def pick_station_to_record(self, exclude: set[str] | None = None) -> str | None:
        """Prioritise stations with the fewest recorded segments, skipping `exclude`.

        A spec may carry `record_priority` (default 1): the segment count is divided by it, so a station with
        priority 4 keeps getting sessions until it holds four times as much as the others.
        Returns None when every station is already being recorded by another worker.
        """
        specs = self._active_specs()
        stats = []
        for sid in specs:
            if exclude and sid in exclude:
                continue
            arch = self.archives.get(sid)
            priority = max(float(specs[sid].get("record_priority", 1) or 1), 0.01)
            stats.append((len(arch.list_segments()) / priority, sid))
        if not stats:
            return None
        stats.sort()
        return stats[0][1]

    async def record_loop(self) -> None:
        """Run `self.concurrency` recorder workers, each holding one Lyria session on its own station."""
        self.running = True
        log.info("Starting AmbiRadio recorder: %d parallel session(s), %d stations",
                 self.concurrency, len(self._active_specs()))
        workers = []
        for index in range(self.concurrency):
            workers.append(asyncio.create_task(self._worker_loop(index)))
            await asyncio.sleep(WORKER_START_STAGGER_SECONDS)  # do not open all sockets in the same instant
        await asyncio.gather(*workers)

    async def _worker_loop(self, index: int) -> None:
        while self.running:
            specs = self._active_specs()
            station_id = self.pick_station_to_record(exclude=self.active_stations)
            if station_id is None:
                await asyncio.sleep(IDLE_RETRY_SECONDS)
                continue
            self.active_stations.add(station_id)  # claimed synchronously: no await between pick and add
            self.current_station = station_id
            spec = specs.get(station_id) or STATION_SPECS[station_id]
            log.info("[worker %d] Recording station %s (prompt: %s...)", index, station_id, spec["prompt"][:40])
            try:
                await self.record_session(station_id, spec, api_key=self.api_keys[index % len(self.api_keys)])
            except Exception as error:
                self.session_failures += 1
                log.warning("[worker %d] Recorder session for %s failed: %s; backing off %ds",
                            index, station_id, error, ERROR_BACKOFF_SECONDS)
                await asyncio.sleep(ERROR_BACKOFF_SECONDS)
            finally:
                self.active_stations.discard(station_id)
            await asyncio.sleep(2)

    async def record_session(self, station_id: str, spec: dict, num_segments: int = SEGMENTS_PER_SESSION,
                             api_key: str | None = None) -> None:
        arch = self.archives.get(station_id)
        url = LYRIA_URL + (api_key or self.api_key)
        async with websockets.connect(url, max_size=None, open_timeout=20) as ws:
            await ws.send(json.dumps({"setup": {"model": "models/lyria-realtime-exp"}}))
            prompts = [{"text": spec["prompt"], "weight": 1.3}]
            if spec.get("blend"):
                prompts.append({"text": spec["blend"], "weight": 0.9})
            prompts.append({"text": negative_prompt_for(station_id, spec), "weight": 0.25})
            await ws.send(json.dumps({"clientContent": {"weightedPrompts": prompts}}))
            await ws.send(json.dumps({"musicGenerationConfig": music_generation_config(spec)}))
            await ws.send(json.dumps({"playbackControl": "PLAY"}))

            pcm_buffer = bytearray()
            pulse = pulse_layer_for(spec)  # phase-continuous across the whole session
            segments_saved = 0
            while segments_saved < num_segments and self.running:
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=25)
                except asyncio.TimeoutError:
                    log.warning("Timeout waiting for Lyria chunk")
                    break
                msg = json.loads(raw)
                for chunk in msg.get("serverContent", {}).get("audioChunks", []):
                    pcm_buffer.extend(base64.b64decode(chunk["data"]))
                    if len(pcm_buffer) >= TARGET_CHUNK_BYTES:
                        slice_bytes = bytes(pcm_buffer[:TARGET_CHUNK_BYTES])
                        del pcm_buffer[:TARGET_CHUNK_BYTES]
                        if pulse is not None:
                            slice_bytes = await asyncio.to_thread(pulse.mix, slice_bytes)
                        # Encode to Opus off the event loop: no edge fades, the live mix engine handles transitions
                        opus_data = await asyncio.to_thread(
                            encode_pcm_to_opus, slice_bytes,
                            fade_in=False,
                            fade_out=False,
                        )
                        arch.add_segment(opus_data, is_live=True)
                        segments_saved += 1
                        self.total_recorded_segments += 1
                        if self.on_segment_recorded is not None:
                            try:
                                self.on_segment_recorded(station_id, float(TARGET_SEGMENT_SECONDS))
                            except Exception:
                                pass
                        log.info("[%s] Saved segment #%d (total %s: %.2f h)",
                                 station_id, segments_saved, station_id, arch.total_hours())
