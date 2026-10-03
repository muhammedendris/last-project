"""Materials API: catalog + stock movements (recorded via the service)."""
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.common.enums import Role
from apps.common.permissions import DenyTenantBusinessData, RoleBasedAccessPermission
from apps.common.viewsets import TenantScopedModelViewSet

from . import services
from .models import Material, MaterialMovement
from .serializers import MaterialMovementSerializer, MaterialSerializer

MATERIAL_WRITE_ROLES = {Role.CONTRACTOR_ADMIN, Role.CONTRACTOR_PM, Role.SITE_ENGINEER}

# Stock and supplier pricing are commercially sensitive tenant data — closed to
# the platform administrator.
MATERIAL_PERMISSIONS = [RoleBasedAccessPermission, DenyTenantBusinessData]


class MaterialViewSet(TenantScopedModelViewSet):
    serializer_class = MaterialSerializer
    queryset = Material.objects.all()
    permission_classes = MATERIAL_PERMISSIONS
    audit_entity = "Material"
    search_fields = ["name"]
    role_permissions = {
        "create": MATERIAL_WRITE_ROLES,
        "update": MATERIAL_WRITE_ROLES,
        "partial_update": MATERIAL_WRITE_ROLES,
        "destroy": {Role.CONTRACTOR_ADMIN},
    }

    @action(detail=False, methods=["get"], url_path="low-stock")
    def low_stock(self, request):
        """List materials at or below their reorder threshold (FREQ-8)."""
        from django.db.models import F

        qs = self.get_queryset().filter(balance__lt=F("min_threshold"))
        return Response(MaterialSerializer(qs, many=True).data)


class MaterialMovementViewSet(TenantScopedModelViewSet):
    serializer_class = MaterialMovementSerializer
    queryset = MaterialMovement.objects.select_related("material", "project", "recorded_by")
    permission_classes = MATERIAL_PERMISSIONS
    audit_entity = "MaterialMovement"
    filterset_fields = ["material", "movement_type", "project", "supplier"]
    search_fields = ["supplier", "note"]
    http_method_names = ["get", "post", "head", "options"]  # movements are immutable
    role_permissions = {"create": MATERIAL_WRITE_ROLES}

    def perform_create(self, serializer):
        data = serializer.validated_data
        movement = services.record_movement(
            material=data["material"],
            movement_type=data["movement_type"],
            quantity=data["quantity"],
            project=data.get("project"),
            note=data.get("note", ""),
            supplier=data.get("supplier", ""),
            unit_cost=data.get("unit_cost"),
            user=self.request.user,
        )
        serializer.instance = movement
        self._audit("create", movement)
