"""
Subscription quota enforcement (SRS §3.2: "metered usage limits per tenant").

These helpers are called by the create paths of quota-bearing resources
(projects, users) and surface a ``QuotaExceededError`` (HTTP 402) when a
tenant's plan limit is reached, prompting an upgrade.
"""
from apps.common.exceptions import QuotaExceededError
from apps.common.tenant_context import bypass_tenant_scope

from .constants import DEFAULT_PLAN_CATALOGUE, PlanCode, SubscriptionStatus
from .models import SubscriptionPlan, TenantSubscription


def ensure_plans_seeded():
    """Create the default plan catalogue if it does not yet exist."""
    for spec in DEFAULT_PLAN_CATALOGUE:
        SubscriptionPlan.objects.get_or_create(
            code=spec["code"],
            defaults={
                "name": spec["name"],
                "price_monthly": spec["price_monthly"],
                "max_projects": spec["max_projects"],
                "max_users": spec["max_users"],
                "max_storage_mb": spec["max_storage_mb"],
                "features": spec["features"],
                "is_active": True,
            },
        )


def get_or_create_subscription(tenant, plan_code=PlanCode.FREE):
    """Return the tenant's subscription, creating a Free one if missing."""
    try:
        return tenant.subscription
    except TenantSubscription.DoesNotExist:
        ensure_plans_seeded()
        plan = SubscriptionPlan.objects.get(code=plan_code)
        return TenantSubscription.objects.create(
            tenant=tenant, plan=plan, status=SubscriptionStatus.TRIALING
        )


def _count_projects(tenant):
    from apps.projects.models import Project

    with bypass_tenant_scope():
        return Project.all_objects.filter(tenant_id=tenant.id).count()


def _count_users(tenant):
    from apps.accounts.models import User

    return User.objects.filter(tenant_id=tenant.id, is_active=True).count()


def _used_storage_mb(tenant):
    from django.db.models import Sum

    from apps.documents.models import Document

    with bypass_tenant_scope():
        total = (
            Document.all_objects.filter(tenant_id=tenant.id).aggregate(
                total=Sum("size_bytes")
            )["total"]
            or 0
        )
    return total / (1024 * 1024)


def get_usage(tenant):
    """Return a usage/limit snapshot for the tenant's dashboard & gating."""
    subscription = get_or_create_subscription(tenant)
    plan = subscription.plan
    return {
        "plan": plan.code,
        "plan_name": plan.name,
        "status": subscription.status,
        "projects": {"used": _count_projects(tenant), "limit": plan.max_projects},
        "users": {"used": _count_users(tenant), "limit": plan.max_users},
        "storage_mb": {
            "used": round(_used_storage_mb(tenant), 2),
            "limit": plan.max_storage_mb,
        },
    }


def _assert_within_limit(used, limit, resource):
    if limit is not None and used >= limit:
        raise QuotaExceededError(
            detail=(
                f"Your plan allows up to {limit} {resource}. "
                f"You have reached this limit — please upgrade your subscription."
            )
        )


def check_project_quota(tenant):
    """Raise QuotaExceededError if creating another project exceeds the plan."""
    subscription = get_or_create_subscription(tenant)
    _assert_within_limit(_count_projects(tenant), subscription.plan.max_projects, "projects")


def check_user_quota(tenant):
    """Raise QuotaExceededError if adding another user exceeds the plan."""
    subscription = get_or_create_subscription(tenant)
    _assert_within_limit(_count_users(tenant), subscription.plan.max_users, "users")


def check_storage_quota(tenant, incoming_bytes, replaced_bytes=0):
    limit = get_or_create_subscription(tenant).plan.max_storage_mb
    projected = _used_storage_mb(tenant) + (incoming_bytes - replaced_bytes) / (1024 * 1024)
    if limit is not None and projected > limit:
        raise QuotaExceededError(detail="This upload exceeds your storage allowance. Remove unused documents or upgrade your plan.")
