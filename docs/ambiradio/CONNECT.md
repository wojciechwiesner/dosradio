# AmbiRadio Connect — rollout phase 1

Classic is the sole public UI. Orbita source remains archived in orbita/ and the old /orbita.html redirects to Classic. The production build no longer compiles the old UI.

## Passwordless email

Existing FastAPI/SQLite accounts and Stripe IDs are reused. A six-digit OTP and a magic link share a browser-bound single-use challenge, ten-minute TTL, five attempts, per-address cooldown and persistent rate limits. Link token is in the URL fragment and requires an explicit confirmation; links opened in a different browser must fall back to the code in the original browser. New verified accounts receive the existing 30-day welcome offer. Unverified legacy accounts lose their old credentials and sessions upon passwordless verification; verified accounts keep their existing IDs and passwords.

The feature is off by default. Existing login remains available. Configure a verified sender and enable on staging first:

    DOSRADIO_SMTP_HOST=smtp.resend.com
    DOSRADIO_SMTP_PORT=587
    DOSRADIO_SMTP_USER=resend
    DOSRADIO_SMTP_PASS=<secret API key>
    DOSRADIO_SMTP_FROM="AmbiRadio <login@ambiradio.com>"
    DOSRADIO_SITE_URL=https://ambiradio.com
    DOSRADIO_PUBLIC_BASE_URL=https://ambiradio.com
    DOSRADIO_PASSWORDLESS_ENABLED=1

Both STARTTLS and implicit TLS (465) are supported with certificate validation. Verify SPF and DKIM; do not overwrite existing MX or SPF records. Disable tracking in login messages. Never commit secrets.

## Release gate

- Run server pytest, npm test and npm run build on an isolated checkout.
- Verify mail delivery and OTP / link in the same browser; use code on the original device if a mail app opens a different browser.
- Verify old password login, existing verification links, trial migration, Stripe renewals and no repeat welcome benefit.
- Verify old Orbita URL, stored preferences and service worker update.
- Check reverse proxy trusted client IP handling before production (per-IP throttles rely on the current deployment's trusted proxy).
- Review account recovery, admin allowlist and legacy password registration.
- Google OAuth/One Tap, device pairing, TV UI and remote controls are not included yet.
- Do not deploy without review and actual tests.
