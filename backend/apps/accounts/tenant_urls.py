"""
Tenant-scoped member management routes — ``/api/v1/tenant/``.

Sub-user creation is a *tenant administration* concern rather than an
authentication one, so it is mounted here in addition to the historical
``/api/v1/auth/users/`` path that the SPA already calls. Both prefixes serve the
same :class:`~apps.accounts.views.UserViewSet`, so the RBAC rules cannot drift
between them.

    GET    /api/v1/tenant/users/                   list this tenant's members
    POST   /api/v1/tenant/users/                   invite a sub-user (admin only)
    PATCH  /api/v1/tenant/users/{id}/              edit / deactivate (admin only)
    DELETE /api/v1/tenant/users/{id}/              soft-deactivate (admin only)
    GET    /api/v1/tenant/users/assignable-roles/  roles the caller may assign
"""
from rest_framework.routers import DefaultRouter

from .views import UserViewSet

router = DefaultRouter()
router.register("users", UserViewSet, basename="tenant-user")

urlpatterns = router.urls
