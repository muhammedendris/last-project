"""Audit-logging service used throughout the application."""
import logging

from apps.common.tenant_context import bypass_tenant_scope

from .models import AuditLog

logger = logging.getLogger("wcpms")


def _client_ip(request):
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def record_audit(
    *,
    action,
    entity,
    entity_id=None,
    request=None,
    actor=None,
    tenant_id=None,
    details=None,
    ip=None,
):
    """Write an audit entry. Never raises — auditing must not break a request.

    Resolves actor/tenant/IP from ``request`` when not passed explicitly.
    """
    try:
        if request is not None:
            user = getattr(request, "user", None)
            if actor is None and getattr(user, "is_authenticated", False):
                actor = user
            if tenant_id is None and user is not None:
                tenant_id = getattr(user, "tenant_id", None)
            if ip is None:
                ip = _client_ip(request)

        with bypass_tenant_scope():
            AuditLog.objects.create(
                tenant_id=tenant_id,
                actor=actor if (actor and getattr(actor, "pk", None)) else None,
                action=action,
                entity=str(entity),
                entity_id="" if entity_id is None else str(entity_id),
                details=details or {},
                ip_address=ip,
            )
    except Exception:  # noqa: BLE001 — auditing is best-effort
        logger.warning("Failed to write audit log for %s/%s", action, entity, exc_info=True)
