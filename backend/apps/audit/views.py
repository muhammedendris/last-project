"""Read-only audit-log API (append-only; never mutated via the API)."""
from rest_framework import viewsets

from apps.common.pagination import DefaultPagination
from apps.common.permissions import IsTenantAdmin

from .models import AuditLog
from .serializers import AuditLogSerializer


class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    """List/retrieve audit entries for the current tenant (admins only)."""

    serializer_class = AuditLogSerializer
    permission_classes = [IsTenantAdmin]
    pagination_class = DefaultPagination
    filterset_fields = ["action", "entity"]
    search_fields = ["entity", "entity_id"]

    def get_queryset(self):
        user = self.request.user
        if getattr(user, "is_super_admin", False):
            return AuditLog.objects.all()
        return AuditLog.objects.filter(tenant_id=user.tenant_id)
