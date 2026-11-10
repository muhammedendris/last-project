"""
Super Admin (global) platform-administration API — ``/api/v1/platform/``.

Every endpoint here is gated by :class:`~apps.common.permissions.IsSuperAdmin`,
so a tenant user gets a 403 regardless of their own role. The surface is
deliberately limited to *platform* entities:

    GET    /platform/metrics/                    global KPI snapshot
    GET    /platform/tenants/                    tenant directory (filter/search)
    POST   /platform/tenants/                    onboard a tenant + first admin
    GET    /platform/tenants/{id}/               one tenant's account record
    PATCH  /platform/tenants/{id}/               edit contact details
    POST   /platform/tenants/{id}/suspend/       soft-suspend (reversible)
    POST   /platform/tenants/{id}/activate/      reactivate
    POST   /platform/tenants/{id}/assign-plan/   grant a plan without payment
    GET    /platform/tenants/{id}/usage/         that tenant's quota usage
    GET    /platform/subscriptions/              subscription tracking table
    GET    /platform/activity/                   global audit feed

What is *not* here is the point: there is no route to a tenant's projects,
budgets, expenses, materials or documents. See the note on
:class:`~apps.common.permissions.IsSuperAdmin` for how that boundary holds.
"""
import logging

from django.db import transaction
from django.db.models import Count, Q
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status as http_status
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.serializers import AuditLogSerializer
from apps.common.enums import Role, TenantType
from apps.common.pagination import DefaultPagination
from apps.common.permissions import IsSuperAdmin
from apps.common.tenant_context import bypass_tenant_scope, tenant_context

from . import platform_services, services
from .models import SubscriptionPlan, Tenant, TenantSubscription
from .platform_serializers import (
    PlatformAuditQuerySerializer, PlatformAuditSerializer, PlatformPlanSerializer,
    PlatformSubscriptionSerializer, PlatformUserSerializer,
)
from .serializers import (
    AssignPlanSerializer,
    PlatformMetricsSerializer,
    PlatformTenantSerializer,
    SuspendTenantSerializer,
    TenantOnboardSerializer,
    TenantSubscriptionSerializer,
    UsageSerializer,
)

logger = logging.getLogger("wcpms")


class PlatformMetricsView(APIView):
    """Global KPI snapshot: tenant counts, active projects, MRR, plan mix."""

    permission_classes = [IsSuperAdmin]

    @extend_schema(responses=PlatformMetricsSerializer)
    def get(self, request):
        return Response(platform_services.platform_metrics())


class PlatformTenantViewSet(viewsets.ModelViewSet):
    """Tenant lifecycle management for the platform administrator.

    ``destroy`` is deliberately absent: deleting a tenant would cascade through
    every project, expense and document it owns. Suspension
    (:meth:`suspend`) achieves the operational goal reversibly, so the
    destructive path is not exposed over the API at all.
    """

    serializer_class = PlatformTenantSerializer
    permission_classes = [IsSuperAdmin]
    pagination_class = DefaultPagination
    http_method_names = ["get", "post", "patch", "head", "options"]
    filterset_fields = ["tenant_type", "is_active"]
    search_fields = ["name", "contact_email", "slug"]
    ordering_fields = ["created_at", "name"]

    def get_queryset(self):
        qs = platform_services.tenant_directory_queryset()
        # ``status`` is a derived field (suspension + billing health), so it is
        # filtered here rather than through filterset_fields.
        wanted = self.request.query_params.get("status")
        if wanted == "suspended":
            qs = qs.filter(is_active=False)
        elif wanted == "past_due":
            qs = qs.filter(is_active=True, subscription__status="past_due")
        elif wanted == "trialing":
            qs = qs.filter(is_active=True, subscription__status="trialing")
        elif wanted == "active":
            qs = qs.filter(Q(subscription__status="active") | Q(subscription__isnull=True), is_active=True)
        elif wanted == "canceled":
            qs = qs.filter(is_active=True, subscription__status="canceled")
        return qs

    # --- onboarding --------------------------------------------------------
    @extend_schema(request=TenantOnboardSerializer, responses=PlatformTenantSerializer)
    def create(self, request, *args, **kwargs):
        """Onboard an organisation together with its first administrator."""
        serializer = TenantOnboardSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tenant = self._onboard(serializer.validated_data)
        # Re-read through the directory queryset so the annotated counts are present.
        tenant = platform_services.tenant_directory_queryset().get(pk=tenant.pk)
        return Response(
            PlatformTenantSerializer(tenant).data, status=http_status.HTTP_201_CREATED
        )

    # A tenant type determines which role its administrator holds — the same
    # mapping self-service signup uses (accounts.RegisterSerializer._ADMIN_ROLE).
    _ADMIN_ROLE = {
        TenantType.CLIENT: Role.CLIENT_ADMIN,
        TenantType.CONTRACTOR: Role.CONTRACTOR_ADMIN,
        TenantType.CONSULTANT: Role.CONSULTANT,
    }

    @transaction.atomic
    def _onboard(self, data):
        from apps.accounts.models import User
        from apps.audit.services import record_audit

        tenant_type = data["tenant_type"]
        with bypass_tenant_scope():
            tenant = Tenant.objects.create(
                name=data["name"],
                tenant_type=tenant_type,
                contact_email=data.get("contact_email", ""),
                phone=data.get("phone", ""),
                address=data.get("address", ""),
            )
            services.get_or_create_subscription(tenant)
            plan_code = data.get("plan_code")
            if plan_code and plan_code != "free":
                # Platform-granted plan: no payment is taken (see assign_plan).
                platform_services.assign_plan(tenant, plan_code, actor=self.request.user)

            with tenant_context(tenant.id):
                admin = User.objects.create_user(
                    email=data["admin_email"],
                    password=data["admin_password"],
                    full_name=data["admin_full_name"],
                    role=self._ADMIN_ROLE[tenant_type],
                    tenant=tenant,
                )

        record_audit(
            request=self.request,
            tenant_id=tenant.id,
            action="create",
            entity="Tenant",
            entity_id=tenant.id,
            details={
                "name": tenant.name,
                "tenant_type": tenant_type,
                "admin_email": admin.email,
                "onboarded_by_platform_admin": True,
            },
        )
        return tenant

    def perform_update(self, serializer):
        from apps.audit.services import record_audit

        tenant = serializer.save()
        record_audit(
            request=self.request, tenant_id=tenant.id, action="update",
            entity="Tenant", entity_id=tenant.id, details={"name": tenant.name},
        )

    # --- lifecycle actions -------------------------------------------------
    @extend_schema(request=SuspendTenantSerializer, responses=PlatformTenantSerializer)
    @action(detail=True, methods=["post"])
    def suspend(self, request, pk=None):
        """Suspend a tenant. Reversible — no data is removed."""
        serializer = SuspendTenantSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tenant = platform_services.set_tenant_active(
            self.get_object(), active=False, actor=request.user,
            reason=serializer.validated_data.get("reason", ""),
        )
        return Response(PlatformTenantSerializer(platform_services.tenant_directory_queryset().get(pk=tenant.pk)).data)

    @extend_schema(request=None, responses=PlatformTenantSerializer)
    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        """Reactivate a suspended tenant."""
        tenant = platform_services.set_tenant_active(
            self.get_object(), active=True, actor=request.user
        )
        return Response(PlatformTenantSerializer(platform_services.tenant_directory_queryset().get(pk=tenant.pk)).data)

    @extend_schema(request=AssignPlanSerializer, responses=TenantSubscriptionSerializer)
    @action(detail=True, methods=["post"], url_path="assign-plan")
    def assign_plan(self, request, pk=None):
        """Move a tenant onto a plan directly, without taking a payment."""
        serializer = AssignPlanSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        subscription = platform_services.assign_plan(
            self.get_object(), serializer.validated_data["plan_code"], actor=request.user
        )
        return Response(TenantSubscriptionSerializer(subscription).data)

    @extend_schema(responses=UsageSerializer)
    @action(detail=True, methods=["get"])
    def usage(self, request, pk=None):
        """Quota usage for one tenant — counts and limits, not records."""
        with bypass_tenant_scope():
            return Response(services.get_usage(self.get_object()))


class PlatformSubscriptionViewSet(viewsets.ReadOnlyModelViewSet):
    """SaaS subscription tracking across every tenant (read-only)."""

    serializer_class = PlatformSubscriptionSerializer
    permission_classes = [IsSuperAdmin]
    pagination_class = DefaultPagination
    filterset_fields = ["status", "provider", "plan", "tenant"]
    search_fields = ["tenant__name", "tenant__contact_email"]
    ordering_fields = ["created_at", "current_period_end"]

    def get_queryset(self):
        with bypass_tenant_scope():
            return TenantSubscription.objects.select_related("tenant", "plan").order_by(
                "-created_at"
            )


class PlatformActivityView(APIView):
    """Recent platform activity — the global audit trail, newest first."""

    permission_classes = [IsSuperAdmin]

    @extend_schema(responses=AuditLogSerializer(many=True))
    def get(self, request):
        try:
            limit = max(1, min(int(request.query_params.get("limit", 25)), 100))
        except (TypeError, ValueError):
            limit = 25
        entries = platform_services.platform_activity(limit=limit)
        data = AuditLogSerializer(entries, many=True).data
        # Attach the tenant name so the feed can say *whose* action it was; the
        # per-tenant audit serializer has no need for it.
        for row, entry in zip(data, entries):
            row["tenant_name"] = entry.tenant.name if entry.tenant_id else "Platform"
        return Response({"count": len(data), "results": data})


class PlatformUserViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin,
                          mixins.CreateModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet):
    """Global account administration, without access to tenant business records."""
    serializer_class = PlatformUserSerializer
    permission_classes = [IsSuperAdmin]
    pagination_class = DefaultPagination
    http_method_names = ["get", "post", "patch", "head", "options"]
    filterset_fields = ["tenant", "role", "is_active"]
    search_fields = ["email", "full_name", "tenant__name"]
    ordering_fields = ["full_name", "created_at", "email"]

    def get_queryset(self):
        from apps.accounts.models import User
        return User.objects.select_related("tenant").order_by("full_name", "id")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = platform_services.save_platform_user(dict(serializer.validated_data), actor=request.user)
        return Response(self.get_serializer(user).data, status=http_status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        user = self.get_object()
        serializer = self.get_serializer(user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        user = platform_services.save_platform_user(dict(serializer.validated_data), actor=request.user, user_id=user.pk)
        return Response(self.get_serializer(user).data)


class PlatformPlanViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin,
                          mixins.UpdateModelMixin, viewsets.GenericViewSet):
    """Configure the four SRS subscription tiers; retiring a tier preserves subscribers."""
    serializer_class = PlatformPlanSerializer
    permission_classes = [IsSuperAdmin]
    pagination_class = None
    http_method_names = ["get", "patch", "head", "options"]

    def get_queryset(self):
        return SubscriptionPlan.objects.annotate(subscriber_count=Count("subscriptions")).order_by("price_monthly", "id")

    def perform_update(self, serializer):
        from apps.audit.services import record_audit
        fields = ("name", "price_monthly", "max_projects", "max_users", "max_storage_mb", "is_active")
        before = {key: str(getattr(serializer.instance, key)) for key in fields}
        plan = serializer.save()
        record_audit(request=self.request, action="update", entity="SubscriptionPlan", entity_id=plan.pk,
                     details={"name": plan.name, "before": before, "after": {key: str(getattr(plan, key)) for key in fields}})


class PlatformAuditViewSet(viewsets.ReadOnlyModelViewSet):
    """Searchable, paginated, immutable audit trail across the platform (NFR-8)."""
    serializer_class = PlatformAuditSerializer
    permission_classes = [IsSuperAdmin]
    pagination_class = DefaultPagination
    filterset_fields = ["tenant", "actor", "entity"]
    search_fields = ["actor__full_name", "actor__email", "tenant__name", "entity", "entity_id"]
    ordering_fields = ["created_at"]

    def list(self, request, *args, **kwargs):
        from django.conf import settings
        response = super().list(request, *args, **kwargs)
        response.data["timezone"] = settings.TIME_ZONE
        return response

    def get_queryset(self):
        from apps.audit.models import AuditLog
        query = PlatformAuditQuerySerializer(data=self.request.query_params)
        query.is_valid(raise_exception=True)
        params = query.validated_data
        rows = AuditLog.objects.select_related("tenant", "actor").order_by("-created_at", "-id")
        if params.get("action"):
            rows = rows.filter(action=params["action"])
        if params.get("start_date"):
            rows = rows.filter(created_at__date__gte=params["start_date"])
        if params.get("end_date"):
            rows = rows.filter(created_at__date__lte=params["end_date"])
        return rows


class PlatformSystemView(APIView):
    permission_classes = [IsSuperAdmin]

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request):
        return Response(platform_services.system_status())
