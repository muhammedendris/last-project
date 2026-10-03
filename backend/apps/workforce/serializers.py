from rest_framework import serializers

from .models import Attendance, ProjectAssignment, Worker


class WorkerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Worker
        fields = ["id", "full_name", "skill", "phone", "daily_rate", "is_active", "created_at"]
        read_only_fields = ["id", "created_at"]


class ProjectAssignmentSerializer(serializers.ModelSerializer):
    worker_name = serializers.CharField(source="worker.full_name", read_only=True)

    class Meta:
        model = ProjectAssignment
        fields = ["id", "worker", "worker_name", "project", "assigned_date", "is_active"]
        read_only_fields = ["id"]


class AttendanceSerializer(serializers.ModelSerializer):
    worker_name = serializers.CharField(source="worker.full_name", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Attendance
        fields = ["id", "worker", "worker_name", "project", "date", "status",
                  "status_display", "created_at"]
        read_only_fields = ["id", "created_at"]


class AttendanceEntrySerializer(serializers.Serializer):
    worker = serializers.IntegerField()
    status = serializers.ChoiceField(choices=Attendance._meta.get_field("status").choices)


class BulkAttendanceSerializer(serializers.Serializer):
    """Submit a day's attendance for many workers at once (UC-04)."""

    project = serializers.IntegerField()
    date = serializers.DateField()
    entries = AttendanceEntrySerializer(many=True)
