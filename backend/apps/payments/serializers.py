"""Serializers for payment certificates and their workflow actions."""
from rest_framework import serializers

from .models import PaymentCertificate


class PaymentCertificateSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    project_name = serializers.CharField(source="project.name", read_only=True)
    requested_by_name = serializers.CharField(
        source="requested_by.full_name", read_only=True, default=None
    )
    verified_by_name = serializers.CharField(
        source="verified_by.full_name", read_only=True, default=None
    )
    paid_by_name = serializers.CharField(source="paid_by.full_name", read_only=True, default=None)

    class Meta:
        model = PaymentCertificate
        fields = [
            "id", "certificate_number", "project", "project_name", "contract",
            "period_description", "work_items", "claimed_amount", "approved_amount",
            "status", "status_display",
            "requested_by", "requested_by_name", "verified_by", "verified_by_name",
            "paid_by", "paid_by_name", "consultant_notes", "finance_notes",
            "verified_at", "paid_at", "created_at",
        ]
        read_only_fields = [
            "id", "certificate_number", "approved_amount", "status",
            "requested_by", "verified_by", "paid_by", "consultant_notes",
            "finance_notes", "verified_at", "paid_at", "created_at",
        ]


class RaiseCertificateSerializer(serializers.Serializer):
    project = serializers.IntegerField()
    claimed_amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    period_description = serializers.CharField(required=False, allow_blank=True, default="")
    work_items = serializers.ListField(child=serializers.DictField(), required=False, default=list)


class VerifyCertificateSerializer(serializers.Serializer):
    approve = serializers.BooleanField()
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    # Optional partial-approval amount (UC-15 A2).
    approved_amount = serializers.DecimalField(
        max_digits=14, decimal_places=2, required=False, allow_null=True
    )


class ResubmitCertificateSerializer(serializers.Serializer):
    claimed_amount = serializers.DecimalField(
        max_digits=14, decimal_places=2, required=False, allow_null=True
    )
    period_description = serializers.CharField(required=False, allow_blank=True)
    work_items = serializers.ListField(child=serializers.DictField(), required=False)


class RecordPaymentSerializer(serializers.Serializer):
    notes = serializers.CharField(required=False, allow_blank=True, default="")
