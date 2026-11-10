"""Document upload/list/download API (FREQ-10)."""
from rest_framework.parsers import FormParser, MultiPartParser
from django.db import transaction
from apps.tenants.models import Tenant
from apps.tenants.services import check_storage_quota

from apps.common.enums import Role
from apps.common.permissions import DenyTenantBusinessData, RoleBasedAccessPermission
from apps.common.viewsets import TenantScopedModelViewSet

from .models import Document
from .serializers import DocumentSerializer

# Every role except the read-only Client viewer may upload (SRS Table 4.22).
DOCUMENT_WRITE_ROLES = {
    Role.CLIENT_ADMIN, Role.PROCUREMENT_MANAGER, Role.FINANCE_CONTROLLER,
    Role.CONTRACTOR_ADMIN, Role.CONTRACTOR_PM, Role.SITE_ENGINEER, Role.CONSULTANT,
}


class DocumentViewSet(TenantScopedModelViewSet):
    serializer_class = DocumentSerializer
    queryset = Document.objects.select_related("project", "uploaded_by")
    # Contracts, drawings and site records are the tenant's own files; the
    # platform administrator manages accounts, not their contents.
    permission_classes = [RoleBasedAccessPermission, DenyTenantBusinessData]
    audit_entity = "Document"
    parser_classes = [MultiPartParser, FormParser]
    filterset_fields = ["project", "doc_type"]
    search_fields = ["title"]
    role_permissions = {
        "create": DOCUMENT_WRITE_ROLES,
        "update": DOCUMENT_WRITE_ROLES,
        "partial_update": DOCUMENT_WRITE_ROLES,
        "destroy": {Role.CLIENT_ADMIN, Role.CONTRACTOR_ADMIN},
    }

    @transaction.atomic
    def perform_create(self, serializer):
        upload = serializer.validated_data.get("file")
        tenant = Tenant.objects.select_for_update().get(pk=self.request.user.tenant_id)
        check_storage_quota(tenant, upload.size)
        instance = serializer.save(
            tenant_id=self.request.user.tenant_id,
            uploaded_by=self.request.user,
            size_bytes=getattr(upload, "size", 0) or 0,
            content_type=getattr(upload, "content_type", "") or "",
        )
        self._audit("create", instance)

    @transaction.atomic
    def perform_update(self, serializer):
        upload = serializer.validated_data.get("file")
        if upload:
            tenant = Tenant.objects.select_for_update().get(pk=self.request.user.tenant_id)
            check_storage_quota(tenant, upload.size, serializer.instance.size_bytes)
            serializer.validated_data.update(size_bytes=upload.size, content_type=getattr(upload, "content_type", ""))
        super().perform_update(serializer)
