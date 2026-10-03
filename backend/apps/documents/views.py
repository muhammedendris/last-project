"""Document upload/list/download API (FREQ-10)."""
from rest_framework.parsers import FormParser, MultiPartParser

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

    def perform_create(self, serializer):
        upload = serializer.validated_data.get("file")
        instance = serializer.save(
            tenant_id=self.request.user.tenant_id,
            uploaded_by=self.request.user,
            size_bytes=getattr(upload, "size", 0) or 0,
            content_type=getattr(upload, "content_type", "") or "",
        )
        self._audit("create", instance)
