"""Claudia Wow: a catalog station fed by a local model, never recorded by the Lyria recorder."""
from __future__ import annotations

from app.archive import ArchiveRegistry
from app.catalog import CatalogService
from app.db import Database
from app.local_model_stations import CLAUDIA_WOW_ID, LOCAL_MODEL_STATION_IDS
from app.recorder import StationRecorder


def make_catalog(tmp_path):
    archives = ArchiveRegistry(tmp_path / "archive")
    return CatalogService(Database(tmp_path / "db.sqlite"), archives), archives


def test_claudia_wow_is_public_in_spa_group(tmp_path):
    catalog, _ = make_catalog(tmp_path)
    station = next(st for st in catalog.public_catalog()["stations"] if st["id"] == CLAUDIA_WOW_ID)
    assert station["group_id"] == "spa"
    assert station["name"] == "Claudia Wow"
    assert station["enabled"]


def test_lyria_recorder_never_picks_local_model_stations(tmp_path):
    catalog, archives = make_catalog(tmp_path)
    specs = catalog.active_specs()
    assert CLAUDIA_WOW_ID not in specs
    assert specs, "other stations must still be recorded"
    recorder = StationRecorder("k", archives, specs_provider=catalog.active_specs)
    # Even when every other station is busy, the recorder must not fall back to a local-model station.
    assert recorder.pick_station_to_record(exclude=set(specs)) is None


def test_local_model_archive_is_playable(tmp_path):
    _, archives = make_catalog(tmp_path)
    archive = archives.get(CLAUDIA_WOW_ID)
    archive.add_segment(b"OggS-fake", is_live=False)
    path, _is_live = archive.pick_next()
    assert path is not None and path.read_bytes() == b"OggS-fake"
    assert CLAUDIA_WOW_ID in LOCAL_MODEL_STATION_IDS


def test_whisper_techno_stations_are_recorded_in_vocalization_mode(tmp_path):
    from app.recorder import music_generation_config
    from app.whisper_techno import WHISPER_TECHNO_IDS

    catalog, _ = make_catalog(tmp_path)
    public = {st["id"]: st for st in catalog.public_catalog()["stations"]}
    specs = catalog.active_specs()
    for sid in WHISPER_TECHNO_IDS:
        assert public[sid]["group_id"] == "techno-rave"
        assert specs[sid]["vocal"] is True
        assert "melodic synth leads" in specs[sid]["negative"]
        assert music_generation_config(specs[sid])["musicGenerationMode"] == "VOCALIZATION"


def test_approved_classic_stations_and_detroit_priority(tmp_path):
    from app.whisper_techno import CLASSIC_IDS

    catalog, archives = make_catalog(tmp_path)
    specs = catalog.active_specs()
    assert {"timeless-detroit", "timeless-dub-techno", "dnb-rollers-minimal", "lenne-schranz"} <= set(specs)
    for sid in CLASSIC_IDS:
        assert specs[sid].get("vocal") is not True
    assert specs["timeless-detroit"]["record_priority"] == 6
    # Detroit with 50 segments still wins against an empty-ish station holding 10 (50/6 < 10).
    for _ in range(50):
        archives.get("timeless-detroit").add_segment(b"x", is_live=False)
    for sid in specs:
        if sid != "timeless-detroit":
            for _ in range(10):
                archives.get(sid).add_segment(b"x", is_live=False)
    recorder = StationRecorder("k", archives, specs_provider=catalog.active_specs)
    assert recorder.pick_station_to_record() == "timeless-detroit"
