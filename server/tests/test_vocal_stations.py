"""Vocal group "Wokale i Klimaty": seeded catalog, VOCALIZATION mode, vocal-friendly negatives, hosts."""

from __future__ import annotations

from pathlib import Path

from app.catalog import CatalogService
from app.db import Database
from app.hosts import BORROWED_HOSTS, HOSTS, host_for
from app.kids import KIDS_STATION_IDS, negative_prompt_for
from app.recorder import STATION_SPECS, music_generation_config
from app.vocal_stations import VOCAL_BUILTIN_STATIONS, VOCAL_GROUP_ID, VOCAL_STATION_IDS

REQUESTED = {"dreamy-chmury", "rap-flow", "eurodance-90s"}


def test_vocal_group_and_stations_are_public(tmp_path: Path) -> None:
    pub = CatalogService(Database(tmp_path / "dosradio.db")).public_catalog()
    assert VOCAL_GROUP_ID in {g["id"] for g in pub["groups"]}
    public_ids = {s["id"] for s in pub["stations"] if s["group_id"] == VOCAL_GROUP_ID}
    assert public_ids == VOCAL_STATION_IDS
    assert REQUESTED <= public_ids and len(public_ids) == 7


def test_every_vocal_station_runs_vocalization_without_a_no_vocals_negative(tmp_path: Path) -> None:
    specs = CatalogService(Database(tmp_path / "dosradio.db")).active_specs()
    for sid in VOCAL_STATION_IDS:
        spec = specs[sid]
        assert spec["vocal"] is True, sid
        negatives = spec["negative"].split(", ")
        assert "vocals" not in negatives and "singing" not in negatives, sid
        assert not spec["prompt"].rstrip().endswith("instrumental"), sid
        assert "vocal" in spec["prompt"].lower() or "rap" in spec["prompt"].lower(), sid
        assert music_generation_config(STATION_SPECS[sid])["musicGenerationMode"] == "VOCALIZATION"
        assert negative_prompt_for(sid, STATION_SPECS[sid]) == spec["negative"]


def test_eurodance_tempo_and_hard_dance_untouched() -> None:
    by_id = {st["id"]: st for st in VOCAL_BUILTIN_STATIONS}
    assert 130 <= by_id["eurodance-90s"]["bpm"] <= 140
    assert "hard-dance" in STATION_SPECS  # the original station keeps its id
    assert "rap" in by_id["rap-flow"]["prompt"].lower()
    for st in VOCAL_BUILTIN_STATIONS:
        assert len(st["tagline"]) <= 70
        assert 0.05 <= st["density"] <= 0.95 and 0.05 <= st["brightness"] <= 0.95


def test_kids_stations_stay_vocal_free() -> None:
    assert not VOCAL_STATION_IDS & KIDS_STATION_IDS
    for sid in KIDS_STATION_IDS:
        assert "vocals" in negative_prompt_for(sid, STATION_SPECS[sid])
        assert "musicGenerationMode" not in music_generation_config(STATION_SPECS[sid])


def test_vocal_stations_have_real_host_voices() -> None:
    for sid in VOCAL_STATION_IDS:
        donor, label = BORROWED_HOSTS[sid]
        assert donor in HOSTS
        assert label in host_for(sid).greeting


def test_vocal_station_never_streams_a_donor_genre(tmp_path: Path) -> None:
    from app.archive import ArchiveRegistry
    from app.stream import _playable_archive_for

    registry = ArchiveRegistry(tmp_path / "archive")
    registry.get("raw-techno").add_segment(b"OggS-fake", is_live=False)
    assert _playable_archive_for(registry, "hard-dance-vocal") is None
