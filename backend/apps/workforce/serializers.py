from rest_framework import serializers
from apps.common.serializers import TenantModelSerializer
from apps.common.validators import validate_non_negative_amount

from .models import Attendance, ProjectAssignment, Worker


class WorkerSerializer(TenantModelSerializer):
    class Meta:
        model = Worker
        fields = ["id", "full_name", "skill", "phone", "daily_rate", "is_active", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate_daily_rate(self, value):
        return validate_non_negative_amount(value)


class ProjectAssignmentSerializer(TenantModelSerializer):
    worker_name = serializers.CharField(source="worker.full_name", read_only=True)

    class Meta:
        model = ProjectAssignment
        fields = ["id", "worker", "worker_name", "project", "assigned_date", "is_active"]
        read_only_fields = ["id"]

    def validate(self, attrs):
        attrs = super().validate(attrs)
        worker = attrs.get("worker", getattr(self.instance, "worker", None))
        if worker and not worker.is_active:
            raise serializers.ValidationError({"worker": "Choose an active worker."})
        return attrs


class AttendanceSerializer(TenantModelSerializer):
    worker_name = serializers.CharField(source="worker.full_name", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Attendance
        fields = ["id", "worker", "worker_name", "project", "date", "status",
                  "status_display", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate(self, attrs):
        attrs = super().validate(attrs)
        worker = attrs.get("worker", getattr(self.instance, "worker", None))
        project = attrs.get("project", getattr(self.instance, "project", None))
        date = attrs.get("date", getattr(self.instance, "date", None))
        if not worker.is_active or not ProjectAssignment.objects.filter(worker=worker, project=project, is_active=True, assigned_date__lte=date).exists():
            raise serializers.ValidationError({"worker": "The worker must be actively assigned to this project on the attendance date."})
        return attrs


class AttendanceEntrySerializer(serializers.Serializer):
    worker = serializers.IntegerField()
    status = serializers.ChoiceField(choices=Attendance._meta.get_field("status").choices)


class BulkAttendanceSerializer(serializers.Serializer):
    """Submit a day's attendance for many workers at once (UC-04)."""

    project = serializers.IntegerField()
    date = serializers.DateField()
    entries = AttendanceEntrySerializer(many=True, allow_empty=False)

    def validate_entries(self, value):
        ids = [entry["worker"] for entry in value]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError("A worker may only appear once per submission.")
        return value
