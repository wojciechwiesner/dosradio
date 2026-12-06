"""Verification e-mails for new AmbiRadio accounts, sent over SMTP."""
from __future__ import annotations

import logging
import os
import smtplib
import ssl
from email.message import EmailMessage

from .config import BRAND_TAGLINE, public_base_url

log = logging.getLogger("dosradio.mailer")

VERIFY_TTL_SECONDS = 24 * 3600
SITE_URL = os.environ.get("DOSRADIO_SITE_URL", "").strip().rstrip("/") or public_base_url()

SUBJECT = "Potwierdź swój adres e-mail — AmbiRadio"


def build_verification_email(to_email: str, token: str) -> EmailMessage:
    link = f"{SITE_URL}/?verify={token}"
    message = EmailMessage()
    message["Subject"] = SUBJECT
    message["From"] = os.environ.get("DOSRADIO_SMTP_FROM", "AmbiRadio <noreply@theones.io>")
    message["To"] = to_email
    message.set_content(
        "Cześć!\n"
        "\n"
        "Ktoś (mam nadzieję, że Ty) właśnie założył konto w AmbiRadio na ten adres e-mail.\n"
        "Kliknij poniższy link, aby potwierdzić konto i słuchać bez limitu:\n"
        "\n"
        f"{link}\n"
        "\n"
        "Link jest ważny 24 godziny. Jeśli to nie Ty, po prostu zignoruj tę wiadomość.\n"
        "\n"
        f"— {BRAND_TAGLINE} · {SITE_URL}\n"
    )
    return message


def send_verification_email(to_email: str, token: str) -> None:
    """Send the confirmation link; raises RuntimeError when SMTP is not configured or fails."""
    send_message(build_verification_email(to_email, token))


def smtp_configured() -> bool:
    return bool(os.environ.get("DOSRADIO_SMTP_USER") and os.environ.get("DOSRADIO_SMTP_PASS"))


def send_login_email(to_email: str, code: str, token: str) -> None:
    """One code and one browser-bound link, both representing the same challenge."""
    message = EmailMessage()
    message["Subject"] = "Twój kod logowania — AmbiRadio"
    message["From"] = os.environ.get("DOSRADIO_SMTP_FROM", "AmbiRadio <noreply@theones.io>")
    message["To"] = to_email
    message.set_content(
        f"Twój kod logowania do AmbiRadio: {code}\n\n"
        f"Lub otwórz link w przeglądarce, w której rozpoczęto logowanie:\n"
        f"{SITE_URL}/auth-link.html#{token}\n\n"
        "Kod i link są ważne 10 minut i można użyć ich tylko raz. "
        "Jeśli nie rozpoczynałeś logowania, zignoruj wiadomość.\n"
    )
    send_message(message)


def send_message(message: EmailMessage) -> None:
    host = os.environ.get("DOSRADIO_SMTP_HOST", "smtp.gmail.com")
    port = int(os.environ.get("DOSRADIO_SMTP_PORT", "587"))
    user = os.environ.get("DOSRADIO_SMTP_USER", "")
    password = os.environ.get("DOSRADIO_SMTP_PASS", "")
    if not user or not password:
        raise RuntimeError("SMTP not configured (DOSRADIO_SMTP_USER / DOSRADIO_SMTP_PASS missing)")

    context = ssl.create_default_context()
    if port == 465:
        with smtplib.SMTP_SSL(host, port, timeout=15, context=context) as smtp:
            smtp.login(user, password)
            smtp.send_message(message)
    else:
        with smtplib.SMTP(host, port, timeout=15) as smtp:
            smtp.starttls(context=context)
            smtp.login(user, password)
            smtp.send_message(message)
    log.info("Transactional e-mail sent")
