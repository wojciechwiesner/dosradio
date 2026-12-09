"""Kids stations ("Dla dzieci") and the bedtime story generator ("Bajka na dobranoc").

No network: Gemini chat and TTS are replaced by fakes; the Lyria socket is faked as in test_recorder.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

from app.hosts import HOSTS as _ALL_HOSTS  # noqa: F401  (loads hosts before kids_hosts)
from app.kids_hosts import KIDS_VOICE
from test_plus import client  # noqa: F401  (fixture: fresh app on a scratch data dir)

STORY_URL = "/radio-api/kids/story"
KIDS_IDS = ("dzieci-zabawa", "dzieci-przygoda", "dzieci-usypianki")
REQUIRED_NEGATIVE = "vocals, singing, harsh noise, distortion, aggressive drums, scary"
TINY_WAV = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 20


def story_reply(title: str = "Smok, który szukał snu") -> str:
    return json.dumps({
        "title": title,
        "paragraphs": [
            "Dawno temu, w cichym zielonym lesie, mieszkał mały smok o imieniu Pufek.",
            "Pufek lubił liczyć gwiazdy i słuchać, jak wiatr szumi w liściach starego dębu.",
            "Pewnego wieczoru spotkał sowę, która nauczyła go, jak oddychać powoli i spokojnie.",
            "Pufek przytulił swoją miękką poduszkę z mchu, ziewnął cichutko i zamknął oczy. Dobranoc.",
        ],
    }, ensure_ascii=False)


@pytest.fixture()
def fake_story(client, monkeypatch):  # noqa: F811
    """Records every prompt and TTS call; the story text comes from story_reply()."""
    from app.main import gemini
    calls: dict = {"prompts": [], "speak": [], "fail_chat": False}

    async def fake_chat(prompt: str) -> str:
        calls["prompts"].append(prompt)
        if calls["fail_chat"]:
            raise RuntimeError("gemini down")
        return story_reply()

    async def fake_speak(text: str, voice: str, style: str = "") -> bytes:
        calls["speak"].append((text, voice))
        return TINY_WAV

    monkeypatch.setattr(gemini, "chat", fake_chat)
    monkeypatch.setattr(gemini, "speak", fake_speak)
    return calls


def _register(client, monkeypatch, email: str, *, plus: bool) -> None:  # noqa: F811
    from app import mailer
    from app.main import db
    monkeypatch.setattr(mailer, "send_verification_email", lambda *a, **k: None)
    client.post("/radio-api/register", json={"email": email, "password": "dlugiehaslo1"})
    with db.connect() as conn:
        conn.execute("UPDATE users SET email_verified = 1, plan = ?, plus_until = NULL WHERE email = ?",
                     ("plus" if plus else "free", email))
    client.post("/radio-api/login", json={"email": email, "password": "dlugiehaslo1"})
    assert client.get("/radio-api/me").json()["plus"] is plus


# --- stations, recorder, catalog ------------------------------------------------------------

def test_kids_group_and_stations_are_seeded_in_the_catalog(client):  # noqa: F811
    from app.main import catalog
    groups = {g["id"]: g for g in catalog.list_groups()}
    assert groups["dzieci"]["name"] == "Dla dzieci"
    stations = {s["id"]: s for s in catalog.list_stations(group_id="dzieci")}
    assert set(stations) == set(KIDS_IDS)
    assert stations["dzieci-zabawa"]["name"] == "Wesoła zabawa"
    assert stations["dzieci-zabawa"]["bpm"] == 110
    assert stations["dzieci-zabawa"]["density"] == 0.45 and stations["dzieci-zabawa"]["brightness"] == 0.7
    assert stations["dzieci-przygoda"]["bpm"] == 96
    lull = stations["dzieci-usypianki"]
    assert 60 <= lull["bpm"] <= 66 and lull["density"] == 0.2 and lull["brightness"] == 0.3
    assert "no percussion" in lull["prompt"]
    assert all(s["host"] == "Zosia" for s in stations.values())


def test_kids_specs_reach_the_recorder_with_their_own_negative_prompt(client):  # noqa: F811
    from app.main import catalog
    from app.recorder import STATION_SPECS
    specs = catalog.active_specs()
    for sid in KIDS_IDS:
        assert sid in STATION_SPECS
        assert REQUIRED_NEGATIVE in specs[sid]["negative"]
    assert "percussion" in specs["dzieci-usypianki"]["negative"]
    assert "negative" not in specs["dos-groove"]  # adult stations keep the default


def test_recorder_picks_an_empty_kids_station(tmp_path):
    from app.archive import ArchiveRegistry
    from app.recorder import STATION_SPECS, StationRecorder
    archives = ArchiveRegistry(tmp_path / "archive")
    for sid in STATION_SPECS:
        if sid not in KIDS_IDS:
            archives.get(sid).add_segment(b"OggS", is_live=True)
    rec = StationRecorder("k", archives)
    assert rec.pick_station_to_record() in KIDS_IDS


@pytest.mark.anyio
async def test_recorder_sends_the_kids_negative_prompt(tmp_path, monkeypatch):
    import base64

    import websockets

    from app import recorder
    from app.archive import ArchiveRegistry
    from app.recorder import STATION_SPECS, StationRecorder

    class Sock:
        sent: list = []

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def send(self, message):
            self.sent.append(json.loads(message))

        async def recv(self):
            return json.dumps({"serverContent": {"audioChunks": [{"data": base64.b64encode(bytes(8)).decode()}]}})

    sock = Sock()
    monkeypatch.setattr(websockets, "connect", lambda url, **kw: sock)
    monkeypatch.setattr(recorder, "TARGET_CHUNK_BYTES", 8)
    monkeypatch.setattr(recorder, "encode_pcm_to_opus", lambda pcm, **kw: pcm)
    rec = StationRecorder("k", ArchiveRegistry(tmp_path / "a"))
    await rec.record_session("dzieci-usypianki", STATION_SPECS["dzieci-usypianki"], num_segments=1)
    prompts = next(m["clientContent"]["weightedPrompts"] for m in sock.sent if "clientContent" in m)
    assert prompts[-1]["text"].startswith(REQUIRED_NEGATIVE)
    assert "percussion" in prompts[-1]["text"]


# --- host, news, ads, comments --------------------------------------------------------------

def test_kids_host_is_warm_calm_and_kid_safe():
    from app.hosts import HOSTS, host_for
    for sid in KIDS_IDS:
        host = host_for(sid)
        assert sid in HOSTS
        assert host.name == "Zosia" and host.voice == KIDS_VOICE
        lines = (host.greeting, host.jingle, *host.jingles, *host.chatter)
        assert all(len(line.split()) <= 30 for line in lines)
        joined = " ".join(lines).lower()
        for banned in ("wiadomo", "reklam", "promocj", "http", "www"):
            assert banned not in joined


def test_kids_link_prompt_has_kids_rules_and_no_news():
    from app.comments import build_link_prompt
    from app.hosts import host_for
    from app.kids import KIDS_HOST_RULES
    prompt = build_link_prompt(host_for("dzieci-zabawa"), [], 0.0, "Wybory w Sejmie", kids=True)
    assert KIDS_HOST_RULES in prompt
    assert "Wybory" not in prompt and "serwisie informacyjnym" not in prompt
    adult = build_link_prompt(host_for("dos-groove"), [], 0.0, "Wybory w Sejmie")
    assert "Wybory w Sejmie" in adult and KIDS_HOST_RULES not in adult


@pytest.mark.anyio
async def test_kids_breaks_never_read_comments_or_headlines(tmp_path):
    from app.comments import CommentService
    from app.db import Database
    seen: list[str] = []

    async def generate(prompt: str, feature: str) -> str:
        seen.append(prompt)
        return "Klaśnij dwa razy w dłonie. Gramy dalej."

    service = CommentService(Database(tmp_path / "d.db"), generate=generate, headline=lambda: "Wielka afera polityczna")
    called = {"pending": 0}
    service._best_pending = lambda sid: called.__setitem__("pending", called["pending"] + 1)  # type: ignore[method-assign]
    brk = await service.next_break("dzieci-zabawa")
    assert brk is not None
    assert called["pending"] == 0  # no listener comment considered
    assert seen and "afera" not in seen[0]


def test_kids_station_skips_spots_even_for_guests(client):  # noqa: F811
    spot = client.get("/radio-api/social/spot", params={"station": "dzieci-usypianki"}).json()
    assert spot["skip"] is True and spot["tier"] == "kids"
    adult = client.get("/radio-api/social/spot", params={"station": "dos-groove"}).json()
    assert adult["skip"] is False  # a guest on an adult station still hears the promo


def test_news_clips_refused_on_kids_stations(client):  # noqa: F811
    assert client.get("/radio-api/intro.wav", params={"time": "19:30", "station": "dzieci-zabawa", "kind": "flash"}).status_code == 404
    assert client.get("/radio-api/teaser.wav", params={"story": "x", "station": "dzieci-przygoda"}).status_code in (404,)
    assert client.get("/radio-api/weather.wav", params={"city": "Wrocław", "station": "dzieci-usypianki"}).status_code == 404


# --- story endpoint: validation ---------------------------------------------------------------

@pytest.mark.parametrize("body", [
    {"hero": "x" * 41},
    {"place": "y" * 41},
    {"theme": "z" * 41},
    {"child_name": "Ola" * 14},
    {"minutes": 4},
])
def test_story_rejects_bad_input(client, fake_story, body):  # noqa: F811
    response = client.post(STORY_URL, json=body)
    assert response.status_code == 422
    assert fake_story["prompts"] == []


@pytest.mark.parametrize("body", [
    {"hero": "kurwa smok"},
    {"theme": "krwawa wojna"},
    {"place": "straszny zamek"},
    {"child_name": "Ola123"},
    {"hero": "kup teraz bitcoin"},
])
def test_story_moderation_rejects_unsafe_ideas(client, fake_story, body):  # noqa: F811
    response = client.post(STORY_URL, json=body)
    assert response.status_code == 422, response.text
    assert response.json()["detail"]
    assert fake_story["prompts"] == []


def test_story_strips_links_and_markup(client, fake_story):  # noqa: F811
    response = client.post(STORY_URL, json={"hero": "kotek <b>", "place": "las www.example.com"})
    assert response.status_code == 200, response.text
    prompt = fake_story["prompts"][0]
    assert "<b>" not in prompt and "example.com" not in prompt
    assert "Bohater: kotek." in prompt


# --- story endpoint: prompt, manifest, cache ----------------------------------------------------

def test_story_prompt_has_safety_rules_and_child_name(client, fake_story, caplog):  # noqa: F811
    caplog.set_level(logging.DEBUG)
    response = client.post(STORY_URL, json={"hero": "smok", "place": "las", "theme": "przyjaźń",
                                            "child_name": "zuzia", "minutes": 8, "lullaby": True})
    assert response.status_code == 200, response.text
    prompt = fake_story["prompts"][0]
    for rule in ("3-8 lat", "Bez przemocy", "strachu", "treści dla dorosłych", "zaprasza dziecko do snu"):
        assert rule in prompt
    assert "Zuzia" in prompt and "smok" in prompt and "przyjaźń" in prompt
    assert "około 760 słów" in prompt  # 8 min
    assert "usypianka" in prompt
    assert "Zuzia" not in caplog.text and "zuzia" not in caplog.text.lower()
    manifest = response.json()
    assert "Zuzia" not in json.dumps({k: v for k, v in manifest.items() if k != "parts"}, ensure_ascii=False)
    assert manifest["personalized"] is True


def test_story_manifest_parts_play_like_a_podcast(client, fake_story):  # noqa: F811
    manifest = client.post(STORY_URL, json={"hero": "kotek", "minutes": 3}).json()
    assert manifest["station"] == "dzieci-usypianki"
    assert manifest["minutes"] == 3 and manifest["lullaby"] is False
    assert manifest["title"] == "Smok, który szukał snu"
    assert len(manifest["parts"]) == 5  # title + 4 paragraphs
    assert all(p["kind"] == "voice" and p["url"].startswith(f"/radio-api/kids/story/{manifest['id']}/") for p in manifest["parts"])
    assert {voice for _, voice in fake_story["speak"]} == {KIDS_VOICE}
    audio = client.get(manifest["parts"][1]["url"])
    assert audio.status_code == 200 and audio.content == TINY_WAV
    assert client.get(f"/radio-api/kids/story/{manifest['id']}").json()["id"] == manifest["id"]
    assert client.get(f"/radio-api/kids/story/{manifest['id']}/../../x.wav").status_code == 404
    from app.main import settings
    assert (Path(settings.data_dir) / "kids_stories" / manifest["id"] / "manifest.json").exists()


def test_story_is_cached_by_normalized_params(client, fake_story):  # noqa: F811
    first = client.post(STORY_URL, json={"hero": "Kotek", "place": "las", "minutes": 5}).json()
    second = client.post(STORY_URL, json={"hero": "  kotek ", "place": "LAS", "minutes": 5}).json()
    assert first["id"] == second["id"]
    assert len(fake_story["prompts"]) == 1
    other = client.post(STORY_URL, json={"hero": "kotek", "place": "las", "minutes": 3})
    assert other.status_code in (200, 429)
    assert other.json().get("id") != first["id"]


# --- quota ---------------------------------------------------------------------------------

def test_free_listener_gets_one_story_a_day_and_replay_is_free(client, fake_story):  # noqa: F811
    assert client.get("/radio-api/me").json()["plus"] is False
    assert client.get("/radio-api/kids/quota").json()["limit"] == 1
    first = client.post(STORY_URL, json={"hero": "piesek"})
    assert first.status_code == 200
    assert first.json()["quota"]["remaining"] == 0
    replay = client.post(STORY_URL, json={"hero": "piesek"})
    assert replay.status_code == 200 and replay.json()["id"] == first.json()["id"]
    second = client.post(STORY_URL, json={"hero": "robot"})
    assert second.status_code == 429
    assert "jutro" in second.json()["detail"]
    assert len(fake_story["prompts"]) == 1


def test_free_registered_listener_also_one_a_day(client, fake_story, monkeypatch):  # noqa: F811
    _register(client, monkeypatch, "rodzic@example.com", plus=False)
    assert client.post(STORY_URL, json={"hero": "piesek"}).status_code == 200
    assert client.post(STORY_URL, json={"hero": "kotek"}).status_code == 429


def test_plus_listener_gets_five_stories_a_day(client, fake_story, monkeypatch):  # noqa: F811
    _register(client, monkeypatch, "plus@example.com", plus=True)
    heroes = ["smok", "kotek", "piesek", "robot", "jednorożec"]
    for hero in heroes:
        assert client.post(STORY_URL, json={"hero": hero}).status_code == 200
    sixth = client.post(STORY_URL, json={"hero": "żółwik"})
    assert sixth.status_code == 429
    assert client.post(STORY_URL, json={"hero": "smok"}).status_code == 200  # replay stays free
    assert client.get("/radio-api/kids/quota").json() | {"reset_at": 0} == {
        "limit": 5, "used": 5, "remaining": 0, "plus": True, "reset_at": 0}


def test_trial_counts_as_plus(client, fake_story):  # noqa: F811
    client.post("/radio-api/trial/start")
    assert client.get("/radio-api/kids/quota").json()["limit"] == 5
    for hero in ("smok", "kotek"):
        assert client.post(STORY_URL, json={"hero": hero}).status_code == 200


def test_kids_quota_is_separate_from_the_podcast_quota(client, fake_story):  # noqa: F811
    from app.main import db, podcast_quota
    assert client.post(STORY_URL, json={"hero": "piesek"}).status_code == 200
    with db.connect() as conn:
        keys = [row[0] for row in conn.execute("SELECT actor_key FROM podcast_quota_uses")]
    assert keys and all(key.startswith("kids:") for key in keys)
    assert podcast_quota.used_today(keys[0][len("kids:"):]) == 0


def test_failed_generation_gives_the_slot_back(client, fake_story):  # noqa: F811
    fake_story["fail_chat"] = True
    assert client.post(STORY_URL, json={"hero": "piesek"}).status_code == 502
    fake_story["fail_chat"] = False
    assert client.post(STORY_URL, json={"hero": "piesek"}).status_code == 200


def test_expired_trial_cannot_generate(client, fake_story):  # noqa: F811
    from app.main import db
    client.post("/radio-api/trial/start")
    with db.connect() as conn:
        conn.execute("UPDATE trials SET started_at = started_at - 100000")
    assert client.post(STORY_URL, json={"hero": "piesek"}).status_code == 402
