"""Tenant, plan, subscription and usage API endpoints."""
import logging

import django_filters
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.enums import CLIENT_ROLES, Role, TenantType
from apps.common.permissions import IsSuperAdmin, IsTenantAdmin, RoleBasedAccessPermission

from . import billing, services
from .constants import PaymentProvider
from .models import ConsultantProfile, SubscriptionPlan, Tenant
from .serializers import (
    ChapaTransactionSerializer,
    ConsultantDirectorySerializer,
    ConsultantProfileSelfSerializer,
    SubscriptionPlanSerializer,
    TenantSerializer,
    TenantSubscriptionSerializer,
    UsageSerializer,
)

logger = logging.getLogger("wcpms")


class SubscriptionPlanViewSet(viewsets.ReadOnlyModelViewSet):
    """Public pricing catalogue (read-only)."""

    queryset = SubscriptionPlan.objects.filter(is_active=True)
    serializer_class = SubscriptionPlanSerializer
    permission_classes = [AllowAny]
    pagination_class = None


class TenantViewSet(viewsets.ModelViewSet):
    """Manage tenants.

    Super Admin manages all tenants (onboarding, suspension). A tenant admin
    may read and update only their own organisation.
    """

    serializer_class = TenantSerializer
    permission_classes = [RoleBasedAccessPermission]

    def get_permissions(self):
        # Creating/deleting tenants is a platform-level (Super Admin) action.
        if self.action in {"create", "destroy", "list"}:
            return [IsSuperAdmin()]
        return [RoleBasedAccessPermission()]

    def get_queryset(self):
        user = self.request.user
        if getattr(user, "is_super_admin", False):
            return Tenant.objects.all()
        # Non-super-admins only ever see their own tenant.
        return Tenant.objects.filter(pk=user.tenant_id)

    @extend_schema(responses=TenantSerializer)
    @action(detail=False, methods=["get", "patch"])
    def me(self, request):
        """Return (GET) or update (PATCH) the authenticated user's organisation."""
        if getattr(request.user, "is_super_admin", False) or not request.user.tenant_id:
            return Response({"detail": "No tenant associated with this user."},
                            status=status.HTTP_404_NOT_FOUND)
        tenant = Tenant.objects.get(pk=request.user.tenant_id)
        if request.method == "GET":
            return Response(TenantSerializer(tenant).data)

        # Editing the organisation's identity is an administrator action.
        if not IsTenantAdmin().has_permission(request, self):
            return Response(
                {"detail": "Only a tenant administrator may update the organisation."},
                status=status.HTTP_403_FORBIDDEN,
            )
        # A tenant admin may edit their organisation's identity and contacts,
        # but type and status are platform-controlled.
        payload = {
            key: value
            for key, value in request.data.items()
            if key not in {"tenant_type", "is_active"}
        }
        serializer = TenantSerializer(tenant, data=payload, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        from apps.audit.services import record_audit

        record_audit(
            request=request,
            action="update",
            entity="Tenant",
            entity_id=tenant.pk,
            details={"fields": list(serializer.validated_data)},
        )
        return Response(serializer.data)

    @extend_schema(responses=UsageSerializer)
    @action(detail=False, methods=["get"])
    def usage(self, request):
        """Return the current tenant's quota usage snapshot."""
        tenant = Tenant.objects.get(pk=request.user.tenant_id)
        return Response(services.get_usage(tenant))

    @extend_schema(responses=TenantSubscriptionSerializer)
    @action(detail=False, methods=["get"], url_path="subscription")
    def subscription(self, request):
        """Return the current tenant's subscription."""
        tenant = Tenant.objects.get(pk=request.user.tenant_id)
        sub = services.get_or_create_subscription(tenant)
        return Response(TenantSubscriptionSerializer(sub).data)

    @action(detail=False, methods=["post"], url_path="subscribe",
            permission_classes=[IsTenantAdmin])
    def subscribe(self, request):
        """Change plan.

        The Free tier switches immediately; a paid plan returns a Chapa
        ``checkout_url`` and only takes effect once the charge is verified.
        """
        tenant = Tenant.objects.get(pk=request.user.tenant_id)
        plan_code = request.data.get("plan_code")
        if not plan_code:
            return Response({"detail": "plan_code is required."},
                            status=status.HTTP_400_BAD_REQUEST)

        result = billing.start_plan_change(
            tenant,
            plan_code,
            provider=request.data.get("provider") or PaymentProvider.CHAPA,
            user=request.user,
            # Only the platform admin may grant a paid plan without paying.
            allow_manual=getattr(request.user, "is_super_admin", False),
        )
        if result["mode"] == "applied":
            return Response(TenantSubscriptionSerializer(result["subscription"]).data)
        return Response(result["checkout"])

    @extend_schema(responses=ChapaTransactionSerializer)
    @action(detail=False, methods=["post"], url_path="chapa/verify",
            permission_classes=[IsTenantAdmin])
    def chapa_verify(self, request):
        """Settle a Chapa payment after the shopper returns from checkout.

        This is also what makes the flow work in local development, where
        Chapa cannot reach a ``localhost`` callback URL.
        """
        tx_ref = request.data.get("tx_ref") or request.query_params.get("tx_ref")
        if not tx_ref:
            return Response({"detail": "tx_ref is required."},
                            status=status.HTTP_400_BAD_REQUEST)
        txn = billing.verify_chapa_payment(tx_ref, expected_tenant_id=request.user.tenant_id)
        return Response(ChapaTransactionSerializer(txn).data)

class ConsultantProfileFilter(django_filters.FilterSet):
    specialization = django_filters.CharFilter(lookup_expr="icontains")
    min_experience = django_filters.NumberFilter(
        field_name="years_of_experience", lookup_expr="gte"
    )
    min_rating = django_filters.NumberFilter(
        field_name="average_rating", lookup_expr="gte"
    )
    location = django_filters.CharFilter(
        field_name="tenant__address", lookup_expr="icontains"
    )

    class Meta:
        model = ConsultantProfile
        fields = []


class ConsultantDirectoryViewSet(viewsets.ReadOnlyModelViewSet):
    """``GET /api/v1/consultants/`` — active public Consultant profiles.

    A Client appointing a Consultant to one of its projects has, by definition,
    no prior link to that organisation: the two signed up separately. There is
    therefore nothing to scope the list by, and it returns every *active*
    Consultant tenant with a profile, searchable and filterable by the public
    marketplace fields.

    This is one of the few endpoints that reads tenant rows other than the
    caller's own. That is safe for two reasons: ``Tenant`` is not a
    ``TenantAwareModel`` (it is the isolation root, not an isolated table), and
    the serializer exposes only the public contact details an organisation
    publishes in order to be hired.
    """

    serializer_class = ConsultantDirectorySerializer
    permission_classes = [RoleBasedAccessPermission]
    filterset_class = ConsultantProfileFilter
    search_fields = [
        "tenant__name", "tenant__contact_email", "tenant__address",
        "specialization", "license_number", "bio",
    ]
    ordering_fields = [
        "tenant__name", "years_of_experience", "average_rating", "created_at",
    ]
    ordering = ["tenant__name"]
    # Clients browse the directory; a Consultant manages only their own profile
    # (and its CV / experience / license uploads) through ``me``.
    role_permissions = {
        "me": {Role.CONSULTANT},
        "default": CLIENT_ROLES,
    }

    def get_queryset(self):
        return ConsultantProfile.objects.select_related("tenant").filter(
            tenant__tenant_type=TenantType.CONSULTANT,
            tenant__is_active=True,
        )

    def get_serializer_class(self):
        if self.action == "me":
            return ConsultantProfileSelfSerializer
        return ConsultantDirectorySerializer

    @action(detail=False, methods=["get", "patch"], url_path="me")
    def me(self, request):
        """The signed-in Consultant's own profile: read or update details and uploads."""
        user = request.user
        if getattr(user, "is_super_admin", False) or not user.tenant_id:
            return Response(
                {"detail": "No consultant profile is linked to this account."},
                status=status.HTTP_404_NOT_FOUND,
            )
        tenant = user.tenant
        if tenant.tenant_type != TenantType.CONSULTANT:
            return Response(
                {"detail": "Only Consultant organisations have a consultant profile."},
                status=status.HTTP_403_FORBIDDEN,
            )
        profile, _ = ConsultantProfile.objects.get_or_create(tenant=tenant)
        if request.method == "GET":
            return Response(self.get_serializer(profile).data)

        serializer = self.get_serializer(profile, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        from apps.audit.services import record_audit

        record_audit(
            request=request,
            action="update",
            entity="ConsultantProfile",
            entity_id=profile.pk,
            details={"fields": list(serializer.validated_data)},
        )
        return Response(self.get_serializer(profile).data)


class ChapaCallbackView(APIView):
    """Unauthenticated endpoint Chapa calls once a payment finishes.

    Chapa documents a GET carrying ``{trx_ref, ref_id, status}``; the webhook
    variant POSTs the same shape, so both are accepted. Nothing in the request
    is trusted — the handler re-verifies with Chapa before any subscription
    changes — and it always answers 200 so a fault on our side does not leave
    Chapa retrying forever.
    """

    permission_classes = [AllowAny]
    authentication_classes = []  # no tenant context; the tx_ref identifies the tenant

    @extend_schema(responses=None)
    def get(self, request):
        return self._handle(request)

    @extend_schema(request=None, responses=None)
    def post(self, request):
        return self._handle(request)

    def _handle(self, request):
        payload = request.data if isinstance(request.data, dict) else {}
        tx_ref = (
            payload.get("trx_ref")
            or payload.get("tx_ref")
            or request.query_params.get("trx_ref")
            or request.query_params.get("tx_ref")
        )
        if not tx_ref:
            return Response({"status": "ignored", "detail": "no reference supplied"})

        try:
            txn = billing.verify_chapa_payment(tx_ref)
            return Response({"status": txn.status, "tx_ref": tx_ref})
        except Exception:  # noqa: BLE001 — never surface internals to the gateway
            logger.exception("Chapa callback verification failed for %s", tx_ref)
            return Response({"status": "error", "tx_ref": tx_ref})
