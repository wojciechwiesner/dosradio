"""Podcast sharing: private share to an account, public list with filter + search, admin hide."""
from __future__ import annotations

import pytest

from test_plus import client, fake_ffmpeg, fake_gemini, plus_client  # noqa: F401  (fixtures)


def _login(client, email: str, plan: str = "free") -> None:
    from app import mailer
    from app.main import db
    mailer.send_verification_email = lambda *a, **k: None
    client.post("/radio-api/logout")
    client.post("/radio-api/register", json={"email": email, "password": "dlugiehaslo1"})
    with db.connect() as conn:
        conn.execute("UPDATE users SET email_verified = 1, plan = ?, plus_paid_until = strftime('%s','now') + 86400 "
                     "WHERE email = ?", (plan, email))
    assert client.post("/radio-api/login", json={"email": email, "password": "dlugiehaslo1"}).status_code == 200


def _generate(plus_client, topic: str = "Sen i produktywność") -> dict:
    manifest = plus_client.post("/radio-api/plus/podcast", json={"topic": topic}).json()
    assert manifest["id"]
    return manifest


@pytest.fixture()
def judge(monkeypatch):
    """LLM judge for the public list: {'reply': ...} is returned; None raises (quota)."""
    from app.main import podcast_sharing
    state = {"reply": '{"ok": true}', "calls": 0}

    async def fake_generate(prompt: str, feature: str = "chat") -> str:
        state["calls"] += 1
        if state["reply"] is None:
            raise RuntimeError("HTTP 429")
        return state["reply"]

    monkeypatch.setattr(podcast_sharing, "generate", fake_generate)
    return state


def test_share_to_account_lands_on_their_list(plus_client, fake_gemini):
    manifest = _generate(plus_client)
    _login(plus_client, "bob@example.com")
    _login(plus_client, "ola@example.com", plan="plus")
    res = plus_client.post(f"/radio-api/plus/podcast/{manifest['id']}/share", json={"email": "bob@example.com"}).json()
    assert res["delivered"] is True and res["share_path"].startswith("/?podcast=sp_")
    _login(plus_client, "bob@example.com")
    items = plus_client.get("/radio-api/plus/podcasts").json()["podcasts"]
    assert [(i["id"], i["source"], i["from_name"]) for i in items] == [(manifest["id"], "shared", "ola")]
    # removing it from my list
    plus_client.delete(f"/radio-api/plus/podcasts/shared/{manifest['id']}")
    assert plus_client.get("/radio-api/plus/podcasts").json()["podcasts"] == []


def test_claim_link_adds_to_list_and_needs_login(plus_client, fake_gemini):
    manifest = _generate(plus_client)
    token = plus_client.post(f"/radio-api/plus/podcast/{manifest['id']}/share", json={}).json()["token"]
    assert plus_client.get(f"/radio-api/podcasts/shared/{token}").json()["podcast"]["title"] == manifest["title"]
    plus_client.post("/radio-api/logout")
    assert plus_client.post(f"/radio-api/podcasts/shared/{token}/claim").status_code == 401
    _login(plus_client, "ewa@example.com")
    assert plus_client.post(f"/radio-api/podcasts/shared/{token}/claim").json()["own"] is False
    assert plus_client.get("/radio-api/plus/podcasts").json()["podcasts"][0]["source"] == "shared"


def test_cannot_share_someone_elses_podcast(plus_client, fake_gemini):
    manifest = _generate(plus_client)
    _login(plus_client, "obcy@example.com")
    assert plus_client.post(f"/radio-api/plus/podcast/{manifest['id']}/share", json={}).status_code == 404
    assert plus_client.post(f"/radio-api/plus/podcast/{manifest['id']}/publish").status_code == 404


def test_publish_public_and_search(plus_client, fake_gemini, judge):
    manifest = _generate(plus_client)
    res = plus_client.post(f"/radio-api/plus/podcast/{manifest['id']}/publish").json()
    assert res["status"] == "public"
    plus_client.post("/radio-api/logout")  # list and search are open to everyone
    found = plus_client.get("/radio-api/podcasts/shared").json()["podcasts"]
    assert [p["id"] for p in found] == [manifest["id"]] and found[0]["owner_name"] == "ola"
    word = manifest["title"].split()[0]
    assert plus_client.get("/radio-api/podcasts/shared", params={"q": word}).json()["podcasts"]
    assert plus_client.get("/radio-api/podcasts/shared", params={"q": "zzznieistnieje"}).json()["podcasts"] == []
    assert plus_client.get("/radio-api/podcasts/shared", params={"q": "ola"}).json()["podcasts"]  # by author


def test_unpublish_removes_from_public_list(plus_client, fake_gemini, judge):
    manifest = _generate(plus_client)
    plus_client.post(f"/radio-api/plus/podcast/{manifest['id']}/publish")
    plus_client.delete(f"/radio-api/plus/podcast/{manifest['id']}/publish")
    assert plus_client.get("/radio-api/podcasts/shared").json()["podcasts"] == []
    item = plus_client.get("/radio-api/plus/podcasts").json()["podcasts"][0]
    assert item["share_status"] == "private"


def test_judge_rejects_and_failure_goes_to_review(plus_client, fake_gemini, judge):
    manifest = _generate(plus_client)
    judge["reply"] = '{"ok": false, "reason": "reklama"}'
    assert plus_client.post(f"/radio-api/plus/podcast/{manifest['id']}/publish").json()["status"] == "rejected"
    judge["reply"] = None  # quota: never public by default
    assert plus_client.post(f"/radio-api/plus/podcast/{manifest['id']}/publish").json()["status"] == "review"
    assert plus_client.get("/radio-api/podcasts/shared").json()["podcasts"] == []


def test_sensitive_title_waits_for_admin_without_llm(plus_client, fake_gemini, judge):
    from app.main import podcast_sharing, podcasts
    manifest = _generate(plus_client)
    path = podcasts.dir / manifest["id"] / "manifest.json"
    import json
    data = json.loads(path.read_text()); data["title"] = "Czy można uszkodzić odbyt"; path.write_text(json.dumps(data))
    res = plus_client.post(f"/radio-api/plus/podcast/{manifest['id']}/publish").json()
    assert res["status"] == "review" and judge["calls"] == 0
    token = res["token"]
    assert podcast_sharing.admin_set(token, "public")
    assert plus_client.get("/radio-api/podcasts/shared").json()["podcasts"]
    assert podcast_sharing.admin_set(token, "hidden")
    assert plus_client.get("/radio-api/podcasts/shared").json()["podcasts"] == []
    assert plus_client.get(f"/radio-api/podcasts/shared/{token}").status_code == 404
    # hidden stays hidden: the owner cannot re-publish it
    assert plus_client.post(f"/radio-api/plus/podcast/{manifest['id']}/publish").json()["status"] == "hidden"


def test_admin_routes_need_admin(client):
    assert client.get("/radio-api/admin/podcasts").status_code in (401, 403)
    assert client.post("/radio-api/admin/podcasts/sp_abcdefghij", json={"status": "hidden"}).status_code in (401, 403)


def test_shared_episodes_survive_eviction(plus_client, fake_gemini, judge):
    import os
    from app import podcast as podcast_mod
    from app.main import podcasts
    manifest = _generate(plus_client)
    plus_client.post(f"/radio-api/plus/podcast/{manifest['id']}/share", json={})
    os.utime(podcasts.dir / manifest["id"], (1, 1))  # oldest on disk
    for i in range(podcast_mod.MAX_EPISODES_KEPT + 1):
        (podcasts.dir / f"2026-01-01-filler-{i}").mkdir()
    podcasts._evict_old_episodes()
    assert (podcasts.dir / manifest["id"]).exists()
