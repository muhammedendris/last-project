"""Notification service used across the application to raise in-app alerts."""
import logging

from apps.common.tenant_context import bypass_tenant_scope

from .models import Notification

logger = logging.getLogger("wcpms")


def notify(*, tenant_id, title, message="", recipient=None, level="info", link=""):
    """Create an in-app notification. Best-effort: never breaks the caller.

    ``recipient=None`` creates a tenant-wide broadcast. ``recipient`` may be a
    User instance or a user id.
    """
    try:
        recipient_id = getattr(recipient, "pk", recipient)
        with bypass_tenant_scope():
            return Notification.objects.create(
                tenant_id=tenant_id,
                recipient_id=recipient_id,
                title=title,
                message=message,
                level=level,
                link=link,
            )
    except Exception:  # noqa: BLE001 — notifications are non-critical
        logger.warning("Failed to create notification '%s'", title, exc_info=True)
        return None
