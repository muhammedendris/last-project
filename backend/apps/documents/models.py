"""Document model with tenant-prefixed storage paths (SRS §4.2, FREQ-10)."""
from django.conf import settings
from django.db import models

from apps.common.models import TenantAwareModel


class DocumentType(models.TextChoices):
    CONTRACT = "contract", "Contract"
    DRAWING = "drawing", "Drawing"
    APPROVAL = "approval", "Approval"
    REPORT = "report", "Report"
    BOQ = "boq", "Bill of Quantities"
    OTHER = "other", "Other"


def document_upload_path(instance, filename):
    """Store uploads under a tenant-prefixed path so a leak in one layer does
    not cross tenant boundaries in another (SRS §4.2)."""
    tenant_segment = f"tenant_{instance.tenant_id}" if instance.tenant_id else "shared"
    return f"{tenant_segment}/documents/{filename}"


class Document(TenantAwareModel):
    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, null=True, blank=True,
        related_name="documents",
    )
    title = models.CharField(max_length=200)
    doc_type = models.CharField(
        max_length=20, choices=DocumentType.choices, default=DocumentType.OTHER
    )
    file = models.FileField(upload_to=document_upload_path)
    size_bytes = models.PositiveBigIntegerField(default=0)
    content_type = models.CharField(max_length=120, blank=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="uploaded_documents",
    )

    class Meta(TenantAwareModel.Meta):
        indexes = [models.Index(fields=["tenant", "project", "doc_type"])]

    def __str__(self):
        return self.title
