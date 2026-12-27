"""Project, Task, Milestone and ProgressUpdate API endpoints."""
from apps.common.filters import SharedParentFilterBackend
from django.db import transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status as http_status
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.common.enums import Role
from apps.common.permissions import IsSiteEngineer, RoleBasedAccessPermission
from apps.common.viewsets import TenantScopedModelViewSet
from apps.tenants.services import check_project_quota

from . import services
from .models import Milestone, Project, ProgressUpdate, Task
from .serializers import (
    AssignConsultantSerializer,
    MilestoneSerializer,
    ProgressUpdateSerializer,
    ProjectSerializer,
    TaskSerializer,
    TransitionSerializer,
)

# Roles permitted to create/modify project records (SRS Table 4.22).
PROJECT_WRITE_ROLES = {Role.CLIENT_ADMIN, Role.CONTRACTOR_ADMIN, Role.CONTRACTOR_PM}
TASK_WRITE_ROLES = PROJECT_WRITE_ROLES | {Role.SITE_ENGINEER}
# Site logs — the daily/weekly progress record from the field (FREQ-11) — are
# filed by the Site Engineer alone: they are a first-hand attestation of what
# happened on site, and payment certificates are raised against them.
SITE_LOG_ROLES = {Role.SITE_ENGINEER}
# Appointing the supervising Consultant is a Client-side procurement decision,
# so the contractor roles in PROJECT_WRITE_ROLES are deliberately absent: the
# party delivering the work does not get to choose who inspects it.
CONSULTANT_ASSIGN_ROLES = {Role.CLIENT_ADMIN, Role.PROCUREMENT_MANAGER}


class ProjectViewSet(TenantScopedModelViewSet):
    serializer_class = ProjectSerializer
    queryset = Project.objects.all()
    audit_entity = "Project"
    search_fields = ["name", "code", "location"]
    filterset_fields = ["status"]
    ordering_fields = ["created_at", "start_date", "end_date", "name"]
    # A Project is owned by the client and worked by the contractor/consultant
    # tenants; access is decided by services.visible_projects_for() rather than
    # tenant equality (see RoleBasedAccessPermission.has_object_permission).
    cross_tenant_shared = True

    role_permissions = {
        "create": PROJECT_WRITE_ROLES,
        "update": PROJECT_WRITE_ROLES,
        "partial_update": PROJECT_WRITE_ROLES,
        "destroy": {Role.CLIENT_ADMIN, Role.CONTRACTOR_ADMIN},
        "transition": PROJECT_WRITE_ROLES,
        "record_progress": SITE_LOG_ROLES,
        "assign_consultant": CONSULTANT_ASSIGN_ROLES,
    }

    def get_queryset(self):
        # Cross-tenant visibility (owner + contractor + consultant tenants).
        return services.visible_projects_for(self.request.user)

    @transaction.atomic
    def perform_create(self, serializer):
        # Enforce the subscription's project quota before creating.
        check_project_quota(self.request.user.tenant)
        instance = serializer.save(tenant_id=self.request.user.tenant_id)
        if instance.budget_total is not None:
            from apps.budget.models import BudgetPlan
            from apps.budget.services import ensure_default_categories
            plan = BudgetPlan.objects.create(tenant_id=instance.tenant_id, project=instance, total_amount=instance.budget_total)
            ensure_default_categories(plan)
        self._audit("create", instance)

    @extend_schema(request=TransitionSerializer, responses=ProjectSerializer)
    @action(detail=True, methods=["post"])
    def transition(self, request, pk=None):
        """Advance the project through its life-cycle state machine."""
        project = self.get_object()
        target = request.data.get("status")
        project.transition_to(target)
        self._audit("transition", project)
        return Response(ProjectSerializer(project).data)

    @extend_schema(request=AssignConsultantSerializer, responses=ProjectSerializer)
    @action(detail=True, methods=["post", "patch"], url_path="assign-consultant")
    def assign_consultant(self, request, pk=None):
        """Appoint the Consultant tenant that supervises this project.

        The Client picks from ``GET /consultants/``; ownership and the
        eligibility rules are enforced in ``services.assign_consultant``.
        Send ``{"consultant_tenant": null}`` to clear the appointment.
        """
        project = self.get_object()
        payload = AssignConsultantSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        project = services.assign_consultant(
            project=project,
            consultant_tenant_id=payload.validated_data["consultant_tenant"],
            user=request.user,
        )
        self._audit("update", project)
        return Response(ProjectSerializer(project).data)

    @extend_schema(request=ProgressUpdateSerializer, responses=ProgressUpdateSerializer)
    @action(detail=True, methods=["post"], url_path="record-progress",
            permission_classes=[RoleBasedAccessPermission, IsSiteEngineer])
    def record_progress(self, request, pk=None):
        """File a site log / progress update against the project (FREQ-11).

        Site Engineer only — this is the field attestation that payment
        certificates are later raised against.
        """
        project = self.get_object()
        payload = {**request.data, "project": project.pk}
        payload.setdefault("report_date", timezone.localdate())
        serializer = ProgressUpdateSerializer(data=payload, context={"request": request})
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        update = services.record_progress(
            project=project, percent_complete=data["percent_complete"], narrative=data.get("narrative", ""),
            report_date=data["report_date"], user=request.user
        )
        self._audit("update", project)
        return Response(
            ProgressUpdateSerializer(update).data, status=http_status.HTTP_201_CREATED
        )


class _ProjectChildViewSet(TenantScopedModelViewSet):
    """Shared base for tenant-isolated entities that hang off a Project."""

    filter_backends = [SharedParentFilterBackend]
    filterset_fields = ["project"]

    def perform_create(self, serializer):
        # Ensure the referenced project is visible to the acting tenant.
        project = serializer.validated_data.get("project")
        if project is not None:
            services.assert_project_visible(self.request.user, project)
        super().perform_create(serializer)


class TaskViewSet(_ProjectChildViewSet):
    serializer_class = TaskSerializer
    queryset = Task.objects.select_related("project", "assignee")
    audit_entity = "Task"
    role_permissions = {
        "create": TASK_WRITE_ROLES,
        "update": TASK_WRITE_ROLES,
        "partial_update": TASK_WRITE_ROLES,
        "destroy": PROJECT_WRITE_ROLES,
        "transition": TASK_WRITE_ROLES,
    }

    @extend_schema(request=TransitionSerializer, responses=TaskSerializer)
    @action(detail=True, methods=["post"])
    def transition(self, request, pk=None):
        task = self.get_object()
        task.transition_to(request.data.get("status"))
        self._audit("transition", task)
        return Response(TaskSerializer(task).data)


class MilestoneViewSet(_ProjectChildViewSet):
    serializer_class = MilestoneSerializer
    queryset = Milestone.objects.select_related("project")
    audit_entity = "Milestone"
    role_permissions = {
        "create": PROJECT_WRITE_ROLES,
        "update": PROJECT_WRITE_ROLES,
        "partial_update": PROJECT_WRITE_ROLES,
        "destroy": PROJECT_WRITE_ROLES,
    }


class ProgressUpdateViewSet(_ProjectChildViewSet):
    """Site logs (FREQ-11) — filed by the Site Engineer, read by everyone else."""

    serializer_class = ProgressUpdateSerializer
    queryset = ProgressUpdate.objects.select_related("project", "reported_by")
    audit_entity = "ProgressUpdate"
    http_method_names = ["get", "post", "delete", "head", "options"]
    role_permissions = {
        "create": SITE_LOG_ROLES,
        "destroy": PROJECT_WRITE_ROLES,
    }

    def get_permissions(self):
        # Append rather than replace, so RoleBasedAccessPermission's tenant
        # checks are not lost.
        if getattr(self, "action", None) == "create":
            return [*super().get_permissions(), IsSiteEngineer()]
        return super().get_permissions()

    def perform_create(self, serializer):
        project = serializer.validated_data.get("project")
        if project is not None:
            services.assert_project_visible(self.request.user, project)
        instance = services.record_progress(
            project=project, percent_complete=serializer.validated_data["percent_complete"],
            report_date=serializer.validated_data["report_date"],
            narrative=serializer.validated_data.get("narrative", ""), user=self.request.user
        )
        serializer.instance = instance
        self._audit("create", instance)

    @transaction.atomic
    def perform_destroy(self, instance):
        project = Project.all_objects.select_for_update().get(pk=instance.project_id)
        super().perform_destroy(instance)
        latest = ProgressUpdate.all_objects.filter(project=project).order_by("-report_date", "-id").first()
        project.progress_percent = latest.percent_complete if latest else 0
        project.save()
