"""
Root URL configuration for WCPMS.

All application endpoints are mounted under ``/api/v1/`` and grouped by
subsystem (SRS §4.3). OpenAPI schema and Swagger UI are exposed for
developer documentation (SRS §3.8.4).
"""
from django.conf import settings
from django.conf.urls.static import static
from apps.common.files import PrivateMediaView
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularSwaggerView,
)
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


@api_view(["GET"])
@permission_classes([AllowAny])
def health_check(_request):
    """Lightweight liveness probe used by load balancers / Docker healthchecks."""
    return Response({"status": "ok", "service": "wcpms-api", "version": "1.0.0"})


api_v1_patterns = [
    path("auth/", include("apps.accounts.urls")),
    # Sub-user (member) management. Listed ahead of "tenants/" so the singular
    # prefix is matched on its own terms rather than by the tenant router.
    path("tenant/", include("apps.accounts.tenant_urls")),
    path("tenants/", include("apps.tenants.urls")),
    # Directory of registered Consultant organisations a Client can appoint
    # from. Mounted at the root, not under "tenants/", because it looks *out*
    # at other organisations rather than administering the caller's own.
    path("consultants/", include("apps.tenants.directory_urls")),
    # Super Admin platform administration (tenant lifecycle, subscriptions,
    # global metrics and audit feed). Separate prefix, IsSuperAdmin throughout.
    path("platform/", include("apps.tenants.platform_urls")),
    path("projects/", include("apps.projects.urls")),
    path("budget/", include("apps.budget.urls")),
    path("workforce/", include("apps.workforce.urls")),
    path("materials/", include("apps.materials.urls")),
    path("documents/", include("apps.documents.urls")),
    path("notifications/", include("apps.notifications.urls")),
    path("bidding/", include("apps.bidding.urls")),
    path("payments/", include("apps.payments.urls")),
    path("reports/", include("apps.reports.urls")),
    path("recommendations/", include("apps.recommendations.urls")),
    path("audit/", include("apps.audit.urls")),
]

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health_check, name="health-check"),
    path("api/v1/", include((api_v1_patterns, "api"), namespace="v1")),
    # OpenAPI schema + Swagger UI
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(url_name="schema"),
        name="swagger-ui",
    ),
]

urlpatterns += [path(settings.MEDIA_URL.lstrip("/") + "<path:path>", PrivateMediaView.as_view(), name="private-media")]
