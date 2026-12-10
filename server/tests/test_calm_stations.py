"""Sleep and spa groups: one consonant key, muted drums, pulse layer tuned to the key root, whispering hosts."""

from __future__ import annotations

import base64
import json
import math
from pathlib import Path

import numpy as np
import pytest
import websockets

from app import recorder
from app.archive import ArchiveRegistry
from app.brainwave_pulse import PulseLayer, measure_isochronic_rate, note_hz
from app.asmr_voice import ASMR_STYLES
from app.calm_stations import (
    ASMR_STATION_IDS, CALM_BUILTIN_STATIONS, CALM_STATION_IDS, SLEEP_GROUP_ID, SPA_GROUP_ID,
)
from app.catalog import CatalogService
from app.db import Database
from app.hosts import BORROWED_HOSTS, host_for
from app.recorder import STATION_SPECS, StationRecorder, music_generation_config, pulse_layer_for
from app.tone_clean import BAND_LOW_HZ

RATE = 48000
FRAME_BYTES = 4  # 16-bit stereo
SCALE_ROOTS = {
    "A_MAJOR_G_FLAT_MINOR": "A", "D_MAJOR_B_MINOR": "D", "F_MAJOR_D_MINOR": "F",
    "C_MAJOR_A_MINOR": "C", "G_MAJOR_E_MINOR": "G", "B_FLAT_MAJOR_G_MINOR": "Bb",
}


def test_both_groups_and_all_stations_are_public(tmp_path: Path) -> None:
    pub = CatalogService(Database(tmp_path / "dosradio.db")).public_catalog()
    groups = {g["id"] for g in pub["groups"]}
    assert {SLEEP_GROUP_ID, SPA_GROUP_ID} <= groups
    by_group = {gid: {s["id"] for s in pub["stations"] if s["group_id"] == gid} for gid in (SLEEP_GROUP_ID, SPA_GROUP_ID)}
    assert by_group[SLEEP_GROUP_ID] == {"sen-delta", "sen-theta", "asmr-sen"}
    assert by_group[SPA_GROUP_ID] == {"spa-kobido", "spa-gorace-kamienie", "spa-relaks", "asmr-szept", "claudia-wow"}
    assert ASMR_STATION_IDS <= CALM_STATION_IDS


def test_active_specs_carry_key_muted_drums_and_pulse(tmp_path: Path) -> None:
    specs = CatalogService(Database(tmp_path / "dosradio.db")).active_specs()
    for sid in CALM_STATION_IDS:
        spec = specs[sid]
        assert spec["scale"] in SCALE_ROOTS, sid
        assert spec["mute_drums"] is True
        assert spec["pulse"]["carrier_hz"] > 0
        for banned in ("vocals", "drums", "dissonance", "sudden transients"):
            assert banned in spec["negative"], (sid, banned)
        assert "no dissonance" in spec["prompt"] and "no vocals" in spec["prompt"]
        assert not spec.get("vocal")


def test_lyria_config_locks_the_key_and_mutes_drums() -> None:
    for sid in CALM_STATION_IDS:
        config = music_generation_config(STATION_SPECS[sid])
        assert config["scale"] == STATION_SPECS[sid]["scale"]
        assert config["muteDrums"] is True
        assert "musicGenerationMode" not in config
        assert 60 <= config["bpm"] <= 70 and config["density"] <= 0.25
    plain = music_generation_config(STATION_SPECS["dos-groove"])
    assert "scale" not in plain and "muteDrums" not in plain


def test_pulse_carrier_is_the_key_root_below_the_notch_band() -> None:
    for st in CALM_BUILTIN_STATIONS:
        root = SCALE_ROOTS[st["scale"]]
        carrier = st["pulse"]["carrier_hz"]
        assert carrier < BAND_LOW_HZ, st["id"]
        assert any(math.isclose(carrier, note_hz(root, octave), abs_tol=0.01) for octave in (1, 2, 3)), st["id"]


def test_sleep_pulse_is_on_in_delta_theta_and_spa_alpha_is_off_by_default() -> None:
    by_id = {st["id"]: st["pulse"] for st in CALM_BUILTIN_STATIONS}
    assert by_id["sen-delta"]["enabled"] and 0.5 <= by_id["sen-delta"]["beat_hz"] < 4
    assert by_id["sen-theta"]["enabled"] and 4 <= by_id["sen-theta"]["beat_hz"] < 8
    for sid in ("spa-kobido", "spa-gorace-kamienie", "spa-relaks", "asmr-szept"):
        assert not by_id[sid]["enabled"], sid
        assert 8 <= by_id[sid]["beat_hz"] <= 10, sid
    for pulse in by_id.values():
        assert pulse["level_db"] <= -32  # well under the music


def test_pulse_layer_for_builds_only_enabled_and_valid_layers() -> None:
    assert isinstance(pulse_layer_for(STATION_SPECS["sen-delta"]), PulseLayer)
    assert pulse_layer_for(STATION_SPECS["spa-kobido"]) is None
    assert pulse_layer_for(STATION_SPECS["dos-groove"]) is None
    broken = {**STATION_SPECS["sen-delta"], "pulse": {**STATION_SPECS["sen-delta"]["pulse"], "carrier_hz": 900.0}}
    assert pulse_layer_for(broken) is None  # a carrier in the notch band would be removed: record without it


class _SilentLyria:
    def __init__(self, chunk_bytes: int) -> None:
        self.sent: list[dict] = []
        self._chunk = base64.b64encode(bytes(chunk_bytes)).decode()

    async def __aenter__(self) -> "_SilentLyria":
        return self

    async def __aexit__(self, *exc: object) -> bool:
        return False

    async def send(self, message: str) -> None:
        self.sent.append(json.loads(message))

    async def recv(self) -> str:
        return json.dumps({"serverContent": {"audioChunks": [{"data": self._chunk}]}})


async def _record(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, spec: dict) -> tuple[list[bytes], _SilentLyria]:
    chunk = RATE * FRAME_BYTES * 4  # 4 s of silence from "Lyria"
    socket = _SilentLyria(chunk)
    saved: list[bytes] = []
    monkeypatch.setattr(websockets, "connect", lambda url, **kwargs: socket)
    monkeypatch.setattr(recorder, "TARGET_CHUNK_BYTES", chunk)
    monkeypatch.setattr(recorder, "encode_pcm_to_opus", lambda pcm, **kw: saved.append(pcm) or b"OggS")
    rec = StationRecorder("test-key", ArchiveRegistry(tmp_path))
    rec.running = True
    await rec.record_session("sen-delta", spec, num_segments=2)
    return saved, socket


@pytest.mark.anyio
async def test_session_mixes_the_pulse_before_encoding(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    spec = {**STATION_SPECS["sen-delta"], "pulse": {**STATION_SPECS["sen-delta"]["pulse"], "fade_in_s": 0.0}}
    saved, socket = await _record(monkeypatch, tmp_path, spec)
    config = next(msg["musicGenerationConfig"] for msg in socket.sent if "musicGenerationConfig" in msg)
    assert config["scale"] == "A_MAJOR_G_FLAT_MINOR" and config["muteDrums"] is True
    pcm = b"".join(saved)
    assert np.abs(np.frombuffer(pcm, dtype="<i2")).max() > 0
    rate = measure_isochronic_rate(pcm, RATE, 2, spec["pulse"]["carrier_hz"])
    assert abs(rate - spec["pulse"]["beat_hz"]) < 0.1


@pytest.mark.anyio
async def test_session_without_pulse_leaves_the_music_untouched(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    saved, _ = await _record(monkeypatch, tmp_path, STATION_SPECS["spa-kobido"])
    assert np.abs(np.frombuffer(b"".join(saved), dtype="<i2")).max() == 0


def test_every_calm_station_has_its_own_whispering_host(tmp_path: Path) -> None:
    pub = CatalogService(Database(tmp_path / "dosradio.db")).public_catalog()
    catalog_hosts = {s["id"]: s["host"] for s in pub["stations"]}
    for st in CALM_BUILTIN_STATIONS:
        host = host_for(st["id"])
        assert st["id"] not in BORROWED_HOSTS  # never another genre's archive or voice
        assert host.style in ASMR_STYLES
        assert host.name == catalog_hosts[st["id"]] == st["host"]
        assert st["name"] in host.greeting and "..." in host.greeting
    assert host_for("sen-delta").name == "Tymon" and host_for("asmr-szept").name == "Nina"
    assert host_for("deep-ambient").style not in ASMR_STYLES  # Ida keeps her own voice


def test_calm_station_never_streams_a_donor_archive(tmp_path: Path) -> None:
    from app.stream import _playable_archive_for

    registry = ArchiveRegistry(tmp_path / "archive")
    registry.get("deep-ambient").add_segment(b"OggS-fake", is_live=False)
    assert _playable_archive_for(registry, "sen-delta") is None
