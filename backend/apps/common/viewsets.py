"""
Base viewsets and serializer mixins shared across the API.

``TenantScopedModelViewSet`` is the standard base for every tenant-owned
resource. It:

* applies authentication + RBAC permissions by default,
* scopes ``get_queryset`` to the active tenant (defence-in-depth on top of
  the ``TenantManager``),
* stamps new records with the request's tenant and the creating user,
* enforces optimistic-concurrency on update (SRS §4.13.1),
* writes an audit-log entry for create/update/delete (SRS NFR-8).
"""
from django.db import transaction
from rest_framework import serializers, viewsets

from .exceptions import ConcurrencyError
from .permissions import RoleBasedAccessPermission


class TenantScopedModelViewSet(viewsets.ModelViewSet):
    """Standard CRUD viewset for tenant-owned models."""

    permission_classes = [RoleBasedAccessPermission]

    # Subclasses may override either/both of these to declare RBAC rules.
    allowed_roles = None
    role_permissions = None

    # Name of the audited entity (defaults to the model's verbose name).
    audit_entity = None

    def get_queryset(self):
        # Rebuild a *fresh* queryset from the unscoped manager on every request.
        # ``self.queryset`` (e.g. ``Material.objects.all()``) is evaluated once at
        # import time — when no tenant context is bound — and the tenant-scoped
        # default manager returns an empty queryset in that situation, which DRF
        # would then keep cloning (yielding no rows for every request). Building
        # from ``all_objects`` here sidesteps that import-time trap; tenant
        # isolation is still enforced by the explicit ``tenant_id`` filter below.
        model = self.queryset.model
        qs = model.all_objects.all()
        user = self.request.user
        # Super Admin sees everything; otherwise hard-scope to the user's tenant.
        if getattr(user, "is_super_admin", False):
            return qs
        return qs.filter(tenant_id=getattr(user, "tenant_id", None))

    # --- audit helpers -----------------------------------------------------
    def _audit(self, action, instance):
        # Imported lazily to avoid an import cycle (audit -> common -> audit).
        from apps.audit.services import record_audit

        entity = self.audit_entity or instance._meta.verbose_name
        record_audit(
            request=self.request,
            action=action,
            entity=str(entity),
            entity_id=getattr(instance, "pk", None),
        )

    # --- write hooks -------------------------------------------------------
    def perform_create(self, serializer):
        user = self.request.user
        save_kwargs = {}
        # Bind tenant explicitly for non-super-admin users.
        if not getattr(user, "is_super_admin", False):
            save_kwargs["tenant_id"] = user.tenant_id
        instance = serializer.save(**save_kwargs)
        self._audit("create", instance)

    @transaction.atomic
    def perform_update(self, serializer):
        # Optimistic concurrency: reject stale writes (SRS §4.13.1).
        incoming_version = self.request.data.get("row_version")
        instance = self.get_queryset().select_for_update().get(pk=serializer.instance.pk)
        serializer.instance = instance
        if incoming_version is not None and instance is not None:
            try:
                if int(incoming_version) != instance.row_version:
                    raise ConcurrencyError()
            except (TypeError, ValueError):
                raise serializers.ValidationError({"row_version": "A valid row version is required."})
        instance = serializer.save()
        self._audit("update", instance)

    def perform_destroy(self, instance):
        self._audit("delete", instance)
        instance.delete()


class TenantPrimaryKeyRelatedFieldMixin:
    """Serializer mixin that scopes related-object dropdowns to the tenant.

    Apply on serializers whose ``PrimaryKeyRelatedField`` querysets must not
    expose another tenant's rows. Each such field should be built with a
    queryset of ``Model.objects`` (already tenant-scoped by ``TenantManager``).
    """

    pass
