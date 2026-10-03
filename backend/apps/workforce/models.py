"""Workforce models: Worker, ProjectAssignment and Attendance (FREQ-7)."""
from django.db import models

from apps.common.models import TenantAwareModel


class AttendanceStatus(models.TextChoices):
    PRESENT = "present", "Present"
    ABSENT = "absent", "Absent"
    LATE = "late", "Late"


class Worker(TenantAwareModel):
    full_name = models.CharField(max_length=120)
    skill = models.CharField(max_length=80, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    daily_rate = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta(TenantAwareModel.Meta):
        ordering = ["full_name"]

    def __str__(self):
        return self.full_name


class ProjectAssignment(TenantAwareModel):
    worker = models.ForeignKey(Worker, on_delete=models.CASCADE, related_name="assignments")
    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="worker_assignments"
    )
    assigned_date = models.DateField()
    is_active = models.BooleanField(default=True)

    class Meta(TenantAwareModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["worker", "project"], name="uniq_worker_project_assignment"
            )
        ]

    def __str__(self):
        return f"{self.worker_id} → {self.project_id}"


class Attendance(TenantAwareModel):
    worker = models.ForeignKey(Worker, on_delete=models.CASCADE, related_name="attendance")
    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="attendance"
    )
    date = models.DateField()
    status = models.CharField(max_length=10, choices=AttendanceStatus.choices)

    class Meta(TenantAwareModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["worker", "project", "date"], name="uniq_attendance_per_day"
            )
        ]
        indexes = [models.Index(fields=["tenant", "project", "date"])]
        ordering = ["-date"]

    def __str__(self):
        return f"{self.worker_id} {self.date}: {self.status}"
