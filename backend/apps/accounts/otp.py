"""
Email one-time-code (OTP) helpers for signup verification and password reset.

OTP is an **enhancement layered on top of** the SRS's email+password flow (the
SRS itself does not specify OTP). Codes are short-lived and kept in the Django
cache — the same store used by the brute-force lockout in :mod:`.utils` — so no
new database model or migration is required (LocMemCache locally, Redis in
dev/prod).

Security notes:

* Only a salted SHA-256 hash of the code is stored, never the plaintext.
* A per-code attempt budget bounds guessing; the key is cleared on success or
  when the budget is exhausted.
* ``generate_and_send`` returns the raw code so the *view* can echo a
  ``dev_code`` field **only when ``settings.DEBUG`` is true**. This never
  happens with DEBUG off, so production never leaks the code over the API — it
  is delivered by email exclusively.

Delivery is a branded, plain-text + HTML multipart message so the code renders
cleanly in every mail client (see :func:`_build_message`).
"""
import hashlib
import logging
import secrets
from smtplib import SMTPException

from anymail.exceptions import AnymailError
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.core.cache import cache
from django.utils.crypto import constant_time_compare

logger = logging.getLogger("wcpms")

# --- tunables --------------------------------------------------------------
OTP_TTL_SECONDS = 10 * 60          # a code is valid for 10 minutes
OTP_MAX_ATTEMPTS = 5               # wrong tries allowed before the code dies
OTP_RESEND_COOLDOWN_SECONDS = 30   # min delay between (re)sends per purpose/email

# Purposes. (Login no longer uses OTP — sign-in is single-step email+password.)
SIGNUP = "signup"
PASSWORD_RESET = "password_reset"

# Per-purpose copy. ``lead`` is the one-line explanation shown under the
# heading; ``closer`` is the reassurance line for someone who didn't ask.
_CONTENT = {
    SIGNUP: {
        "subject": "Verify your WCPMS account",
        "heading": "Verify your email",
        "lead": "Welcome to WCPMS. Use the verification code below to finish "
                "creating your account.",
        "closer": "If you didn't create a WCPMS account, you can safely ignore "
                  "this email.",
    },
    PASSWORD_RESET: {
        "subject": "Reset your WCPMS password",
        "heading": "Password reset",
        "lead": "We received a request to reset your WCPMS password. Enter the "
                "code below to choose a new password.",
        "closer": "If you didn't request a password reset, you can safely "
                  "ignore this email — your password will not change.",
    },
}

# Brand palette (kept in step with the SPA's tailwind config).
_BRAND = "#1B2A6B"
_BRAND_DARK = "#111b43"
_GOLD = "#D4AF37"
_INK = "#0f172a"
_MUTED = "#64748b"
_BG = "#f1f5f9"


# --- cache keys ------------------------------------------------------------
def _key(purpose, email):
    return f"otp:{purpose}:{email.lower()}"


def _cooldown_key(purpose, email):
    return f"otp_cooldown:{purpose}:{email.lower()}"


def _hash(code):
    """Salted hash so a cache dump never reveals live codes."""
    return hashlib.sha256(f"{code}:{settings.SECRET_KEY}".encode()).hexdigest()


# --- message rendering -----------------------------------------------------
def _plain_body(content, code):
    """Accessible plain-text fallback (no markup, no emoji)."""
    return (
        f"{content['heading']}\n\n"
        f"{content['lead']}\n\n"
        f"Your code: {code}\n"
        f"This code expires in 10 minutes.\n\n"
        f"{content['closer']}\n\n"
        f"— WCPMS · Construction Project Management"
    )


def _html_body(content, code):
    """Branded, responsive, table-based HTML email (inline styles only).

    Table layout + inline CSS is the lowest-common-denominator that renders
    consistently across Gmail, Outlook and Apple Mail. No external assets or
    emoji so the message looks clean and professional everywhere.
    """
    spaced_code = " ".join(code)  # visual spacing between digits
    return f"""\
<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head>
<body style="margin:0;padding:0;background:{_BG};">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{_BG};padding:32px 12px;font-family:Inter,Roboto,Helvetica,Arial,sans-serif;">
    <tr><td align="center">
      <table role="presentation" width="480" cellpadding="0" cellspacing="0" style="max-width:480px;width:100%;background:#ffffff;border-radius:14px;overflow:hidden;box-shadow:0 1px 3px rgba(16,24,40,0.08);">
        <!-- header -->
        <tr><td style="background:{_BRAND};padding:24px 32px;">
          <table role="presentation" cellpadding="0" cellspacing="0"><tr>
            <td style="width:36px;height:36px;background:{_GOLD};border-radius:8px;color:{_BRAND_DARK};font-weight:700;font-size:18px;text-align:center;line-height:36px;">W</td>
            <td style="padding-left:12px;color:#ffffff;font-size:18px;font-weight:600;letter-spacing:0.3px;">WCPMS</td>
          </tr></table>
        </td></tr>
        <!-- body -->
        <tr><td style="padding:32px;">
          <h1 style="margin:0 0 12px;font-size:20px;line-height:1.3;color:{_INK};">{content['heading']}</h1>
          <p style="margin:0 0 24px;font-size:15px;line-height:1.6;color:{_MUTED};">{content['lead']}</p>
          <div style="text-align:center;background:{_BG};border:1px solid #e2e8f0;border-radius:12px;padding:20px;margin:0 0 20px;">
            <div style="font-size:12px;text-transform:uppercase;letter-spacing:1.5px;color:{_MUTED};margin-bottom:8px;">Your verification code</div>
            <div style="font-size:34px;font-weight:700;letter-spacing:10px;color:{_BRAND};font-family:'Courier New',monospace;">{spaced_code}</div>
          </div>
          <p style="margin:0;font-size:13px;line-height:1.6;color:{_MUTED};">This code expires in <strong style="color:{_INK};">10 minutes</strong>. {content['closer']}</p>
        </td></tr>
        <!-- footer -->
        <tr><td style="padding:20px 32px;border-top:1px solid #eef2f7;">
          <p style="margin:0;font-size:12px;line-height:1.5;color:#94a3b8;">WCPMS — Construction Project Management.<br>This is an automated message; please do not reply.</p>
        </td></tr>
      </table>
      <p style="margin:16px 0 0;font-size:11px;color:#94a3b8;">&copy; WCPMS · Build smarter. Deliver faster.</p>
    </td></tr>
  </table>
</body>
</html>"""


def _build_message(purpose, code, to_email):
    content = _CONTENT[purpose]
    msg = EmailMultiAlternatives(
        subject=content["subject"],
        body=_plain_body(content, code),
        from_email=None,  # falls back to DEFAULT_FROM_EMAIL
        to=[to_email],
    )
    msg.attach_alternative(_html_body(content, code), "text/html")
    return msg


# --- public API ------------------------------------------------------------
def has_pending(purpose, email):
    """True if a (non-expired) code is currently outstanding."""
    return cache.get(_key(purpose, email)) is not None


def can_resend(purpose, email):
    """False during the post-send cooldown window."""
    return cache.get(_cooldown_key(purpose, email)) is None


def generate_and_send(purpose, email, extra=None):
    """Mint a 6-digit code, store its hash + ``extra`` payload, and email it.

    When ``extra`` is ``None`` any previously-stored payload is preserved (used
    by *resend*, which must keep the pending registration / user reference).

    Returns ``(code, delivered)``: the raw code so the caller can expose
    ``dev_code`` under DEBUG, and whether the message actually left the server.
    A failed send is *not* raised — the code stays valid in the cache so the
    flow can still be completed — but ``delivered`` is ``False`` so the caller
    can tell the user the mail never went out instead of leaving them staring
    at an inbox that will never receive anything.
    """
    email = email.lower()
    key = _key(purpose, email)
    if extra is None:
        existing = cache.get(key)
        extra = existing.get("extra", {}) if existing else {}

    code = f"{secrets.randbelow(1_000_000):06d}"
    cache.set(
        key,
        {"code_hash": _hash(code), "attempts": 0, "extra": extra},
        OTP_TTL_SECONDS,
    )
    cache.set(_cooldown_key(purpose, email), True, OTP_RESEND_COOLDOWN_SECONDS)

    try:
        # fail_silently=False on purpose: the except below already guarantees a
        # delivery failure can't break signup, and silencing it inside Django
        # instead made a blocked SMTP port look identical to a delivered code.
        sent = _build_message(purpose, code, email).send(fail_silently=False)
    except AnymailError as error:
        logger.error(
            "Failed sending %s OTP via %s: %s (HTTP status: %s)",
            purpose, settings.EMAIL_BACKEND, type(error).__name__, error.status_code or "unavailable",
        )
        return code, False
    except SMTPException as error:
        logger.error(
            "Failed sending %s OTP via SMTP: %s (SMTP status: %s)",
            purpose, type(error).__name__, getattr(error, "smtp_code", "unavailable"),
        )
        return code, False
    except Exception:  # pragma: no cover - email must never break the flow
        logger.exception("Failed sending %s OTP to %s", purpose, email)
        return code, False
    # Local backends return 1 even though no email reaches an inbox.
    if settings.EMAIL_BACKEND in {
        "django.core.mail.backends.console.EmailBackend",
        "django.core.mail.backends.filebased.EmailBackend",
        "django.core.mail.backends.locmem.EmailBackend",
        "django.core.mail.backends.dummy.EmailBackend",
    }:
        logger.warning("OTP email delivery is disabled by the configured mail backend")
        return code, False
    # A backend may report zero accepted recipients without raising.
    if not sent:
        logger.error("Mail backend accepted no recipient for %s OTP to %s", purpose, email)
        return code, False
    return code, True


def verify(purpose, email, code):
    """Check a submitted code.

    Returns ``(ok, reason, extra)``. ``reason`` is one of ``"expired"``,
    ``"too_many"``, ``"invalid"`` on failure (``None`` on success). On success
    the stored ``extra`` payload is returned and the key is cleared.
    """
    key = _key(purpose, email)
    record = cache.get(key)
    if not record:
        return False, "expired", None
    if record["attempts"] >= OTP_MAX_ATTEMPTS:
        cache.delete(key)
        return False, "too_many", None

    if constant_time_compare(record["code_hash"], _hash(str(code).strip())):
        cache.delete(key)
        return True, None, record.get("extra", {})

    record["attempts"] += 1
    cache.set(key, record, OTP_TTL_SECONDS)
    return False, "invalid", None
