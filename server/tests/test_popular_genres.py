"""Popular genres group: seeded catalog, recorder specs with own negatives, vocal mode, borrowed hosts."""

from __future__ import annotations

from pathlib import Path

from app.catalog import CatalogService
from app.db import Database
from app.hosts import BORROWED_HOSTS, HOSTS, host_for
from app.kids import negative_prompt_for
from app.popular_genres import POPULAR_BUILTIN_STATIONS, POPULAR_GROUP_ID, POPULAR_STATION_IDS
from app.recorder import STATION_SPECS, music_generation_config

VOCAL_STATIONS = {"trap-rnb-noc", "nu-disco-parkiet"}


def test_popular_group_and_all_eleven_stations_are_public(tmp_path: Path) -> None:
    store = CatalogService(Database(tmp_path / "dosradio.db"))
    pub = store.public_catalog()
    groups = {g["id"]: g for g in pub["groups"]}
    assert POPULAR_GROUP_ID in groups
    public_ids = {s["id"] for s in pub["stations"] if s["group_id"] == POPULAR_GROUP_ID}
    assert public_ids == POPULAR_STATION_IDS
    assert len(public_ids) == 11


def test_active_specs_carry_negative_and_vocal_flag(tmp_path: Path) -> None:
    specs = CatalogService(Database(tmp_path / "dosradio.db")).active_specs()
    for sid in POPULAR_STATION_IDS:
        assert specs[sid]["negative"], sid
        assert specs[sid]["vocal"] is (sid in VOCAL_STATIONS), sid
    # Vocal stations must not tell Lyria "no vocals"; instrumental ones must.
    for sid in VOCAL_STATIONS:
        assert "vocals" not in specs[sid]["negative"].split(", ")
        assert "wordless" in specs[sid]["prompt"]
    for sid in POPULAR_STATION_IDS - VOCAL_STATIONS:
        assert "vocals" in specs[sid]["negative"], sid


def test_recorder_specs_and_vocalization_config() -> None:
    for st in POPULAR_BUILTIN_STATIONS:
        assert st["id"] in STATION_SPECS
        assert 60 <= st["bpm"] <= 190
        assert 0.05 <= st["density"] <= 0.95 and 0.05 <= st["brightness"] <= 0.95
        assert len(st["tagline"]) <= 70
        assert negative_prompt_for(st["id"], STATION_SPECS[st["id"]]) == st["negative"]
    vocal_cfg = music_generation_config(STATION_SPECS["trap-rnb-noc"])
    assert vocal_cfg["musicGenerationMode"] == "VOCALIZATION"
    plain_cfg = music_generation_config(STATION_SPECS["boom-bap-bity"])
    assert "musicGenerationMode" not in plain_cfg
    assert plain_cfg["bpm"] == 90 and plain_cfg["guidance"] == 4.0


def test_every_popular_station_has_a_real_host_voice() -> None:
    for sid in POPULAR_STATION_IDS:
        donor, label = BORROWED_HOSTS[sid]
        assert donor in HOSTS
        host = host_for(sid)
        assert label in host.greeting


def test_popular_station_never_streams_a_donor_genre(tmp_path: Path) -> None:
    from app.archive import ArchiveRegistry
    from app.stream import _playable_archive_for

    registry = ArchiveRegistry(tmp_path / "archive")
    registry.get("raw-techno").add_segment(b"OggS-fake", is_live=False)  # donor of rock-klasyka
    registry.get("raw-techno").add_segment(b"OggS-fake", is_live=False)  # donor of a techno station
    assert _playable_archive_for(registry, "rock-klasyka") is None
    assert _playable_archive_for(registry, "tekk") is registry.get("raw-techno")
    registry.get("rock-klasyka").add_segment(b"OggS-fake", is_live=False)
    assert _playable_archive_for(registry, "rock-klasyka") is registry.get("rock-klasyka")
