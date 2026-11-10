"""Payment-certificate API: create + workflow transition actions (FREQ-15)."""
from drf_spectacular.utils import extend_schema
from rest_framework import status as http_status
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.common.enums import Role
from apps.common.permissions import (
    IsConsultantQC,
    IsFinanceController,
    IsSiteEngineer,
    RoleBasedAccessPermission,
)
from apps.projects.services import get_visible_project_or_raise

from . import services
from .serializers import (
    PaymentCertificateSerializer,
    RaiseCertificateSerializer,
    RecordPaymentSerializer,
    ResubmitCertificateSerializer,
    VerifyCertificateSerializer,
)


class PaymentCertificateViewSet(viewsets.ReadOnlyModelViewSet):
    """List/retrieve certificates plus the sequential workflow actions.

    Creation and transitions are exposed as explicit actions (rather than
    plain CRUD) because each one is a role-gated, audited state change.
    """

    serializer_class = PaymentCertificateSerializer
    permission_classes = [RoleBasedAccessPermission]
    filterset_fields = ["project", "status"]
    ordering_fields = ["created_at"]
    # A certificate is raised by the contractor's engineer, verified by the
    # consultant and paid by the client — three tenants on one row. Visibility
    # is decided by services.visible_certificates_for(), not by tenant equality.
    cross_tenant_shared = True
    # Each step of UC-15 belongs to exactly one role, and no role may perform
    # two consecutive steps — that separation of duties is the control that
    # makes the certificate chain trustworthy. The per-action guards below
    # (IsSiteEngineer / IsConsultantQC / IsFinanceController) are the
    # authoritative check; this map keeps the rules visible in one place and
    # covers them if a decorator is ever dropped.
    role_permissions = {
        "raise_certificate": {Role.SITE_ENGINEER},
        "verify": {Role.CONSULTANT},
        "resubmit": {Role.SITE_ENGINEER},
        "record_payment": {Role.FINANCE_CONTROLLER},
    }

    def get_queryset(self):
        return services.visible_certificates_for(self.request.user)

    @extend_schema(request=RaiseCertificateSerializer, responses=PaymentCertificateSerializer)
    @action(detail=False, methods=["post"], url_path="raise",
            permission_classes=[RoleBasedAccessPermission, IsSiteEngineer])
    def raise_certificate(self, request):
        """UC-15 step 1: Site Engineer raises a payment certificate.

        Restricted to the Site Engineer — the role that witnesses the work on
        site is the only one that may claim for it.
        """
        serializer = RaiseCertificateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        project = get_visible_project_or_raise(request.user, data["project"])
        certificate = services.raise_certificate(
            project=project,
            user=request.user,
            claimed_amount=data["claimed_amount"],
            period_description=data["period_description"],
            work_items=data["work_items"],
        )
        return Response(PaymentCertificateSerializer(certificate).data,
                        status=http_status.HTTP_201_CREATED)

    @extend_schema(request=VerifyCertificateSerializer, responses=PaymentCertificateSerializer)
    @action(detail=True, methods=["post"],
            permission_classes=[RoleBasedAccessPermission, IsConsultantQC])
    def verify(self, request, pk=None):
        """UC-15 step 2: Consultant / QC approves (or rejects) the certificate.

        Restricted to the Consultant role: verification is an independent
        quality check, so neither the claiming contractor nor the paying client
        may sign it off.
        """
        certificate = self.get_object()
        serializer = VerifyCertificateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        certificate = services.verify_certificate(
            certificate=certificate,
            user=request.user,
            approve=data["approve"],
            notes=data["notes"],
            approved_amount=data.get("approved_amount"),
            approved_quantities=data.get("approved_quantities"),
        )
        return Response(PaymentCertificateSerializer(certificate).data)

    @extend_schema(request=ResubmitCertificateSerializer, responses=PaymentCertificateSerializer)
    @action(detail=True, methods=["post"],
            permission_classes=[RoleBasedAccessPermission, IsSiteEngineer])
    def resubmit(self, request, pk=None):
        """UC-15 A1 follow-up: Site Engineer resubmits a revised certificate."""
        certificate = self.get_object()
        serializer = ResubmitCertificateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        certificate = services.resubmit_certificate(
            certificate=certificate,
            user=request.user,
            claimed_amount=data.get("claimed_amount"),
            work_items=data.get("work_items"),
            period_description=data.get("period_description"),
        )
        return Response(PaymentCertificateSerializer(certificate).data)

    @extend_schema(request=RecordPaymentSerializer, responses=PaymentCertificateSerializer)
    @action(detail=True, methods=["post"], url_path="record-payment",
            permission_classes=[RoleBasedAccessPermission, IsFinanceController])
    def record_payment(self, request, pk=None):
        """UC-15 step 3: Budget / Finance Controller disburses the payment.

        Restricted to the Finance Controller — releasing money is the one
        capability the client's finance function holds exclusively, so not even
        the Client Admin may execute a disbursement.
        """
        certificate = self.get_object()
        serializer = RecordPaymentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        certificate = services.record_payment(
            certificate=certificate, user=request.user,
            notes=serializer.validated_data["notes"],
            method=serializer.validated_data["method"], reference=serializer.validated_data["reference"],
            force=serializer.validated_data["force"],
        )
        return Response(PaymentCertificateSerializer(certificate).data)
