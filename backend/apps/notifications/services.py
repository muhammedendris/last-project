"""Notification service used across the application to raise in-app alerts."""
import logging

from apps.common.tenant_context import bypass_tenant_scope

from .models import Notification

logger = logging.getLogger("wcpms")


def notify(*, tenant_id, title, message="", recipient=None, level="info", link="", event_key=None):
    """Create an in-app notification. Best-effort: never breaks the caller.

    ``recipient=None`` creates a tenant-wide broadcast. ``recipient`` may be a
    User instance or a user id.
    """
    try:
        recipient_id = getattr(recipient, "pk", recipient)
        with bypass_tenant_scope():
            if event_key:
                return Notification.objects.get_or_create(
                    tenant_id=tenant_id, event_key=event_key,
                    defaults=dict(recipient_id=recipient_id, title=title, message=message, level=level, link=link),
                )[0]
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


def remind_milestones(tenant_id=None):
    """Deduplicated due-date alerts (FREQ-13), also usable without Celery."""
    from datetime import timedelta
    from django.db.models import F
    from django.utils import timezone
    from apps.projects.models import Milestone

    today = timezone.localdate()
    milestones = Milestone.all_objects.filter(
        due_date__lte=today + timedelta(days=3), tenant__is_active=True,
        project__status__in=["created", "planned", "in_progress", "on_hold"],
    ).exclude(status="completed").select_related("project")
    if tenant_id is not None:
        milestones = milestones.filter(tenant_id=tenant_id)
    count = 0
    for milestone in milestones.iterator():
        overdue = milestone.due_date < today
        stage = "missed" if overdue else "approaching"
        notify(tenant_id=milestone.tenant_id, title="Milestone overdue" if overdue else "Milestone approaching",
               message=f"{milestone.title} on '{milestone.project.name}' is due {milestone.due_date:%d %b %Y}.",
               level="warning", link=f"/projects/{milestone.project_id}?tab=milestones",
               event_key=f"milestone:{milestone.pk}:{milestone.due_date}:{stage}")
        if milestone.status != stage:
            Milestone.all_objects.filter(pk=milestone.pk, status=milestone.status, due_date=milestone.due_date).update(
                status=stage, row_version=F("row_version") + 1, updated_at=timezone.now())
        count += 1
    return count
