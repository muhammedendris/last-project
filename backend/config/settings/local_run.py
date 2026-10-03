"""
Local *run* settings — for launching the app on a workstation that has neither
PostgreSQL nor Redis available.

Inherits everything from ``dev`` and swaps only the two services that need an
external daemon:

* the database -> a local SQLite file, and
* the cache -> Django's in-process LocMemCache (DRF throttling and any other
  ``django.core.cache`` use then work without a running Redis).

Launch with ``DJANGO_SETTINGS_MODULE=config.settings.local_run``. This file is
a convenience for local demos only; ``dev``/``prod`` remain the real configs.
"""
from pathlib import Path

from .dev import *  # noqa: F401,F403
from .base import env

BASE_DIR = Path(__file__).resolve().parent.parent.parent

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": str(BASE_DIR / "local_run.sqlite3"),
    }
}

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "wcpms-local-run",
    }
}

# Accept the SPA from any localhost port (Vite may pick 5173, 5174, ...). A
# regex echoes the specific origin, which — unlike "*" — is compatible with
# credentialed (cookie) requests. CSRF likewise trusts any localhost port.
CORS_ALLOWED_ORIGIN_REGEXES = [r"^http://(localhost|127\.0\.0\.1):\d+$"]
CSRF_TRUSTED_ORIGINS = ["http://localhost:5173", "http://localhost:5174", "http://127.0.0.1:5173"]

# Email: send real OTP mail through Gmail SMTP once credentials are supplied in
# ``.env`` (EMAIL_HOST_USER). Until then keep dev's console backend so local
# demos work with no inbox (the code is printed to the log and returned as
# ``dev_code`` under DEBUG). This mirrors prod's SMTP config but stays opt-in.
if env("EMAIL_HOST_USER", default=""):
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_HOST = env("EMAIL_HOST", default="smtp.gmail.com")
    # 465 (implicit SSL) rather than 587 (STARTTLS): many networks — including
    # this one — blackhole outbound 587, which surfaces as a 21s hang and then
    # a silent WinError 10060 timeout. 465 is reachable and Gmail supports both.
    EMAIL_PORT = env.int("EMAIL_PORT", default=465)
    EMAIL_HOST_USER = env("EMAIL_HOST_USER")
    EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
    # Django rejects USE_TLS and USE_SSL both being on, so pick the one the port
    # implies unless .env states otherwise: 465 => implicit SSL, else STARTTLS.
    EMAIL_USE_SSL = env.bool("EMAIL_USE_SSL", default=EMAIL_PORT == 465)
    EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=not EMAIL_USE_SSL) and not EMAIL_USE_SSL
    # Bound the damage when a mail port *is* blocked: fail in seconds, not the
    # OS default ~21s, so signup doesn't appear to hang.
    EMAIL_TIMEOUT = env.int("EMAIL_TIMEOUT", default=10)
    # Gmail rewrites a From that isn't the authenticated account, so default it
    # to the login address unless an explicit DEFAULT_FROM_EMAIL is provided.
    DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="") or EMAIL_HOST_USER
