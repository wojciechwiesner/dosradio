"""Browser-bound passwordless authentication; existing user IDs and plans remain authoritative."""
from __future__ import annotations

import hashlib
import hmac
import logging
import os
import secrets
import time

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator

from . import mailer, referrals
from .auth import AccessService, ANON_COOKIE, EMAIL_RE, SESSION_COOKIE, WELCOME_PLUS_DAYS, client_ip, token_hash

log = logging.getLogger("dosradio.connect_auth")
COOKIE = "dr_auth_challenge"
TTL = 600
SESSION_TTL = 180 * 86400
INVALID = "Kod lub link jest nieprawidłowy albo wygasł. Poproś o nowy."
MAX_ATTEMPTS = 5


def enabled() -> bool:
    return os.environ.get("DOSRADIO_PASSWORDLESS_ENABLED", "0") == "1" and mailer.smtp_configured()


def mac(secret: str, purpose: str, value: str) -> str:
    return hmac.new(secret.encode(), f"connect:v1:{purpose}:{value}".encode(), hashlib.sha256).hexdigest()


class EmailBody(BaseModel):
    email: str = Field(min_length=5, max_length=200)

    @field_validator("email")
    @classmethod
    def normalise_email(cls, value: str) -> str:
        value = value.strip().lower()
        if not EMAIL_RE.fullmatch(value):
            raise ValueError("Niepoprawny adres e-mail")
        return value


class RedeemBody(BaseModel):
    code: str | None = Field(default=None, pattern=r"^[0-9]{6}$")
    token: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{43}$")


def cookie(response: Response, name: str, value: str, ttl: int) -> None:
    response.set_cookie(name, value, max_age=ttl, httponly=True, secure=True, samesite="lax", path="/")


def ip_of(request: Request) -> str:
    return client_ip({k.lower(): v for k, v in request.headers.items()}, request.client.host if request.client else None)


def same_origin(request: Request) -> None:
    # Browser requests to this API are same-origin. Origin may be absent from non-browser clients.
    origin = request.headers.get("origin")
    if origin and origin != f"https://{request.headers.get('host', '')}":
        raise HTTPException(403, "Niedozwolone źródło żądania.")
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Niedozwolone źródło żądania.")


def complete_identity(conn, access: AccessService, request: Request, email: str, now: float) -> tuple[int, bool]:
    """Caller owns BEGIN IMMEDIATE; proof of mailbox ownership has already succeeded."""
    existing = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    created = existing is None
    if created:
        cursor = conn.execute(
            "INSERT INTO users (email, password_hash, created_at, email_verified, referred_by, plan, plus_until) "
            "VALUES (?, 'disabled', ?, 1, ?, 'plus', ?)",
            (email, now, referrals.parse_ref(request.cookies.get(referrals.REF_COOKIE)), now + WELCOME_PLUS_DAYS * 86400),
        )
        user_id = int(cursor.lastrowid)
    else:
        user_id = int(existing["id"])
        if not existing["email_verified"]:
            # Do not keep a password or sessions belonging to an unverified pre-registration.
            conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
            conn.execute(
                "UPDATE users SET password_hash = 'disabled', email_verified = 1, "
                "verify_token_hash = NULL, verify_expires = NULL WHERE id = ?",
                (user_id,),
            )
            conn.execute(
                "UPDATE users SET plan = 'plus', plus_until = ? WHERE id = ? AND plan = 'free'",
                (now + WELCOME_PLUS_DAYS * 86400, user_id),
            )
    # Only migrate a trial tied to the browser's opaque cookie, not a shared IP.
    anon = request.cookies.get(ANON_COOKIE)
    if anon:
        owner = conn.execute("SELECT id FROM trial_owners WHERE key = ?", ("anon:" + anon,)).fetchone()
        if owner is not None:
            owner_id = -int(owner["id"])
            conn.execute(
                "UPDATE OR IGNORE news_preferences SET user_id = ? WHERE user_id = ? "
                "AND NOT EXISTS (SELECT 1 FROM news_preferences WHERE user_id = ?)",
                (user_id, owner_id, user_id),
            )
            for table in ("user_podcasts", "user_pills"):
                conn.execute(f"UPDATE OR IGNORE {table} SET user_id = ? WHERE user_id = ?", (user_id, owner_id))
            for table in ("news_preferences", "user_podcasts", "user_pills"):
                conn.execute(f"DELETE FROM {table} WHERE user_id = ?", (owner_id,))
            conn.execute("DELETE FROM trial_owners WHERE id = ?", (int(owner["id"]),))
    old = request.cookies.get(SESSION_COOKIE)
    if old:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash(old),))
    return user_id, created


def notify_new(access: AccessService, email: str, created: bool) -> None:
    if created and access.on_register:
        try:
            access.on_register(email, access.db.count_users())
        except Exception:
            log.warning("Registration notification failed")


def build_connect_router(access: AccessService) -> APIRouter:
    router = APIRouter(prefix="/radio-api/auth")

    @router.get("/methods")
    def methods(response: Response) -> dict:
        response.headers["Cache-Control"] = "no-store"
        return {"email": enabled(), "google": False}

    @router.post("/email/start")
    def start(body: EmailBody, request: Request, response: Response) -> dict:
        same_origin(request)
        if not enabled():
            raise HTTPException(503, "Logowanie kodem jest chwilowo niedostępne.")
        now = time.time()
        browser = secrets.token_urlsafe(32)
        browser_hash = token_hash(browser)
        code = f"{secrets.randbelow(1000000):06d}"
        link = secrets.token_urlsafe(32)
        ip_hash = mac(access.secret, "ip", ip_of(request))
        with access.db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("DELETE FROM auth_challenges WHERE created_at < ?", (now - 3600,))
            count_email, last = conn.execute(
                "SELECT COUNT(*), MAX(created_at) FROM auth_challenges WHERE email = ?", (body.email,)
            ).fetchone()
            count_ip = conn.execute(
                "SELECT COUNT(*) FROM auth_challenges WHERE ip_hash = ?", (ip_hash,)
            ).fetchone()[0]
            if count_email >= 5 or count_ip >= 12 or (last and now - last < 60):
                raise HTTPException(429, "Zbyt wiele prób. Odczekaj chwilę przed wysłaniem kolejnego kodu.")
            # Keep rows for durable rate limiting, even if a send fails.
            conn.execute(
                "INSERT INTO auth_challenges (browser_hash,email,ip_hash,code_hash,link_hash,created_at,expires_at) "
                "VALUES (?,?,?,?,?,?,?)",
                (browser_hash, body.email, ip_hash, mac(access.secret, "otp", browser_hash + ":" + code),
                 token_hash(link), now, now + TTL),
            )
        try:
            mailer.send_login_email(body.email, code, link)
        except Exception:
            with access.db.connect() as conn:
                conn.execute("UPDATE auth_challenges SET used = 1 WHERE browser_hash = ?", (browser_hash,))
            log.warning("Passwordless e-mail delivery failed")
            raise HTTPException(503, "Nie udało się wysłać kodu. Spróbuj ponownie później.")
        cookie(response, COOKIE, browser, TTL)
        response.headers["Cache-Control"] = "no-store"
        return {"ok": True, "expires_in": TTL}

    @router.post("/email/redeem")
    def redeem(body: RedeemBody, request: Request, response: Response) -> dict:
        same_origin(request)
        if not enabled():
            raise HTTPException(503, "Logowanie kodem jest chwilowo niedostępne.")
        if (body.code is None) == (body.token is None):
            raise HTTPException(400, INVALID)
        browser = request.cookies.get(COOKIE)
        if not browser:
            raise HTTPException(400, INVALID)
        key = token_hash(browser)
        now = time.time()
        session = secrets.token_urlsafe(32)
        result = None
        with access.db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM auth_challenges WHERE browser_hash = ?", (key,)).fetchone()
            if row is not None and not row["used"] and row["expires_at"] > now and row["attempts"] < MAX_ATTEMPTS:
                expected = row["code_hash"] if body.code is not None else row["link_hash"]
                candidate = mac(access.secret, "otp", key + ":" + body.code) if body.code is not None else token_hash(body.token)
                if hmac.compare_digest(expected, candidate):
                    conn.execute("UPDATE auth_challenges SET used = 1 WHERE browser_hash = ?", (key,))
                    email = row["email"]
                    user_id, created = complete_identity(conn, access, request, email, now)
                    conn.execute("INSERT INTO sessions(token_hash,user_id,created_at) VALUES (?,?,?)",
                                 (token_hash(session), user_id, now))
                    result = (email, created)
                else:
                    conn.execute("UPDATE auth_challenges SET attempts = attempts + 1 WHERE browser_hash = ?", (key,))
        if result is None:
            # Commit failed-attempt counters before returning the error.
            raise HTTPException(400, INVALID)
        email, created = result
        cookie(response, SESSION_COOKIE, session, SESSION_TTL)
        response.delete_cookie(COOKIE, path="/", secure=True, httponly=True, samesite="lax")
        response.headers["Cache-Control"] = "no-store"
        notify_new(access, email, created)
        return {"ok": True, "email": email, "created": created}

    return router
