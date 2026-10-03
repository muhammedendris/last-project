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

from django.db.models import Count, Q, Sum
from django.utils import timezone

from apps.common.enums import TenantType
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
