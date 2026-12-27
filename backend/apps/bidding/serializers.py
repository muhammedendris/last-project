"""Serializers for bids, proposals and contracts."""
from rest_framework import serializers

from apps.common.validators import validate_non_negative_amount, validate_upload_size

from .models import Bid, BidProposal, Contract


class BidSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    proposal_count = serializers.SerializerMethodField()
    owner_name = serializers.CharField(source="tenant.name", read_only=True)

    class Meta:
        model = Bid
        fields = [
            "id", "title", "scope_summary", "evaluation_criteria", "submission_deadline",
            "estimated_budget", "status", "status_display",
            "boq_file", "spec_file", "drawing_file",
            "owner_name", "proposal_count", "created_by", "created_at",
        ]
        read_only_fields = ["id", "status", "created_by", "owner_name",
                            "proposal_count", "created_at"]

    def get_proposal_count(self, obj):
        # Only the bid owner (client) sees the real count; contractors see 0/None
        # to avoid leaking competitive intelligence.
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user and (getattr(user, "is_super_admin", False) or obj.tenant_id == user.tenant_id):
            # ``obj.proposals`` is the reverse manager of BidProposal, which
            # carries the tenant-scoped TenantManager. Under the client's
            # request context it would only count proposals owned by the client
            # tenant — contractor proposals are invisible, so the count always
            # read 0. Count through the unscoped manager instead.
            return BidProposal.all_objects.filter(bid_id=obj.pk).count()
        return None

    def validate_estimated_budget(self, value):
        return validate_non_negative_amount(value)

    def validate_submission_deadline(self, value):
        from django.utils import timezone

        if value <= timezone.now():
            raise serializers.ValidationError("Submission deadline must be in the future.")
        return value

    def _validate_files(self, attrs):
        for field in ("boq_file", "spec_file", "drawing_file"):
            if attrs.get(field):
                validate_upload_size(attrs[field])
        return attrs

    def validate(self, attrs):
        if self.instance is None:
            missing = {field: "This attachment is required to publish a bid." for field in ("boq_file", "spec_file") if not attrs.get(field)}
            if missing:
                raise serializers.ValidationError(missing)
        return self._validate_files(attrs)


class BidProposalSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    contractor_name = serializers.CharField(source="tenant.name", read_only=True)
    bid_title = serializers.CharField(source="bid.title", read_only=True)
    # A proposal deliberately points at *another* tenant's bid, so this field
    # cannot resolve against the tenant-scoped default manager (which would make
    # every client-owned bid an "invalid pk" for the bidding contractor).
    # ``validate_bid`` re-applies the real rule instead: the bid must be one
    # ``visible_bids_for()`` grants this user.
    bid = serializers.PrimaryKeyRelatedField(queryset=Bid.all_objects.all())

    class Meta:
        model = BidProposal
        fields = [
            "id", "bid", "bid_title", "proposed_price", "completion_schedule",
            "technical_narrative", "team_qualifications", "supporting_doc",
            "status", "status_display", "score", "contractor_name",
            "submitted_by", "created_at",
        ]
        read_only_fields = ["id", "status", "score", "contractor_name", "bid_title",
                            "submitted_by", "created_at"]

    def validate_bid(self, value):
        """Confine the referenced bid to those the caller may actually see."""
        from .services import visible_bids_for

        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            raise serializers.ValidationError("Authentication is required.")
        if not visible_bids_for(user).filter(pk=value.pk).exists():
            raise serializers.ValidationError("This bid is not available to you.")
        if self.instance and value.pk != self.instance.bid_id:
            raise serializers.ValidationError("A proposal cannot be moved to another bid.")
        return value

    def validate_proposed_price(self, value):
        return validate_non_negative_amount(value)

    def validate_supporting_doc(self, value):
        if value:
            validate_upload_size(value)
        return value


class AwardSerializer(serializers.Serializer):
    """Body for the award action (contract upload transitions Bid→Project)."""

    proposal_id = serializers.IntegerField()
    contract_value = serializers.DecimalField(
        max_digits=14, decimal_places=2, required=False
    )
    consultant_tenant_id = serializers.IntegerField(required=False, allow_null=True)
    signed_date = serializers.DateField(required=False, allow_null=True)
    contract_file = serializers.FileField()
    project_start_date = serializers.DateField(required=False)
    project_end_date = serializers.DateField(required=False)

    def validate_contract_file(self, value):
        return validate_upload_size(value)

    def validate_contract_value(self, value):
        return validate_non_negative_amount(value)

    def validate(self, attrs):
        if attrs.get("project_start_date") and attrs.get("project_end_date") and attrs["project_end_date"] < attrs["project_start_date"]:
            raise serializers.ValidationError({"project_end_date": "End date must be on or after start date."})
        return attrs


class ContractSerializer(serializers.ModelSerializer):
    class Meta:
        model = Contract
        fields = [
            "id", "bid", "winning_proposal", "project", "contract_file",
            "contract_value", "signed_date", "created_at",
        ]
        read_only_fields = fields


class ScoreSerializer(serializers.Serializer):
    score = serializers.DecimalField(max_digits=5, decimal_places=2, min_value=0, max_value=100)
