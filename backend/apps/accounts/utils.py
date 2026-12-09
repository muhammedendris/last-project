"""
Authentication helpers: JWT minting, HTTP-only cookie handling and
brute-force login lockout (SRS FREQ-2, UC-01 alternate flow A2).
"""
from django.conf import settings
from django.core.cache import cache
from rest_framework_simplejwt.tokens import RefreshToken


# --- Token minting ---------------------------------------------------------
def get_tokens_for_user(user):
    """Return a fresh access/refresh pair carrying WCPMS custom claims."""
    refresh = RefreshToken.for_user(user)
    refresh["role"] = user.role
    refresh["tenant_id"] = user.tenant_id
    refresh["full_name"] = user.full_name
    return {"access": str(refresh.access_token), "refresh": str(refresh)}


# --- Cookie handling -------------------------------------------------------
def _cookie_kwargs():
    return {
        "secure": settings.JWT_COOKIE_SECURE,
        "httponly": True,
        "samesite": settings.JWT_COOKIE_SAMESITE,
        "domain": settings.JWT_COOKIE_DOMAIN,
    }


def set_jwt_cookies(response, access, refresh=None):
    """Attach the JWT pair as HTTP-only cookies (SRS §4.11)."""
    access_max_age = int(settings.SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"].total_seconds())
    response.set_cookie(
        settings.JWT_ACCESS_COOKIE, access, max_age=access_max_age, **_cookie_kwargs()
    )
    if refresh is not None:
        refresh_max_age = int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds())
        response.set_cookie(
            settings.JWT_REFRESH_COOKIE, refresh, max_age=refresh_max_age, **_cookie_kwargs()
        )
    return response


def clear_jwt_cookies(response):
    """Remove the JWT cookies on logout."""
    for name in (settings.JWT_ACCESS_COOKIE, settings.JWT_REFRESH_COOKIE):
        response.delete_cookie(name, domain=settings.JWT_COOKIE_DOMAIN, samesite=settings.JWT_COOKIE_SAMESITE)
    return response


# --- Brute-force lockout ---------------------------------------------------
def _attempts_key(identifier):
    return f"login_attempts:{identifier.lower()}"


def is_locked_out(identifier):
    """True if too many recent failed attempts for this identifier."""
    attempts = cache.get(_attempts_key(identifier), 0)
    return attempts >= settings.LOGIN_MAX_FAILED_ATTEMPTS


def register_failed_attempt(identifier):
    """Increment the failure counter; returns the new count."""
    key = _attempts_key(identifier)
    try:
        attempts = cache.incr(key)
    except ValueError:
        # Key did not exist yet — seed it with the lockout TTL.
        cache.set(key, 1, timeout=settings.LOGIN_LOCKOUT_SECONDS)
        attempts = 1
    return attempts


def reset_failed_attempts(identifier):
    """Clear the failure counter after a successful login."""
    cache.delete(_attempts_key(identifier))
