"""Serializers for projects, tasks, milestones and progress updates."""
from django.contrib.auth import get_user_model
from rest_framework import serializers

from .models import Milestone, Project, ProgressUpdate, Task

User = get_user_model()


class ProjectSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    manager_name = serializers.CharField(source="manager.full_name", read_only=True, default=None)
    site_engineer_name = serializers.CharField(
        source="site_engineer.full_name", read_only=True, default=None
    )
    contractor_tenant_name = serializers.CharField(
        source="contractor_tenant.name", read_only=True, default=None
    )
    consultant_tenant_name = serializers.CharField(
        source="consultant_tenant.name", read_only=True, default=None
    )
    task_count = serializers.IntegerField(source="tasks.count", read_only=True)

    class Meta:
        model = Project
        fields = [
            "id", "code", "name", "description", "location",
            "start_date", "end_date", "status", "status_display",
            "tenant", "manager", "manager_name", "site_engineer", "site_engineer_name",
            "contractor_tenant", "contractor_tenant_name",
            "consultant_tenant", "consultant_tenant_name",
            "budget_total", "progress_percent", "task_count",
            "row_version", "created_at", "updated_at",
        ]
        read_only_fields = [
            "id", "code", "status", "progress_percent", "tenant",
            "contractor_tenant", "consultant_tenant",
            "row_version", "created_at", "updated_at",
        ]

    def validate(self, attrs):
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        if start and end and end < start:
            raise serializers.ValidationError(
                {"end_date": "End date must be on or after the start date."}
            )
        request = self.context.get("request")
        tenant_id = getattr(request.user, "tenant_id", None) if request else None
        for field in ("manager", "site_engineer"):
            person = attrs.get(field)
            if person is not None and tenant_id is not None and person.tenant_id != tenant_id:
                raise serializers.ValidationError(
                    {field: "Selected user does not belong to your organisation."}
                )
        return attrs


class TaskSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    assignee_name = serializers.CharField(source="assignee.full_name", read_only=True, default=None)

    class Meta:
        model = Task
        fields = [
            "id", "project", "title", "description", "assignee", "assignee_name",
            "status", "status_display", "planned_start", "planned_end",
            "completion_percent", "row_version", "created_at",
        ]
        read_only_fields = ["id", "status", "row_version", "created_at"]


class MilestoneSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Milestone
        fields = [
            "id", "project", "title", "due_date", "status", "status_display",
            "completed_at", "created_at",
        ]
        read_only_fields = ["id", "created_at"]


class ProgressUpdateSerializer(serializers.ModelSerializer):
    reported_by_name = serializers.CharField(
        source="reported_by.full_name", read_only=True, default=None
    )

    class Meta:
        model = ProgressUpdate
        fields = [
            "id", "project", "report_date", "percent_complete", "narrative",
            "reported_by", "reported_by_name", "created_at",
        ]
        read_only_fields = ["id", "reported_by", "created_at"]


class TransitionSerializer(serializers.Serializer):
    """Body for status-transition actions on projects and tasks."""

    status = serializers.CharField()


class AssignConsultantSerializer(serializers.Serializer):
    """Body for ``POST/PATCH /projects/{id}/assign-consultant/``.

    ``consultant_tenant`` is the id of a Consultant organisation from
    ``GET /consultants/``. It is deliberately a bare id rather than a
    ``PrimaryKeyRelatedField``: the target belongs to *another* tenant, so the
    eligibility rules (type, active, not the owner or contractor) are business
    rules and live in ``services.assign_consultant`` where they can be stated
    once and reported with a usable message.
    """

    consultant_tenant = serializers.IntegerField(
        allow_null=True,
        help_text="Tenant id of the Consultant organisation, or null to unassign.",
    )
