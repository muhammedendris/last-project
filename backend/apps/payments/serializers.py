"""Serializers for payment certificates and their workflow actions."""
from rest_framework import serializers
from decimal import Decimal
from .constants import PaymentMethod

from .models import PaymentCertificate


class PaymentCertificateSerializer(serializers.ModelSerializer):
    history = serializers.SerializerMethodField()
    settlement = serializers.SerializerMethodField()

    def get_history(self, obj):
        from apps.audit.models import AuditLog
        return [{"action": entry.action, "actor": getattr(entry.actor, "full_name", None),
                 "created_at": entry.created_at, "details": entry.details}
                for entry in AuditLog.objects.filter(entity="PaymentCertificate", entity_id=str(obj.pk)).select_related("actor").order_by("created_at", "id")]

    def get_settlement(self, obj):
        from .models import Disbursement
        settlement = Disbursement.all_objects.filter(certificate=obj).first()
        if not settlement:
            return None
        return {"number": settlement.disbursement_number, "amount": str(settlement.amount),
                "method": settlement.method, "reference": settlement.reference, "paid_at": settlement.paid_at}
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
            "period_description", "work_items", "approved_work_items", "claimed_amount", "approved_amount", "history", "settlement",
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


class WorkItemSerializer(serializers.Serializer):
    description = serializers.CharField(max_length=255)
    unit = serializers.CharField(max_length=30)
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3, min_value=Decimal("0.001"))
    rate = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0"))


class RaiseCertificateSerializer(serializers.Serializer):
    project = serializers.IntegerField()
    claimed_amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    period_description = serializers.CharField(required=False, allow_blank=True, default="")
    work_items = WorkItemSerializer(many=True, allow_empty=False)


class VerifyCertificateSerializer(serializers.Serializer):
    approve = serializers.BooleanField()
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    # Optional partial-approval amount (UC-15 A2).
    approved_amount = serializers.DecimalField(
        max_digits=14, decimal_places=2, required=False, allow_null=True
    )
    approved_quantities = serializers.ListField(child=serializers.DecimalField(max_digits=14, decimal_places=3, min_value=Decimal("0")), required=False)


class ResubmitCertificateSerializer(serializers.Serializer):
    claimed_amount = serializers.DecimalField(
        max_digits=14, decimal_places=2, required=False, allow_null=True
    )
    period_description = serializers.CharField(required=False, allow_blank=True)
    work_items = WorkItemSerializer(many=True, required=False, allow_empty=False)


class RecordPaymentSerializer(serializers.Serializer):
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    method = serializers.ChoiceField(choices=PaymentMethod.choices, default=PaymentMethod.BANK_TRANSFER)
    reference = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    force = serializers.BooleanField(required=False, default=False)
