"""Production settings — hardened security, JSON-only API."""
from .base import *  # noqa: F401,F403
from .base import REST_FRAMEWORK

DEBUG = False

# JSON only in production (no browsable API).
REST_FRAMEWORK["DEFAULT_RENDERER_CLASSES"] = (
    "rest_framework.renderers.JSONRenderer",
)

# --- Transport security (SRS §4.11: HTTPS / TLS 1.2+) ---
SECURE_SSL_REDIRECT = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_HSTS_SECONDS = 60 * 60 * 24 * 365
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
X_FRAME_OPTIONS = "DENY"
SESSION_COOKIE_SAMESITE = "None"
CSRF_COOKIE_SAMESITE = "None"
JWT_COOKIE_SAMESITE = "None"

# JWT cookies must be Secure over HTTPS.
JWT_COOKIE_SECURE = True

# SMTP settings (including SSL/TLS and timeout) are inherited from base.
