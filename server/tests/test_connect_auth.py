"""Passwordless login using a real FastAPI router and temporary SQLite, no external services."""
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import mailer
from app.auth import AccessService, build_router, token_hash, hash_password
from app.connect_auth import build_connect_router, COOKIE
from app.db import Database


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setenv("DOSRADIO_PASSWORDLESS_ENABLED", "1")
    monkeypatch.setenv("DOSRADIO_SMTP_USER", "test")
    monkeypatch.setenv("DOSRADIO_SMTP_PASS", "test")
    messages = []
    monkeypatch.setattr(mailer, "send_login_email", lambda *args: messages.append(args))
    db = Database(tmp_path / "test.sqlite")
    access = AccessService(db, "test-secret" * 4, 21600)
    app = FastAPI()
    app.include_router(build_router(access))
    app.include_router(build_connect_router(access))
    with TestClient(app, base_url="https://testserver") as client:
        yield client, db, app, messages


def start(client, email="alice@example.com"):
    return client.post("/radio-api/auth/email/start", json={"email": email})


def redeem(client, **body):
    return client.post("/radio-api/auth/email/redeem", json=body)


def test_code_creates_verified_account_and_cannot_replay(setup):
    client, db, app, messages = setup
    assert start(client).status_code == 200
    browser = client.cookies.get(COOKIE)
    email, code, link = messages[-1]
    assert db.find_user_by_email(email) is None
    assert redeem(client, code=code).status_code == 200
    me = client.get("/radio-api/me").json()
    assert me["registered"] and me["email_verified"] and me["plus"]
    first = db.find_user_by_email(email)
    client.cookies.set(COOKIE, browser)
    assert redeem(client, token=link).status_code == 400
    assert db.find_user_by_email(email)["plus_until"] == first["plus_until"]


def test_link_requires_original_browser_and_explicit_redeem(setup):
    client, db, app, messages = setup
    assert start(client).status_code == 200
    _, code, link = messages[-1]
    with TestClient(app, base_url="https://testserver") as other:
        assert redeem(other, token=link).status_code == 400
    assert redeem(client, token=link).status_code == 200


def test_existing_paid_account_unchanged(setup):
    client, db, app, messages = setup
    uid = db.create_user("alice@example.com", hash_password("old-password"))
    with db.connect() as conn:
        conn.execute("UPDATE users SET plan='plus', plus_until=123456789, stripe_customer_id='cus_test' WHERE id=?", (uid,))
    assert start(client).status_code == 200
    assert redeem(client, code=messages[-1][1]).status_code == 200
    row = db.find_user_by_email("alice@example.com")
    assert row["id"] == uid and row["plus_until"] == 123456789 and row["stripe_customer_id"] == "cus_test"
    assert row["password_hash"].startswith("pbkdf2$")


def test_unverified_pre_registration_cannot_keep_password_or_sessions(setup):
    client, db, app, messages = setup
    uid = db.create_user("alice@example.com", hash_password("attacker-password"), verified=False)
    db.create_session(token_hash("attacker-session"), uid)
    assert start(client).status_code == 200
    assert redeem(client, code=messages[-1][1]).status_code == 200
    row = db.find_user_by_email("alice@example.com")
    assert row["id"] == uid and row["email_verified"] and row["password_hash"] == "disabled"
    assert db.user_for_session(token_hash("attacker-session")) is None
    assert client.post("/radio-api/login", json={"email": row["email"], "password": "attacker-password"}).status_code == 401


def test_wrong_code_limit_and_resend_cooldown(setup):
    client, db, app, messages = setup
    assert start(client).status_code == 200
    assert start(client).status_code == 429
    code = messages[-1][1]
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        assert redeem(client, code=wrong).status_code == 400
    assert redeem(client, code=code).status_code == 400


def test_expired_code_and_sessions(setup):
    client, db, app, messages = setup
    assert start(client).status_code == 200
    with db.connect() as conn:
        conn.execute("UPDATE auth_challenges SET expires_at = ?", (time.time() - 1,))
    assert redeem(client, code=messages[-1][1]).status_code == 400
    uid = db.create_user("old@example.com", "disabled")
    db.create_session(token_hash("expired"), uid)
    with db.connect() as conn:
        conn.execute("UPDATE sessions SET created_at = ?", (time.time() - 181 * 86400,))
    assert db.user_for_session(token_hash("expired")) is None


def test_parallel_redemption_only_one_session(setup):
    client, db, app, messages = setup
    assert start(client).status_code == 200
    browser = client.cookies.get(COOKIE)
    code = messages[-1][1]
    def attempt(_):
        with TestClient(app, base_url="https://testserver") as other:
            other.cookies.set(COOKIE, browser)
            return redeem(other, code=code).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(attempt, range(2))) == [200, 400]
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 1


def test_cross_origin_denied_and_disabled_fallback(setup, monkeypatch):
    client, db, app, messages = setup
    assert client.post("/radio-api/auth/email/start", json={"email": "alice@example.com"}, headers={"origin": "https://evil.example"}).status_code == 403
    monkeypatch.setenv("DOSRADIO_PASSWORDLESS_ENABLED", "0")
    assert client.get("/radio-api/auth/methods").json()["email"] is False
    assert start(client).status_code == 503


def test_delivery_failure_creates_no_account(setup, monkeypatch):
    client, db, app, messages = setup
    def fail(*args):
        raise RuntimeError("offline")
    monkeypatch.setattr(mailer, "send_login_email", fail)
    assert start(client).status_code == 503
    assert db.find_user_by_email("alice@example.com") is None
