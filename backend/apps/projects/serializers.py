"""Serializers for projects, tasks, milestones and progress updates."""
from decimal import Decimal
from django.contrib.auth import get_user_model
from rest_framework import serializers
from django.utils import timezone
from apps.common.serializers import TenantModelSerializer
from apps.common.validators import validate_non_negative_amount
from apps.workforce.models import Worker

from .models import Milestone, Project, ProgressUpdate, Task

User = get_user_model()


class ProjectSerializer(TenantModelSerializer):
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
        attrs = super().validate(attrs)
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        if start and end and end < start:
            raise serializers.ValidationError(
                {"end_date": "End date must be on or after the start date."}
            )
        request = self.context.get("request")
        tenant_id = getattr(request.user, "tenant_id", None) if request else None
        name = attrs.get("name", getattr(self.instance, "name", None))
        owner_id = self.instance.tenant_id if self.instance else tenant_id
        if owner_id and name and Project.all_objects.filter(tenant_id=owner_id, name__iexact=name).exclude(pk=getattr(self.instance, "pk", None)).exists():
            raise serializers.ValidationError({"name": "A project with this name already exists in your organisation."})
        for field in ("manager", "site_engineer"):
            person = attrs.get(field)
            if person is not None and tenant_id is not None and person.tenant_id != tenant_id:
                raise serializers.ValidationError(
                    {field: "Selected user does not belong to your organisation."}
                )
        return attrs

    def validate_budget_total(self, value):
        if self.instance and value != self.instance.budget_total:
            raise serializers.ValidationError("Change the budget through the owning organisation's budget plan so it can be reviewed and approved.")
        return validate_non_negative_amount(value)


class TaskSerializer(TenantModelSerializer):
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    assignee_name = serializers.CharField(source="assignee.full_name", read_only=True, default=None)
    workers = serializers.PrimaryKeyRelatedField(many=True, queryset=Worker.objects.all(), required=False)
    worker_names = serializers.SerializerMethodField()
    completion_percent = serializers.IntegerField(min_value=0, max_value=100, required=False)

    def get_worker_names(self, obj):
        return list(obj.workers.values_list("full_name", flat=True))

    def validate(self, attrs):
        attrs = super().validate(attrs)
        start = attrs.get("planned_start", getattr(self.instance, "planned_start", None))
        end = attrs.get("planned_end", getattr(self.instance, "planned_end", None))
        if start and end and end < start:
            raise serializers.ValidationError({"planned_end": "End date must be on or after start date."})
        project = attrs.get("project", getattr(self.instance, "project", None))
        from apps.workforce.models import ProjectAssignment
        for worker in attrs.get("workers", []):
            if not worker.is_active or not ProjectAssignment.objects.filter(worker=worker, project=project, is_active=True).exists():
                raise serializers.ValidationError({"workers": "Each worker must have an active assignment to this project."})
        return attrs

    class Meta:
        model = Task
        fields = [
            "id", "project", "title", "description", "assignee", "assignee_name",
            "status", "status_display", "planned_start", "planned_end",
            "completion_percent", "workers", "worker_names", "row_version", "created_at",
        ]
        read_only_fields = ["id", "status", "row_version", "created_at"]


class MilestoneSerializer(TenantModelSerializer):
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Milestone
        fields = [
            "id", "project", "title", "due_date", "status", "status_display",
            "completed_at", "created_at",
        ]
        read_only_fields = ["id", "completed_at", "created_at"]

    def validate(self, attrs):
        attrs = super().validate(attrs)
        status = attrs.get("status", getattr(self.instance, "status", "pending"))
        due_date = attrs.get("due_date", getattr(self.instance, "due_date", None))
        if status != "completed" and due_date:
            status = "missed" if due_date < timezone.localdate() else "pending"
            attrs["status"] = status
        attrs["completed_at"] = (getattr(self.instance, "completed_at", None) or timezone.localdate()) if status == "completed" else None
        return attrs


class ProgressUpdateSerializer(TenantModelSerializer):
    percent_complete = serializers.DecimalField(max_digits=5, decimal_places=2, min_value=Decimal("0"), max_value=Decimal("100"))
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

    def validate_report_date(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError("Progress cannot be reported for a future date.")
        return value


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
