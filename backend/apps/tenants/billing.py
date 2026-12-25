"""
Billing service — subscription plan changes and payment-provider checkout.

Three paths are supported:

* ``chapa`` — the default for paid plans (SRS §1.7.3). A hosted Chapa checkout
  is initialised server-side and the plan activates only once the charge has
  been *verified* against Chapa.
* ``stripe`` — creates a Stripe Checkout Session when a secret key is
  configured; finalised the same way, via ``apply_successful_payment``.
* ``manual`` — switches the plan immediately. Used for the Free tier (nothing
  to charge) and for Super Admin grants. It is deliberately **not** available
  to a tenant admin for a paid plan, which would otherwise be a free upgrade.

Chapa authorises both ``transaction/initialize`` and ``transaction/verify``
with the **secret** key, so every call here is server-side. Chapa's public key
(``CHAPUBK…``) only drives its client-side inline widget and can do neither.
"""
import logging
import re
import uuid
from datetime import timedelta
from decimal import Decimal, InvalidOperation

import requests
from django.conf import settings
from django.db import transaction as db_transaction
from django.utils import timezone

from apps.common.exceptions import BusinessRuleError, TenantIsolationError

from .constants import PaymentProvider, SubscriptionStatus
from .models import ChapaTransaction, SubscriptionPlan
from .services import get_or_create_subscription

logger = logging.getLogger("wcpms")

# A paid period granted per successful charge. Chapa's initialize call is a
# one-off payment, so each verified charge buys one month.
BILLING_PERIOD_DAYS = 30


def _get_active_plan(plan_code):
    plan = SubscriptionPlan.objects.filter(code=plan_code, is_active=True).first()
    if plan is None:
        raise BusinessRuleError(detail=f"Unknown or inactive plan '{plan_code}'.")
    return plan


def change_plan(tenant, plan_code, provider=PaymentProvider.MANUAL):
    """Switch a tenant onto ``plan_code`` immediately (no payment taken)."""
    plan = _get_active_plan(plan_code)
    return _set_subscription_plan(tenant, plan, provider)


def _set_subscription_plan(tenant, plan, provider):
    """Apply a selected catalogue row after eligibility/payment validation."""
    subscription = get_or_create_subscription(tenant)
    subscription.plan = plan
    subscription.provider = provider
    subscription.status = SubscriptionStatus.ACTIVE
    subscription.started_at = subscription.started_at or timezone.now()
    subscription.save()
    return subscription


def start_plan_change(tenant, plan_code, provider=PaymentProvider.CHAPA, user=None,
                      allow_manual=False):
    """Entry point behind ``POST /tenants/subscribe/``.

    Returns either ``{"mode": "applied", "subscription": …}`` when the plan took
    effect at once, or ``{"mode": "checkout", "checkout": …}`` when the caller
    must be redirected to the provider to pay first.
    """
    plan = _get_active_plan(plan_code)

    # Nothing to charge for the Free tier — switch straight away.
    if plan.price_monthly <= 0:
        return {
            "mode": "applied",
            "subscription": change_plan(tenant, plan.code, provider=PaymentProvider.MANUAL),
        }

    if provider == PaymentProvider.MANUAL:
        # Guard the free-upgrade hole: only a platform admin may grant a paid
        # plan without a payment.
        if not allow_manual:
            raise BusinessRuleError(
                detail="Paid plans must be completed through checkout."
            )
        return {
            "mode": "applied",
            "subscription": change_plan(tenant, plan.code, provider=PaymentProvider.MANUAL),
        }

    return {
        "mode": "checkout",
        "checkout": create_checkout_session(tenant, plan.code, provider=provider, user=user),
    }


def create_checkout_session(tenant, plan_code, provider=PaymentProvider.CHAPA, user=None):
    """Create a hosted-checkout session and return a redirect URL.

    Returns ``{"provider", "checkout_url", "tx_ref"|"session_id"}``. The
    subscription becomes active only once the provider confirms payment.
    """
    plan = _get_active_plan(plan_code)

    if provider == PaymentProvider.CHAPA:
        return _create_chapa_session(tenant, plan, user=user)
    if provider == PaymentProvider.STRIPE:
        return _create_stripe_session(tenant, plan)

    raise BusinessRuleError(
        detail=f"Payment provider '{provider}' is not configured for online checkout."
    )


# --------------------------------------------------------------------- Chapa
def _chapa_secret_key():
    """Return the configured Chapa secret key, sanitised.

    Environment values are often pasted with surrounding quotes, a trailing
    newline, or an accidental ``Bearer `` prefix. Chapa rejects all of those as
    an invalid API key, so normalise before building the auth header.
    """
    key = str(getattr(settings, "CHAPA_SECRET_KEY", "") or "").strip()
    if len(key) >= 2 and key[0] == key[-1] and key[0] in "\"'":
        key = key[1:-1].strip()
    if key.lower().startswith("bearer "):
        key = key[7:].strip()
    return key


def _chapa_base_url():
    url = str(getattr(settings, "CHAPA_BASE_URL", "") or "https://api.chapa.co/v1").strip()
    return url.rstrip("/") or "https://api.chapa.co/v1"


def _chapa_key_kind(key):
    """Describe the configured key without ever logging its value."""
    if key.startswith("CHASECK_TEST-"):
        return "test secret key"
    if key.startswith("CHASECK-"):
        return "live secret key"
    if key.startswith("CHAPUBK_TEST-"):
        return "TEST PUBLIC key (wrong — CHAPA_SECRET_KEY must be the secret key)"
    if key.startswith("CHAPUBK-"):
        return "LIVE PUBLIC key (wrong — CHAPA_SECRET_KEY must be the secret key)"
    return "unrecognised key format"


def _chapa_headers():
    return {
        "Authorization": f"Bearer {_chapa_secret_key()}",
        "Content-Type": "application/json",
    }


def _require_chapa_config():
    key = _chapa_secret_key()
    if not key:
        raise BusinessRuleError(
            detail="Chapa is not configured on this server. Set CHAPA_SECRET_KEY "
                   "(the CHASECK… secret key) in the backend environment."
        )
    if key.startswith("CHAPUBK"):
        raise BusinessRuleError(
            detail="CHAPA_SECRET_KEY is set to a Chapa PUBLIC key (CHAPUBK…). "
                   "Use the SECRET key from the Chapa dashboard instead: "
                   "CHASECK_TEST-… for test mode or CHASECK-… for live."
        )
    if not key.startswith("CHASECK"):
        raise BusinessRuleError(
            detail="CHAPA_SECRET_KEY does not look like a Chapa secret key "
                   "(expected CHASECK_TEST-… or CHASECK-…). Check the value set "
                   "on the backend environment."
        )


def _json_body(response):
    try:
        body = response.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


def _as_decimal(value):
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None


# Chapa validates its free-text fields against a restricted character set:
# letters, numbers, hyphens, underscores, spaces and dots only. An em dash or an
# ampersand in a tenant name is enough to get the whole request rejected.
_CHAPA_DISALLOWED = re.compile(r"[^A-Za-z0-9 ._-]+")


def _chapa_text(value, limit=100):
    """Reduce free text to the character set Chapa's validator accepts."""
    cleaned = _CHAPA_DISALLOWED.sub(" ", str(value or ""))
    return " ".join(cleaned.split())[:limit]


# Chapa resolves the email's domain, so RFC 2606/6761 reserved TLDs — which by
# definition never resolve — always fail validation. The demo dataset uses
# ``…@acme.demo``, hence this guard rather than passing the address through.
_UNROUTABLE_TLDS = {"demo", "local", "localhost", "test", "example", "invalid"}


def _payer_email(user, tenant):
    """Pick an address Chapa will accept, or ``None`` to omit the optional field."""
    for candidate in (getattr(user, "email", ""), tenant.contact_email):
        candidate = (candidate or "").strip()
        if "@" not in candidate:
            continue
        tld = candidate.rsplit("@", 1)[-1].rsplit(".", 1)[-1].lower()
        if tld not in _UNROUTABLE_TLDS:
            return candidate
    # Demo tenants have unroutable addresses: use the configured fallback so the
    # receipt still lands somewhere, otherwise omit it (Chapa treats it optional).
    return getattr(settings, "CHAPA_FALLBACK_EMAIL", "") or None


def _create_chapa_session(tenant, plan, user=None):
    """Initialise a Chapa transaction and return its hosted checkout URL."""
    _require_chapa_config()

    tx_ref = f"wcpms-{tenant.id}-{uuid.uuid4().hex[:16]}"
    txn = ChapaTransaction.objects.create(
        tenant=tenant,
        plan=plan,
        tx_ref=tx_ref,
        amount=plan.price_monthly,
        currency=plan.currency,
        initiated_by=user if getattr(user, "pk", None) else None,
    )

    full_name = (getattr(user, "full_name", "") or tenant.name).strip()
    first_name, _, last_name = full_name.partition(" ")
    payload = {
        "amount": str(plan.price_monthly),
        "currency": plan.currency,
        "first_name": _chapa_text(first_name, 50) or "WCPMS",
        "last_name": _chapa_text(last_name, 50) or "Customer",
        "tx_ref": tx_ref,
        "callback_url": f"{settings.BACKEND_URL}/api/v1/tenants/chapa/callback/",
        # Chapa immediately leaves its success screen when return_url is set,
        # preventing the customer from using Chapa's own receipt controls. The
        # SPA stays open in the original tab and polls verification instead.
        "customization": {
            # Chapa caps the modal title, so keep it short.
            "title": _chapa_text("WCPMS plan", 16),
            "description": _chapa_text(f"{plan.name} plan for {tenant.name}", 100),
        },
    }
    payer_email = _payer_email(user, tenant)
    if payer_email:
        payload["email"] = payer_email

    try:
        response = requests.post(
            f"{_chapa_base_url()}/transaction/initialize",
            json=payload,
            headers=_chapa_headers(),
            timeout=settings.CHAPA_TIMEOUT_SECONDS,
        )
    except requests.RequestException as exc:
        _fail(txn, {"error": str(exc)})
        logger.warning("Chapa initialize unreachable for %s: %s", tx_ref, exc)
        raise BusinessRuleError(
            detail="Could not reach Chapa to start the payment. Please try again."
        ) from exc

    body = _json_body(response)
    checkout_url = (body.get("data") or {}).get("checkout_url")
    if response.status_code >= 400 or not checkout_url:
        _fail(txn, body)
        logger.warning(
            "Chapa rejected initialize for %s (HTTP %s, key=%s): %s",
            tx_ref, response.status_code, _chapa_key_kind(_chapa_secret_key()), body,
        )
        message = body.get("message") or "Chapa rejected the payment request."
        if "api key" in message.lower() or response.status_code in (401, 403):
            message = (
                f"{message} The backend sent a {_chapa_key_kind(_chapa_secret_key())}. "
                "Check CHAPA_SECRET_KEY on the backend service (secret key, no "
                "quotes or spaces), and confirm the Chapa business is active for "
                "that key's mode (test keys start with CHASECK_TEST-)."
            )
        raise BusinessRuleError(detail=message)

    txn.checkout_url = checkout_url
    txn.raw_response = body
    txn.save(update_fields=["checkout_url", "raw_response", "updated_at"])

    # Record the intended provider now; the plan itself changes only on verify.
    subscription = get_or_create_subscription(tenant)
    if subscription.provider != PaymentProvider.CHAPA:
        subscription.provider = PaymentProvider.CHAPA
        subscription.save(update_fields=["provider", "updated_at"])

    return {
        "provider": PaymentProvider.CHAPA,
        "checkout_url": checkout_url,
        "tx_ref": tx_ref,
        "amount": str(plan.price_monthly),
        "currency": plan.currency,
    }


def _fail(txn, body):
    txn.status = ChapaTransaction.Status.FAILED
    txn.raw_response = body
    txn.verified_at = timezone.now()
    txn.save(update_fields=["status", "raw_response", "verified_at", "updated_at"])


@db_transaction.atomic
def verify_chapa_payment(tx_ref, expected_tenant_id=None):
    """Verify a Chapa charge and activate the plan only if it really paid.

    Called from two places — Chapa's ``callback_url`` and the SPA when the
    shopper lands back on ``/billing`` — so it is idempotent: once a transaction
    is recorded successful the plan change is not reapplied.

    ``expected_tenant_id`` pins the reference to the caller's own tenant, so one
    tenant admin cannot settle (or inspect) another tenant's transaction.
    """
    txn = (
        ChapaTransaction.objects.select_for_update()
        .filter(tx_ref=tx_ref)
        .select_related("plan", "tenant")
        .first()
    )
    if txn is None:
        raise BusinessRuleError(detail="Unknown payment reference.")
    if expected_tenant_id is not None and txn.tenant_id != expected_tenant_id:
        raise TenantIsolationError(detail="This payment belongs to another organisation.")
    if txn.status == ChapaTransaction.Status.SUCCESS:
        return txn  # already settled — nothing more to do

    _require_chapa_config()

    try:
        response = requests.get(
            f"{_chapa_base_url()}/transaction/verify/{tx_ref}",
            headers=_chapa_headers(),
            timeout=settings.CHAPA_TIMEOUT_SECONDS,
        )
    except requests.RequestException as exc:
        logger.warning("Chapa verify unreachable for %s: %s", tx_ref, exc)
        raise BusinessRuleError(
            detail="Could not reach Chapa to confirm the payment. Please try again."
        ) from exc

    body = _json_body(response)
    data = body.get("data") or {}

    # Never trust the redirect or the callback body: the charge counts only if
    # Chapa itself reports success for the amount and currency we asked for.
    paid = body.get("status") == "success" and data.get("status") == "success"
    charged = _as_decimal(data.get("amount"))
    amount_ok = charged is not None and charged >= txn.amount
    currency_ok = str(data.get("currency") or txn.currency).upper() == txn.currency.upper()

    txn.raw_response = body
    txn.verified_at = timezone.now()
    txn.chapa_reference = str(data.get("reference") or data.get("ref_id") or "")

    if not (paid and amount_ok and currency_ok):
        txn.status = ChapaTransaction.Status.FAILED
        txn.save(update_fields=[
            "status", "raw_response", "verified_at", "chapa_reference", "updated_at",
        ])
        if paid and not (amount_ok and currency_ok):
            logger.error(
                "Chapa reported success for %s but charge did not match the plan "
                "(expected %s %s, got %s %s)",
                tx_ref, txn.amount, txn.currency, data.get("amount"), data.get("currency"),
            )
        return txn

    txn.status = ChapaTransaction.Status.SUCCESS
    txn.save(update_fields=[
        "status", "raw_response", "verified_at", "chapa_reference", "updated_at",
    ])

    apply_successful_payment(
        txn.tenant_id,
        txn.plan.code,
        external_subscription_id=txn.chapa_reference,
        provider=PaymentProvider.CHAPA,
    )
    return txn


# -------------------------------------------------------------------- Stripe
def _create_stripe_session(tenant, plan):
    if not settings.STRIPE_SECRET_KEY:
        raise BusinessRuleError(detail="Stripe is not configured on this server.")

    import stripe

    stripe.api_key = settings.STRIPE_SECRET_KEY
    subscription = get_or_create_subscription(tenant)

    session = stripe.checkout.Session.create(
        mode="subscription",
        customer_email=tenant.contact_email or None,
        client_reference_id=str(tenant.id),
        line_items=[
            {
                "price_data": {
                    "currency": plan.currency.lower(),
                    "product_data": {"name": f"WCPMS {plan.name} plan"},
                    "recurring": {"interval": "month"},
                    "unit_amount": int(plan.price_monthly * 100),
                },
                "quantity": 1,
            }
        ],
        metadata={"tenant_id": str(tenant.id), "plan_code": plan.code},
        success_url=f"{settings.FRONTEND_URL}/billing?status=success",
        cancel_url=f"{settings.FRONTEND_URL}/billing?status=cancel",
    )

    subscription.provider = PaymentProvider.STRIPE
    subscription.external_customer_id = session.get("customer") or ""
    subscription.save(update_fields=["provider", "external_customer_id", "updated_at"])

    return {
        "provider": PaymentProvider.STRIPE,
        "checkout_url": session["url"],
        "session_id": session["id"],
    }


def apply_successful_payment(tenant_id, plan_code, external_subscription_id="",
                             provider=PaymentProvider.STRIPE,
                             period_days=BILLING_PERIOD_DAYS):
    """Finalise a subscription after a verified payment."""
    from .models import Tenant

    tenant = Tenant.objects.get(pk=tenant_id)
    # A checkout may have been paid before the operator retired its tier.
    # Honour verified existing payments while new checkout/plan grants still
    # go through _get_active_plan and reject unavailable tiers.
    plan = SubscriptionPlan.objects.filter(code=plan_code).first()
    if plan is None:
        raise BusinessRuleError(detail="The paid subscription tier no longer exists.")
    subscription = _set_subscription_plan(tenant, plan, provider)
    subscription.current_period_end = timezone.now() + timedelta(days=period_days)
    if external_subscription_id:
        subscription.external_subscription_id = external_subscription_id
    subscription.save(update_fields=[
        "current_period_end", "external_subscription_id", "updated_at",
    ])
    return subscription
