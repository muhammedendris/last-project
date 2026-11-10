"""
Super Admin platform-administration routes — ``/api/v1/platform/``.

Kept separate from ``tenants/urls.py`` because the audience is different: those
routes serve a tenant looking at its own organisation, these serve the platform
operator looking across all of them. Every route here requires
``IsSuperAdmin``.
"""
from django.urls import path
from rest_framework.routers import DefaultRouter

from .platform_views import (
    PlatformActivityView,
    PlatformMetricsView,
    PlatformSubscriptionViewSet,
    PlatformTenantViewSet,
    PlatformUserViewSet,
    PlatformPlanViewSet,
    PlatformAuditViewSet,
    PlatformSystemView,
)

router = DefaultRouter()
router.register("tenants", PlatformTenantViewSet, basename="platform-tenant")
router.register("subscriptions", PlatformSubscriptionViewSet, basename="platform-subscription")
router.register("users", PlatformUserViewSet, basename="platform-user")
router.register("plans", PlatformPlanViewSet, basename="platform-plan")
router.register("audit", PlatformAuditViewSet, basename="platform-audit")

urlpatterns = [
    path("metrics/", PlatformMetricsView.as_view(), name="platform-metrics"),
    path("activity/", PlatformActivityView.as_view(), name="platform-activity"),
    path("system/", PlatformSystemView.as_view(), name="platform-system"),
] + router.urls
