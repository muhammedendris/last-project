"""
Immutable audit log (SRS NFR-8, §4.11).

Records critical operations — authentication, project creation, expense
recording, document upload, role changes and every payment-workflow
transition — with the acting user, tenant context, target entity and a
timestamp. Rows are append-only: the API never exposes update or delete.
"""
from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel


class AuditAction(models.TextChoices):
    CREATE = "create", "Create"
    UPDATE = "update", "Update"
    DELETE = "delete", "Delete"
    LOGIN = "login", "Login"
    LOGOUT = "logout", "Logout"
    APPROVE = "approve", "Approve"
    REJECT = "reject", "Reject"
    SUBMIT = "submit", "Submit"
    TRANSITION = "transition", "State Transition"
    ROLE_CHANGE = "role_change", "Role Change"


class AuditLog(TimeStampedModel):
    # Nullable so platform-level (Super Admin) actions can be logged too.
    tenant = models.ForeignKey(
        "tenants.Tenant",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    action = models.CharField(max_length=20, choices=AuditAction.choices)
    entity = models.CharField(max_length=80)
    entity_id = models.CharField(max_length=64, blank=True)
    details = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["tenant", "-created_at"]),
            models.Index(fields=["entity", "entity_id"]),
        ]

    def __str__(self):
        return f"{self.action} {self.entity}#{self.entity_id} by {self.actor_id}"
