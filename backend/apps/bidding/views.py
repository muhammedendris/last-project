"""Bidding & contracting API endpoints (FREQ-14)."""
from drf_spectacular.utils import extend_schema
from rest_framework import status as http_status
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from django.db import transaction
from django.utils import timezone
from apps.common.exceptions import WorkflowError
from .constants import BidStatus

from apps.common.enums import Role
from apps.common.permissions import IsProcurementManager, RoleBasedAccessPermission

from . import services
from .models import Bid, BidProposal, Contract
from .serializers import (
    AwardSerializer,
    BidProposalSerializer,
    BidSerializer,
    ContractSerializer,
    ScoreSerializer,
)

# Posting a bid and awarding the resulting contract belong exclusively to the
# Procurement / Bid Manager (FREQ-14) — the Client Admin administers the
# organisation but does not run the tender itself.
BID_TENDER_ROLES = {Role.PROCUREMENT_MANAGER}
# Evaluation-support actions the owner's admin may also perform alongside
# procurement (editing a draft bid's wording, scoring a proposal).
CLIENT_BID_ROLES = {Role.CLIENT_ADMIN, Role.PROCUREMENT_MANAGER}
CONTRACTOR_PROPOSAL_ROLES = {Role.CONTRACTOR_ADMIN, Role.CONTRACTOR_PM}


class BidViewSet(viewsets.ModelViewSet):
    """Bids: posted by Clients, browsed by Contractors (competitor-isolated)."""

    serializer_class = BidSerializer
    permission_classes = [RoleBasedAccessPermission]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    search_fields = ["title", "scope_summary"]
    filterset_fields = ["status"]
    audit_entity = "Bid"
    # A bid is owned by the client but acted on by competing contractors, so
    # object access follows services.visible_bids_for() rather than tenant
    # equality (see RoleBasedAccessPermission.has_object_permission).
    cross_tenant_shared = True
    role_permissions = {
        "create": BID_TENDER_ROLES,
        "update": BID_TENDER_ROLES,
        "partial_update": BID_TENDER_ROLES,
        "destroy": BID_TENDER_ROLES,
        "award": BID_TENDER_ROLES,
        "submit_proposal": CONTRACTOR_PROPOSAL_ROLES,
    }
    # Creating a bid and awarding a contract are held solely by the Procurement
    # Manager, so they carry a dedicated guard as well as the role map above.
    # ``create`` is a built-in action and cannot take @action(permission_classes=…),
    # hence the get_permissions() override rather than a decorator.
    _procurement_only_actions = {"create", "award"}

    def get_permissions(self):
        # Append the guard rather than replace the list, so the object-level
        # checks in RoleBasedAccessPermission still run.
        if getattr(self, "action", None) in self._procurement_only_actions:
            return [*super().get_permissions(), IsProcurementManager()]
        return super().get_permissions()

    def get_queryset(self):
        return services.visible_bids_for(self.request.user)

    def _audit(self, action_name, instance):
        from apps.audit.services import record_audit

        record_audit(request=self.request, action=action_name, entity="Bid",
                     entity_id=instance.pk)

    def perform_create(self, serializer):
        services.require_subscription(self.request.user)
        instance = serializer.save(
            tenant_id=self.request.user.tenant_id, created_by=self.request.user
        )
        self._audit("create", instance)
        from apps.tenants.models import Tenant
        from apps.notifications.services import notify
        for tenant_id in Tenant.objects.filter(tenant_type="contractor", is_active=True, subscription__status__in=["active", "trialing"]).values_list("id", flat=True):
            notify(tenant_id=tenant_id, title="New bid invitation", message=instance.title,
                   link="/bidding", event_key=f"bid:{instance.pk}:published")

    @transaction.atomic
    def perform_update(self, serializer):
        services.require_subscription(self.request.user)
        bid = Bid.all_objects.select_for_update().get(pk=serializer.instance.pk)
        serializer.instance = bid
        if bid.status != BidStatus.OPEN or bid.submission_deadline <= timezone.now():
            raise WorkflowError(detail="Published bids can only be edited before their deadline.")
        instance = serializer.save()
        self._audit("update", instance)

    @extend_schema(request=BidProposalSerializer, responses=BidProposalSerializer)
    @action(detail=True, methods=["post"], url_path="submit-proposal",
            parser_classes=[MultiPartParser, FormParser, JSONParser])
    def submit_proposal(self, request, pk=None):
        """UC-14: a contractor submits (or updates) a proposal for this bid."""
        bid = self.get_object()
        # The bid is identified by the URL, so callers do not repeat it in the
        # body — inject it before validation to satisfy the serializer's
        # required ``bid`` field.
        data = request.data.copy() if hasattr(request.data, "copy") else dict(request.data)
        data["bid"] = bid.pk
        serializer = BidProposalSerializer(data=data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        proposal = services.submit_proposal(
            bid=bid, user=request.user, data=serializer.validated_data
        )
        from apps.audit.services import record_audit

        record_audit(request=request, action="submit", entity="BidProposal",
                     entity_id=proposal.pk)
        return Response(BidProposalSerializer(proposal).data,
                        status=http_status.HTTP_201_CREATED)

    @extend_schema(request=AwardSerializer, responses=ContractSerializer)
    @action(detail=True, methods=["post"], parser_classes=[MultiPartParser, FormParser, JSONParser])
    def award(self, request, pk=None):
        """FREQ-14: award the bid and transition it into an active project.

        Procurement Manager only — see ``_procurement_only_actions``.
        """
        bid = self.get_object()
        serializer = AwardSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        contract = services.award_bid(
            bid=bid,
            proposal_id=data["proposal_id"],
            contract_file=data.get("contract_file"),
            contract_value=data.get("contract_value"),
            consultant_tenant_id=data.get("consultant_tenant_id"),
            signed_date=data.get("signed_date"),
            user=request.user,
            project_start_date=data.get("project_start_date"),
            project_end_date=data.get("project_end_date"),
        )
        from apps.audit.services import record_audit

        record_audit(request=request, action="transition", entity="Bid", entity_id=bid.pk,
                     details={"awarded_to_proposal": data["proposal_id"]})
        return Response(ContractSerializer(contract).data, status=http_status.HTTP_201_CREATED)


class BidProposalViewSet(viewsets.ModelViewSet):
    """Proposals — strictly competitor-isolated at the query layer."""

    serializer_class = BidProposalSerializer
    permission_classes = [RoleBasedAccessPermission]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    filterset_fields = ["bid", "status"]
    http_method_names = ["get", "post", "patch", "head", "options"]
    # The client evaluating a proposal is not its owning tenant; competitor
    # isolation is enforced by services.visible_proposals_for().
    cross_tenant_shared = True
    role_permissions = {
        "create": CONTRACTOR_PROPOSAL_ROLES,
        "partial_update": CONTRACTOR_PROPOSAL_ROLES,
        "score": CLIENT_BID_ROLES,
    }

    def get_queryset(self):
        return services.visible_proposals_for(self.request.user)

    def perform_create(self, serializer):
        bid = serializer.validated_data["bid"]
        proposal = services.submit_proposal(
            bid=bid, user=self.request.user, data=serializer.validated_data
        )
        serializer.instance = proposal

    def perform_update(self, serializer):
        old = serializer.instance
        data = {field: getattr(old, field) for field in ("proposed_price", "completion_schedule", "technical_narrative", "team_qualifications", "supporting_doc")}
        data.update(serializer.validated_data)
        serializer.instance = services.submit_proposal(bid=old.bid, user=self.request.user, data=data)
        from apps.audit.services import record_audit
        record_audit(request=self.request, action="update", entity="BidProposal", entity_id=old.pk)

    @extend_schema(request=ScoreSerializer, responses=BidProposalSerializer)
    @action(detail=True, methods=["post"])
    @transaction.atomic
    def score(self, request, pk=None):
        """Client procurement manager scores a proposal during evaluation."""
        proposal = self.get_object()
        services.require_subscription(request.user)
        proposal.bid = Bid.all_objects.select_for_update().get(pk=proposal.bid_id)
        if proposal.bid.submission_deadline > timezone.now():
            raise WorkflowError(detail="Evaluation starts after the submission deadline.")
        if proposal.bid.status not in {BidStatus.OPEN, BidStatus.UNDER_EVALUATION}:
            raise WorkflowError(detail="This bid is no longer under evaluation.")
        serializer = ScoreSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        proposal.score = serializer.validated_data["score"]
        proposal.save(update_fields=["score", "updated_at", "row_version"])
        if proposal.bid.status == BidStatus.OPEN:
            proposal.bid.transition_to(BidStatus.UNDER_EVALUATION)
        from apps.audit.services import record_audit
        record_audit(request=request, action="update", entity="BidProposal", entity_id=proposal.pk,
                     details={"score": str(proposal.score)})
        return Response(BidProposalSerializer(proposal).data)


class ContractViewSet(viewsets.ReadOnlyModelViewSet):
    """Read-only contract records (created via the award action)."""

    serializer_class = ContractSerializer
    permission_classes = [RoleBasedAccessPermission]
    # Visible to both the owning client and the winning contractor (see below).
    cross_tenant_shared = True

    def get_queryset(self):
        user = self.request.user
        if getattr(user, "is_super_admin", False):
            return Contract.all_objects.all()
        # Visible to the owning client and the collaborating contractor tenant.
        from django.db.models import Q

        return Contract.all_objects.filter(
            Q(tenant_id=user.tenant_id) | Q(winning_proposal__tenant_id=user.tenant_id)
        ).distinct()
