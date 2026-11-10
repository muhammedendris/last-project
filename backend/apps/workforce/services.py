"""Atomic attendance submission and correction (SRS UC-04)."""
from django.db import transaction
from rest_framework.exceptions import ValidationError
from apps.audit.services import record_audit
from .models import Attendance, ProjectAssignment


@transaction.atomic
def submit_attendance(*, project, date, entries, user):
    ids = {entry["worker"] for entry in entries}
    assigned = set(ProjectAssignment.objects.filter(
        tenant_id=user.tenant_id, project=project, worker_id__in=ids,
        worker__tenant_id=user.tenant_id, worker__is_active=True,
        is_active=True, assigned_date__lte=date,
    ).values_list("worker_id", flat=True))
    if assigned != ids:
        raise ValidationError({"entries": "Every worker must be actively assigned to this project on the selected date."})
    results = []
    for entry in entries:
        obj, created = Attendance.objects.get_or_create(
            tenant_id=user.tenant_id, project=project, worker_id=entry["worker"], date=date,
            defaults={"status": entry["status"]},
        )
        old_status = obj.status
        if not created:
            obj = Attendance.objects.select_for_update().get(pk=obj.pk)
            old_status = obj.status
            obj.status = entry["status"]
            obj.save()
        if created or old_status != obj.status:
            record_audit(request=None, actor=user, tenant_id=user.tenant_id,
                         action="create" if created else "update", entity="Attendance", entity_id=obj.pk,
                         details={"project": project.pk, "worker": obj.worker_id, "date": str(date),
                                  "previous_status": None if created else old_status, "status": obj.status})
        results.append(obj)
    return results
