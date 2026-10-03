"""Workforce API: workers, assignments and (bulk) attendance."""
from django.db.models import Count, Q
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.common.enums import Role
from apps.common.permissions import DenyTenantBusinessData, RoleBasedAccessPermission
from apps.common.viewsets import TenantScopedModelViewSet
from apps.projects.services import get_visible_project_or_raise

from .models import Attendance, AttendanceStatus, ProjectAssignment, Worker
from .serializers import (
    AttendanceSerializer,
    BulkAttendanceSerializer,
    ProjectAssignmentSerializer,
    WorkerSerializer,
)

WORKFORCE_WRITE_ROLES = {Role.CONTRACTOR_ADMIN, Role.CONTRACTOR_PM, Role.SITE_ENGINEER}

# Worker records are tenant HR data — closed to the platform administrator.
WORKFORCE_PERMISSIONS = [RoleBasedAccessPermission, DenyTenantBusinessData]


class WorkerViewSet(TenantScopedModelViewSet):
    serializer_class = WorkerSerializer
    queryset = Worker.objects.all()
    permission_classes = WORKFORCE_PERMISSIONS
    audit_entity = "Worker"
    search_fields = ["full_name", "skill"]
    filterset_fields = ["is_active"]
    role_permissions = {
        "create": WORKFORCE_WRITE_ROLES,
        "update": WORKFORCE_WRITE_ROLES,
        "partial_update": WORKFORCE_WRITE_ROLES,
        "destroy": {Role.CONTRACTOR_ADMIN},
    }


class ProjectAssignmentViewSet(TenantScopedModelViewSet):
    serializer_class = ProjectAssignmentSerializer
    queryset = ProjectAssignment.objects.select_related("worker", "project")
    permission_classes = WORKFORCE_PERMISSIONS
    audit_entity = "ProjectAssignment"
    filterset_fields = ["project", "worker", "is_active"]
    role_permissions = {
        "create": WORKFORCE_WRITE_ROLES,
        "update": WORKFORCE_WRITE_ROLES,
        "partial_update": WORKFORCE_WRITE_ROLES,
        "destroy": WORKFORCE_WRITE_ROLES,
    }


class AttendanceViewSet(TenantScopedModelViewSet):
    serializer_class = AttendanceSerializer
    queryset = Attendance.objects.select_related("worker", "project")
    permission_classes = WORKFORCE_PERMISSIONS
    audit_entity = "Attendance"
    filterset_fields = ["project", "worker", "date", "status"]
    role_permissions = {
        "create": WORKFORCE_WRITE_ROLES,
        "update": WORKFORCE_WRITE_ROLES,
        "partial_update": WORKFORCE_WRITE_ROLES,
        "destroy": WORKFORCE_WRITE_ROLES,
        "bulk_submit": WORKFORCE_WRITE_ROLES,
    }

    @action(detail=False, methods=["post"], url_path="bulk-submit")
    def bulk_submit(self, request):
        """UC-04: record a day's attendance for many workers, idempotently."""
        serializer = BulkAttendanceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        project = get_visible_project_or_raise(request.user, data["project"])
        tenant_id = request.user.tenant_id
        results = []
        for entry in data["entries"]:
            obj, _created = Attendance.objects.update_or_create(
                tenant_id=tenant_id,
                project=project,
                worker_id=entry["worker"],
                date=data["date"],
                defaults={"status": entry["status"]},
            )
            results.append(obj)
        self._audit("create", project)
        return Response(AttendanceSerializer(results, many=True).data)

    @action(detail=False, methods=["get"], url_path="daily-summary")
    def daily_summary(self, request):
        """Return present/absent/late counts for a project and date."""
        project_id = request.query_params.get("project")
        date = request.query_params.get("date")
        qs = self.get_queryset()
        if project_id:
            qs = qs.filter(project_id=project_id)
        if date:
            qs = qs.filter(date=date)
        agg = qs.aggregate(
            present=Count("id", filter=Q(status=AttendanceStatus.PRESENT)),
            absent=Count("id", filter=Q(status=AttendanceStatus.ABSENT)),
            late=Count("id", filter=Q(status=AttendanceStatus.LATE)),
        )
        return Response(agg)
