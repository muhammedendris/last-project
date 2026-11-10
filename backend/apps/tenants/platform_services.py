"""
Platform-administration services for the Super Admin (global) role — SRS §3.4.1.

Everything here answers a question *about* the platform rather than about a
project: how many tenants exist, what they are paying, which ones are suspended,
what has been happening. All figures are **aggregates across tenants**, never a
walk through one tenant's project data — see the module note in
``apps/common/permissions.py`` on why the Super Admin is deliberately kept out
of tenant business records.

Every query runs inside :func:`bypass_tenant_scope` because there is no active
tenant on a platform request: the Super Admin has ``tenant = NULL``, and the
tenant-scoped default managers would otherwise return nothing at all.
"""
import logging
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone

from apps.common.enums import Role, TENANT_ADMIN_ROLES, TenantType
from apps.common.exceptions import BusinessRuleError
from apps.common.tenant_context import bypass_tenant_scope

from .constants import SubscriptionStatus
from .models import SubscriptionPlan, Tenant

logger = logging.getLogger("wcpms")

# A subscription only contributes to MRR while it is actually being billed. A
# trialing tenant has not paid yet and a canceled one has stopped, so neither
# counts — this is the standard "committed monthly recurring revenue" reading.
MRR_STATUSES = (SubscriptionStatus.ACTIVE,)

# Window used for the "new this month" delta on the tenant KPI card.
GROWTH_WINDOW_DAYS = 30


def platform_metrics():
    """Global KPI snapshot for the Super Admin dashboard.

    Returns tenant counts (total / active / suspended, and a per-type
    breakdown), portfolio-wide project counts, MRR, and the plan distribution.
    """
    from apps.accounts.models import User
    from apps.projects.models import Project

    since = timezone.now() - timedelta(days=GROWTH_WINDOW_DAYS)

    with bypass_tenant_scope():
        tenant_agg = Tenant.objects.aggregate(
            total=Count("id"),
            active=Count("id", filter=Q(is_active=True)),
            suspended=Count("id", filter=Q(is_active=False)),
            new_recent=Count("id", filter=Q(created_at__gte=since)),
            clients=Count("id", filter=Q(tenant_type=TenantType.CLIENT)),
            contractors=Count("id", filter=Q(tenant_type=TenantType.CONTRACTOR)),
            consultants=Count("id", filter=Q(tenant_type=TenantType.CONSULTANT)),
        )

        # Project counts are deliberately aggregate-only — a total, not a list.
        project_agg = Project.all_objects.aggregate(
            total=Count("id"),
            active=Count("id", filter=Q(status__in=["planned", "in_progress"])),
        )

        users_total = User.objects.filter(is_active=True).exclude(tenant__isnull=True).count()

        # MRR: sum the list price of every actively-billed subscription.
        mrr = (
            SubscriptionPlan.objects.filter(
                subscriptions__status__in=MRR_STATUSES,
                subscriptions__tenant__is_active=True,
            ).aggregate(total=Sum("price_monthly"))["total"]
            or Decimal("0")
        )

        # Plan distribution across *all* tenants, including those with no
        # subscription row yet (counted as unassigned).
        plan_rows = list(
            SubscriptionPlan.objects.annotate(
                tenants=Count("subscriptions", filter=Q(subscriptions__tenant__is_active=True))
            )
            .order_by("price_monthly")
            .values("code", "name", "price_monthly", "currency", "tenants")
        )
        paying_tenants = Tenant.objects.filter(
            is_active=True, subscription__status__in=MRR_STATUSES
        ).count()
        trialing_tenants = Tenant.objects.filter(
            is_active=True, subscription__status=SubscriptionStatus.TRIALING
        ).count()
        past_due_tenants = Tenant.objects.filter(
            subscription__status=SubscriptionStatus.PAST_DUE
        ).count()

    currency = plan_rows[0]["currency"] if plan_rows else "ETB"
    return {
        "tenants": {
            "total": tenant_agg["total"],
            "active": tenant_agg["active"],
            "suspended": tenant_agg["suspended"],
            "new_last_30_days": tenant_agg["new_recent"],
            "by_type": {
                "client": tenant_agg["clients"],
                "contractor": tenant_agg["contractors"],
                "consultant": tenant_agg["consultants"],
            },
        },
        "projects": {
            "total": project_agg["total"],
            "active": project_agg["active"],
        },
        "users": {"total": users_total},
        "revenue": {
            "mrr": str(mrr),
            "arr": str(mrr * 12),
            "currency": currency,
            "paying_tenants": paying_tenants,
            "trialing_tenants": trialing_tenants,
            "past_due_tenants": past_due_tenants,
        },
        "plans": [
            {
                "code": row["code"],
                "name": row["name"],
                "price_monthly": str(row["price_monthly"]),
                "tenants": row["tenants"],
            }
            for row in plan_rows
        ],
        "generated_at": timezone.now(),
    }


def tenant_directory_queryset():
    """Every tenant, with subscription and per-tenant counts pre-computed.

    One annotated query rather than N+1 lookups per row, since this feeds a
    table that lists the whole platform.
    """
    with bypass_tenant_scope():
        return (
            Tenant.objects.select_related("subscription", "subscription__plan")
            .annotate(
                user_count=Count("users", filter=Q(users__is_active=True), distinct=True),
                project_count=Count("projects", distinct=True),
            )
            .order_by("-created_at")
        )


def set_tenant_active(tenant, *, active, actor=None, reason=""):
    """Suspend or reactivate a tenant (platform-level, audited).

    Suspension is a soft switch on ``Tenant.is_active``: the workspace and all
    its data stay intact, but the tenant is off the platform. Nothing is
    deleted, so the action is fully reversible — which is why it does not need a
    destructive-operation confirmation.
    """
    from apps.audit.services import record_audit
    from apps.notifications.services import notify

    if tenant.is_active == active:
        state = "active" if active else "suspended"
        raise BusinessRuleError(detail=f"{tenant.name} is already {state}.")

    tenant.is_active = active
    tenant.save(update_fields=["is_active", "updated_at"])

    action = "activate" if active else "suspend"
    record_audit(
        actor=actor,
        tenant_id=tenant.id,
        action=action,
        entity="Tenant",
        entity_id=tenant.id,
        details={"name": tenant.name, "reason": reason},
    )
    # Best-effort courtesy notice into the tenant's own feed.
    notify(
        tenant_id=tenant.id,
        title="Workspace reactivated" if active else "Workspace suspended",
        message=(
            f"Your workspace has been reactivated by the platform administrator."
            if active
            else "Your workspace has been suspended by the platform administrator. "
            "Please contact support."
        ),
        level="info" if active else "warning",
    )
    return tenant


def assign_plan(tenant, plan_code, *, actor=None):
    """Move a tenant onto a plan directly, without taking a payment.

    This is the Super Admin's enterprise-contract / goodwill path. Tenant admins
    cannot reach it: ``start_plan_change`` refuses ``provider=manual`` on a paid
    plan unless the caller is a Super Admin, so this stays a platform-only
    capability rather than a free-upgrade hole.
    """
    from apps.audit.services import record_audit

    from . import billing
    from .constants import PaymentProvider

    with bypass_tenant_scope():
        subscription = billing.change_plan(
            tenant, plan_code, provider=PaymentProvider.MANUAL
        )
    record_audit(
        actor=actor,
        tenant_id=tenant.id,
        action="update",
        entity="TenantSubscription",
        entity_id=subscription.id,
        details={"tenant": tenant.name, "plan": plan_code, "granted": True},
    )
    return subscription


def platform_activity(limit=25):
    """Most recent audit entries across every tenant, for the activity feed."""
    from apps.audit.models import AuditLog

    with bypass_tenant_scope():
        return list(
            AuditLog.objects.select_related("actor", "tenant").order_by("-created_at")[:limit]
        )


@transaction.atomic
def save_platform_user(data, *, actor, user_id=None):
    """Manage platform accounts with serialized administrator/quota guards."""
    from apps.accounts.models import User
    from apps.audit.services import record_audit
    from rest_framework.exceptions import PermissionDenied, ValidationError
    from .services import check_user_quota

    # Lock the administrator set before changing membership. Concurrent admins
    # cannot disable one another and leave the platform without an active admin.
    admins = list(User.objects.select_for_update().filter(role=Role.SUPER_ADMIN).order_by("pk"))
    if not any(admin.pk == actor.pk and admin.is_active for admin in admins):
        raise PermissionDenied("An active platform administrator is required.")
    # Lock the nullable tenant separately: PostgreSQL cannot lock the nullable
    # side of the outer join produced by select_related("tenant").
    user = User.objects.select_for_update().get(pk=user_id) if user_id else None
    tenant_id = user.tenant_id if user else getattr(data.get("tenant"), "pk", None)
    tenant = Tenant.objects.select_for_update().get(pk=tenant_id) if tenant_id else None
    new_role = data.get("role", user.role if user else None)
    new_active = data.get("is_active", user.is_active if user else True)
    if user:
        if user.pk == actor.pk and (not new_active or new_role != user.role):
            raise ValidationError("You cannot disable or change the role of your own administrator account.")
        losing_admin = user.is_active and user.role in TENANT_ADMIN_ROLES and (not new_active or new_role not in TENANT_ADMIN_ROLES)
        if tenant and losing_admin and not User.objects.filter(tenant=tenant, role__in=TENANT_ADMIN_ROLES, is_active=True).exclude(pk=user.pk).exists():
            raise ValidationError("Keep at least one active administrator in this organisation.")
    if tenant and new_active and (user is None or not user.is_active):
        if not tenant.is_active:
            raise ValidationError("Reactivate the organisation before activating its users.")
        check_user_quota(tenant)

    before = {key: getattr(user, key) for key in ("role", "is_active", "email")} if user else None
    password = data.pop("password", None)
    if user is None:
        user = User(**data)
        user.set_password(password)
    else:
        for key, value in data.items():
            setattr(user, key, value)
    user.is_staff = user.role == Role.SUPER_ADMIN
    user.is_superuser = user.role == Role.SUPER_ADMIN
    user.full_clean(exclude=["password"])
    user.save()
    after = {key: getattr(user, key) for key in ("role", "is_active", "email")}
    record_audit(actor=actor, tenant_id=user.tenant_id, entity="User", entity_id=user.pk,
                 action="create" if before is None else ("role_change" if before["role"] != user.role else "update"),
                 details={"name": user.full_name, "before": before, "after": after})
    return user


def system_status():
    """Live dependency probes and non-secret deployment configuration (§3.4.1)."""
    import secrets
    import time
    from django.conf import settings
    from django.core.cache import cache
    from django.db import connection

    checks = []
    for name in ("Database", "Cache"):
        started = time.monotonic()
        key = "platform-health:" + secrets.token_hex(8)
        try:
            if name == "Database":
                with connection.cursor() as cursor:
                    cursor.execute("SELECT 1")
                    assert cursor.fetchone()[0] == 1
            else:
                cache.set(key, "ok", timeout=30)
                assert cache.get(key) == "ok"
            state = "healthy"
        except Exception:
            state = "unavailable"
        finally:
            if name == "Cache":
                try:
                    cache.delete(key)
                except Exception:
                    pass
        checks.append({"name": name, "status": state, "latency_ms": round((time.monotonic() - started) * 1000, 1)})
    return {
        "checked_at": timezone.now(),
        "status": "healthy" if all(item["status"] == "healthy" for item in checks) else "degraded",
        "checks": checks,
        "configuration": {
            "environment": "Development" if settings.DEBUG else "Production",
            "currency": settings.DEFAULT_CURRENCY,
            "timezone": settings.TIME_ZONE,
            "database": connection.vendor,
            "cache": "In-process cache" if "locmem" in settings.CACHES["default"]["BACKEND"] else "Shared cache",
            "email": "Console delivery" if "console" in settings.EMAIL_BACKEND else "Configured email backend",
            "secure_cookies": settings.JWT_COOKIE_SECURE,
            "access_token_minutes": settings.SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"].total_seconds() / 60,
            "refresh_token_days": settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds() / 86400,
            "background_jobs": "Inline execution" if getattr(settings, "CELERY_TASK_ALWAYS_EAGER", False) else "Background workers (heartbeat not checked)",
        },
        "backup": {"status": "not_monitored", "daily_backup_required": True, "recovery_window_days": 7},
    }
