"""
Project domain models: Project, Task, Milestone and ProgressUpdate.

A Project is owned by a single tenant (``tenant``) but may be *collaborated*
on by a contractor tenant and a consultant tenant — the SRS bid-to-project
model (§3.5, §4.2). The Project is therefore one of the small set of shared
collaboration objects; its child entities (Task, Milestone, ProgressUpdate)
remain strictly tenant-isolated.
"""
from django.conf import settings
from django.db import models

from apps.common.exceptions import WorkflowError
from apps.common.models import TenantAwareModel

from .constants import (
    PROJECT_TRANSITIONS,
    TASK_TRANSITIONS,
    MilestoneStatus,
    ProjectStatus,
    TaskStatus,
)


class Project(TenantAwareModel):
    code = models.CharField(max_length=20, blank=True, db_index=True)
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    location = models.CharField(max_length=200, blank=True)

    start_date = models.DateField()
    end_date = models.DateField()
    status = models.CharField(
        max_length=20, choices=ProjectStatus.choices, default=ProjectStatus.CREATED
    )

    # People (must belong to the owning tenant — validated in the serializer).
    manager = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="managed_projects",
    )
    site_engineer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="engineered_projects",
    )

    # Collaborating tenants (set when a bid is awarded — see bidding app).
    contractor_tenant = models.ForeignKey(
        "tenants.Tenant", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="contracted_projects",
    )
    consultant_tenant = models.ForeignKey(
        "tenants.Tenant", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="supervised_projects",
    )

    budget_total = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    progress_percent = models.DecimalField(max_digits=5, decimal_places=2, default=0)

    class Meta(TenantAwareModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["tenant", "name"], name="uniq_project_name_per_tenant"),
        ]
        indexes = [models.Index(fields=["tenant", "status"])]

    def __str__(self):
        return f"{self.code or '—'} {self.name}"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        # Assign a human-friendly code once the PK exists.
        if not self.code:
            self.code = f"PRJ-{self.pk:04d}"
            super().save(update_fields=["code"])

    def transition_to(self, new_status):
        """Move the project to ``new_status`` if the transition is legal."""
        allowed = PROJECT_TRANSITIONS.get(self.status, set())
        if new_status not in allowed:
            raise WorkflowError(
                detail=f"Cannot change project status from "
                       f"'{self.get_status_display()}' to '{new_status}'."
            )
        self.status = new_status
        self.save()

    @property
    def is_open(self):
        return self.status not in {ProjectStatus.CLOSED, ProjectStatus.CANCELLED}


class Task(TenantAwareModel):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="tasks")
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="assigned_tasks",
    )
    status = models.CharField(max_length=20, choices=TaskStatus.choices, default=TaskStatus.PENDING)
    planned_start = models.DateField(null=True, blank=True)
    planned_end = models.DateField(null=True, blank=True)
    completion_percent = models.PositiveSmallIntegerField(default=0)
    workers = models.ManyToManyField("workforce.Worker", blank=True, related_name="tasks")

    class Meta(TenantAwareModel.Meta):
        indexes = [models.Index(fields=["tenant", "project", "status"])]

    def __str__(self):
        return self.title

    def transition_to(self, new_status):
        allowed = TASK_TRANSITIONS.get(self.status, set())
        if new_status not in allowed:
            raise WorkflowError(
                detail=f"Cannot change task status from "
                       f"'{self.get_status_display()}' to '{new_status}'."
            )
        self.status = new_status
        if new_status == TaskStatus.COMPLETED:
            self.completion_percent = 100
        self.save()


class Milestone(TenantAwareModel):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="milestones")
    title = models.CharField(max_length=200)
    due_date = models.DateField()
    status = models.CharField(
        max_length=20, choices=MilestoneStatus.choices, default=MilestoneStatus.PENDING
    )
    completed_at = models.DateField(null=True, blank=True)

    class Meta(TenantAwareModel.Meta):
        ordering = ["due_date"]

    def __str__(self):
        return f"{self.title} (due {self.due_date})"


class ProgressUpdate(TenantAwareModel):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="progress_updates")
    report_date = models.DateField()
    percent_complete = models.DecimalField(max_digits=5, decimal_places=2)
    narrative = models.TextField(blank=True)
    reported_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="progress_reports",
    )

    class Meta(TenantAwareModel.Meta):
        ordering = ["-report_date"]

    def __str__(self):
        return f"{self.project_id} @ {self.percent_complete}% ({self.report_date})"
