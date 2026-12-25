"""
Base Django settings for the WCPMS project — shared by all environments.

Environment-specific overrides live in ``dev.py`` and ``prod.py``.
Configuration is read from environment variables (12-factor style) via
django-environ so that no secret is hard-coded in source control.
"""
from datetime import timedelta
from pathlib import Path

import environ

# ---------------------------------------------------------------------------
# Paths & environment
# ---------------------------------------------------------------------------
# BASE_DIR points at the "backend" directory (two parents up from this file).
BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env(
    DEBUG=(bool, False),
    ALLOWED_HOSTS=(list, ["localhost", "127.0.0.1"]),
    CORS_ALLOWED_ORIGINS=(list, ["http://localhost:5173"]),
    CSRF_TRUSTED_ORIGINS=(list, ["http://localhost:5173"]),
    JWT_COOKIE_SECURE=(bool, False),
    JWT_COOKIE_SAMESITE=(str, "Lax"),
    JWT_COOKIE_DOMAIN=(str, ""),
)

# Read .env if present (development convenience; production uses real env vars).
env_file = BASE_DIR / ".env"
if env_file.exists():
    environ.Env.read_env(str(env_file))

SECRET_KEY = env("SECRET_KEY", default="insecure-dev-key-change-me")
DEBUG = env("DEBUG")
ALLOWED_HOSTS = env("ALLOWED_HOSTS")

# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------
DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]

THIRD_PARTY_APPS = [
    "anymail",
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    "django_filters",
    "drf_spectacular",
]

# Order matters: "common" defines shared base classes; "tenants" and
# "accounts" define the multi-tenancy + auth core that everything depends on.
LOCAL_APPS = [
    "apps.common",
    "apps.audit",
    "apps.tenants",
    "apps.accounts",
    "apps.projects",
    "apps.budget",
    "apps.workforce",
    "apps.materials",
    "apps.documents",
    "apps.notifications",
    "apps.bidding",
    "apps.payments",
    "apps.reports",
    "apps.recommendations",
]

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

# ---------------------------------------------------------------------------
# Middleware
# ---------------------------------------------------------------------------
# TenantMiddleware runs *after* authentication so the request user is known,
# and binds the per-request tenant context used by the data-access layer
# to enforce row-level isolation (SRS FREQ-16, §4.2).
MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.common.middleware.TenantContextMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# ---------------------------------------------------------------------------
# Database (PostgreSQL)
# ---------------------------------------------------------------------------
DATABASES = {
    "default": env.db(
        "DATABASE_URL",
        default="postgres://wcpms:wcpms@localhost:5432/wcpms",
    )
}
DATABASES["default"].setdefault("CONN_MAX_AGE", 60)

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------
AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 8},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Passwords hashed with PBKDF2 (high iteration count) — SRS NFR-1 / §4.11.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
    "django.contrib.auth.hashers.Argon2PasswordHasher",
]

# ---------------------------------------------------------------------------
# REST Framework + JWT
# ---------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        # Cookie-based JWT first (browser SPA), bearer header as a fallback
        # (API clients, Postman, mobile).
        "apps.accounts.authentication.CookieJWTAuthentication",
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": (
        "rest_framework.permissions.IsAuthenticated",
        # Strictly read-only roles (Client View-only) are denied every unsafe
        # method API-wide, so a viewset that declares no RBAC map still cannot
        # be written to by a viewer. Views that opt in to
        # RoleBasedAccessPermission get the same check folded in there.
        "apps.common.permissions.ReadOnlyRoleGuard",
    ),
    "DEFAULT_PAGINATION_CLASS": "apps.common.pagination.DefaultPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_FILTER_BACKENDS": (
        "apps.common.filters.SharedParentFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ),
    "EXCEPTION_HANDLER": "apps.common.exceptions.api_exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_THROTTLE_CLASSES": (
        "rest_framework.throttling.ScopedRateThrottle",
    ),
    # Throttle scopes applied selectively on sensitive endpoints (e.g. login).
    "DEFAULT_THROTTLE_RATES": {
        "login": "10/min",
        "register": "5/min",
        "otp": "20/min",
        "anon": "30/min",
        "user": "1000/hour",
    },
}

# JWT lifetimes per SRS FREQ-2: 15-minute access, 7-day refresh.
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
    "TOKEN_OBTAIN_SERIALIZER": "apps.accounts.serializers.TokenObtainSerializer",
}

# Names of the HTTP-only cookies that carry the JWT pair (SRS §4.11).
JWT_ACCESS_COOKIE = "wcpms_access"
JWT_REFRESH_COOKIE = "wcpms_refresh"
JWT_COOKIE_SECURE = env("JWT_COOKIE_SECURE")
JWT_COOKIE_SAMESITE = env("JWT_COOKIE_SAMESITE")
JWT_COOKIE_DOMAIN = env("JWT_COOKIE_DOMAIN") or None

# Number of consecutive failed logins before a temporary lockout (UC-01 / A2).
LOGIN_MAX_FAILED_ATTEMPTS = 5
LOGIN_LOCKOUT_SECONDS = 5 * 60  # 5 minutes

# ---------------------------------------------------------------------------
# API documentation (drf-spectacular / OpenAPI 3) — SRS §3.8.4
# ---------------------------------------------------------------------------
SPECTACULAR_SETTINGS = {
    "TITLE": "WCPMS API",
    "DESCRIPTION": "Web-Based Construction Project Management System — REST API.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
}

# ---------------------------------------------------------------------------
# Caching & Celery (Redis)
# ---------------------------------------------------------------------------
REDIS_URL = env("REDIS_URL", default="redis://localhost:6379/0")

CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": REDIS_URL,
        "OPTIONS": {"CLIENT_CLASS": "django_redis.client.DefaultClient"},
        "KEY_PREFIX": "wcpms",
    }
}

CELERY_BROKER_URL = env("CELERY_BROKER_URL", default="redis://localhost:6379/1")
CELERY_RESULT_BACKEND = env("CELERY_RESULT_BACKEND", default="redis://localhost:6379/2")
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TIMEZONE = "UTC"
CELERY_TASK_TRACK_STARTED = True
CELERY_TASK_TIME_LIMIT = 30 * 60

# ---------------------------------------------------------------------------
# CORS / CSRF
# ---------------------------------------------------------------------------
CORS_ALLOWED_ORIGINS = env("CORS_ALLOWED_ORIGINS")
CORS_ALLOW_CREDENTIALS = True  # required for cookie-based auth from the SPA
CSRF_TRUSTED_ORIGINS = env("CSRF_TRUSTED_ORIGINS")

# ---------------------------------------------------------------------------
# Internationalisation — Gregorian calendar, ETB default currency (SRS §3.8.2)
# ---------------------------------------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Africa/Addis_Ababa"
USE_I18N = True
USE_TZ = True
DEFAULT_CURRENCY = "ETB"

# ---------------------------------------------------------------------------
# Static & media files
# ---------------------------------------------------------------------------
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

# Maximum document upload size — SRS §4.13.1 (10 MB per document).
MAX_UPLOAD_SIZE_BYTES = 10 * 1024 * 1024

# ---------------------------------------------------------------------------
# Payments (subscription billing) — SRS §1.7.3
# ---------------------------------------------------------------------------
STRIPE_SECRET_KEY = env("STRIPE_SECRET_KEY", default="")
STRIPE_WEBHOOK_SECRET = env("STRIPE_WEBHOOK_SECRET", default="")

# Chapa (Ethiopian gateway) — the *secret* key (``CHASECK…``) authorises both
# ``transaction/initialize`` and ``transaction/verify``, so it must never leave
# the server. The public key (``CHAPUBK…``) is only for Chapa's client-side
# inline widget and cannot initialise or verify a payment.
def _clean_env(name, default=""):
    """Read an env var stripped of stray whitespace and surrounding quotes.

    Values pasted into hosting dashboards (Render, etc.) often keep a trailing
    newline or quotes; Chapa treats those as an invalid API key.
    """
    value = str(env(name, default=default) or "").strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1].strip()
    return value


CHAPA_SECRET_KEY = _clean_env("CHAPA_SECRET_KEY")
CHAPA_PUBLIC_KEY = _clean_env("CHAPA_PUBLIC_KEY")
CHAPA_BASE_URL = _clean_env("CHAPA_BASE_URL", default="https://api.chapa.co/v1").rstrip("/") or "https://api.chapa.co/v1"
CHAPA_TIMEOUT_SECONDS = env.int("CHAPA_TIMEOUT_SECONDS", default=20)
# Chapa DNS-validates the payer's email, so the demo dataset's unroutable
# ``…@acme.demo`` addresses are rejected. Receipts fall back to this address
# when the acting user's own domain cannot resolve; blank omits the field.
CHAPA_FALLBACK_EMAIL = _clean_env("CHAPA_FALLBACK_EMAIL")

FRONTEND_URL = env("FRONTEND_URL", default="http://localhost:5173")
# Publicly reachable base URL of this API — used to build the provider
# callback_url. On localhost Chapa cannot reach it, so the SPA's own verify
# call is what completes the flow in development.
BACKEND_URL = env("BACKEND_URL", default="http://localhost:8000")

# Email settings are shared so dev, local_run and production all honour .env.
# Gmail supports implicit SSL on 465; other hosts default to STARTTLS on 587.
EMAIL_BACKEND = env("EMAIL_BACKEND", default="django.core.mail.backends.smtp.EmailBackend")
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
default_smtp_host = "smtp.gmail.com" if EMAIL_HOST_USER else "localhost"
if EMAIL_HOST_USER.lower().endswith("@smtp-brevo.com"):
    default_smtp_host = "smtp-relay.brevo.com"
EMAIL_HOST = env("EMAIL_HOST", default=default_smtp_host)
EMAIL_PORT = env.int("EMAIL_PORT", default=465 if EMAIL_HOST == "smtp.gmail.com" else 587)
EMAIL_USE_SSL = env.bool("EMAIL_USE_SSL", default=EMAIL_PORT == 465)
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=not EMAIL_USE_SSL)
EMAIL_TIMEOUT = env.int("EMAIL_TIMEOUT", default=10)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="") or EMAIL_HOST_USER or "no-reply@wcpms.local"
ANYMAIL = {"REQUESTS_TIMEOUT": EMAIL_TIMEOUT}
for provider_key in ("BREVO_API_KEY", "RESEND_API_KEY"):
    if api_key := env(provider_key, default="").strip():
        ANYMAIL[provider_key] = api_key

# ---------------------------------------------------------------------------
# AI insights (optional LLM layer for the recommendation engine — SRS §6.3)
# ---------------------------------------------------------------------------
# Two providers are supported; Gemini wins if both keys are set. When *neither*
# key is configured the recommendation engine silently falls back to its
# rule-based heuristics — the LLM call is never on the critical path.
#
# Gemini is called over plain HTTPS from the stdlib, so it needs no extra
# package (unlike OpenAI, which requires `pip install openai`).
GEMINI_API_KEY = env("GEMINI_API_KEY", default="")
GEMINI_MODEL = env("GEMINI_MODEL", default="gemini-flash-latest")
GEMINI_TIMEOUT_SECONDS = env.int("GEMINI_TIMEOUT_SECONDS", default=20)

OPENAI_API_KEY = env("OPENAI_API_KEY", default="")
OPENAI_MODEL = env("OPENAI_MODEL", default="gpt-4o-mini")
OPENAI_TIMEOUT_SECONDS = env.int("OPENAI_TIMEOUT_SECONDS", default=12)

# ---------------------------------------------------------------------------
# Logging — full stack traces to the log, never to the client (SRS §4.13.2)
# ---------------------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "[{asctime}] {levelname} {name}:{lineno} {message}",
            "style": "{",
        },
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "verbose"},
    },
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "django.request": {"handlers": ["console"], "level": "ERROR", "propagate": False},
        "wcpms": {"handlers": ["console"], "level": "INFO", "propagate": False},
    },
}
