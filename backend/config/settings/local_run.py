"""
Local *run* settings — for launching the app with the configured database but
without requiring a local Redis service.

Inherits the PostgreSQL database configuration from ``dev`` and swaps the cache
for Django's in-process LocMemCache, so DRF throttling and other cache users work
without a running Redis daemon.

Launch with ``DJANGO_SETTINGS_MODULE=config.settings.local_run``. This file is
a convenience for local demos only; ``dev``/``prod`` remain the real configs.
"""
from .dev import *  # noqa: F401,F403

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

# Email settings are inherited from dev/base, including configured SMTP.
