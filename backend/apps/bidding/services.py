"""
Bidding business services — visibility rules and the bid→active-project
award transition (FREQ-14).

Visibility is the crux of competitor isolation:
* A **Client** tenant sees its own bids and *all* proposals on them.
* A **Contractor** tenant sees open bids (to compete) and only *its own*
  proposals — never a competitor's.
"""
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.common.enums import TenantType
from apps.common.exceptions import BusinessRuleError, TenantIsolationError, WorkflowError
from apps.common.tenant_context import bypass_tenant_scope

from .constants import BidStatus, ProposalStatus
from .models import Bid, BidProposal, Contract


# --- Visibility -----------------------------------------------------------
def visible_bids_for(user):
    """Return the queryset of bids visible to the user's tenant."""
    if getattr(user, "is_super_admin", False):
        with bypass_tenant_scope():
            return Bid.all_objects.all()

    tenant = user.tenant
    if tenant.tenant_type == TenantType.CLIENT:
        # Clients see the bids they own.
        return Bid.all_objects.filter(tenant_id=tenant.id)
    if tenant.tenant_type == TenantType.CONTRACTOR:
        # Contractors see open bids plus any bid they have engaged with.
        return Bid.all_objects.filter(
            Q(status=BidStatus.OPEN) | Q(proposals__tenant_id=tenant.id)
        ).distinct()
    # Consultants see bids that led to projects they supervise (awarded only).
    return Bid.all_objects.filter(
        status=BidStatus.AWARDED, contract__project__consultant_tenant_id=tenant.id
    ).distinct()


def visible_proposals_for(user):
    """Return proposals visible to the user — enforcing competitor isolation."""
    if getattr(user, "is_super_admin", False):
        with bypass_tenant_scope():
            return BidProposal.all_objects.all()

    tenant = user.tenant
    if tenant.tenant_type == TenantType.CLIENT:
        # Client sees every proposal submitted to bids it owns.
        return BidProposal.all_objects.filter(bid__tenant_id=tenant.id)
    # Contractor sees ONLY its own proposals.
    return BidProposal.all_objects.filter(tenant_id=tenant.id)


# --- Proposal submission --------------------------------------------------
@transaction.atomic
def submit_proposal(*, bid, user, data):
    """Create or update the contractor's proposal for an open bid (UC-14)."""
    if user.tenant.tenant_type != TenantType.CONTRACTOR:
        raise TenantIsolationError(detail="Only contractor tenants may submit proposals.")
    if bid.status != BidStatus.OPEN:
        raise WorkflowError(detail="This bid is not open for proposals.")
    if bid.submission_deadline < timezone.now():
        raise WorkflowError(detail="The submission deadline for this bid has passed.")

    # UC-14 A2: one proposal per contractor — update the existing one if present.
    proposal, _created = BidProposal.all_objects.update_or_create(
        bid=bid,
        tenant_id=user.tenant_id,
        defaults={
            "proposed_price": data["proposed_price"],
            "completion_schedule": data.get("completion_schedule", ""),
            "technical_narrative": data.get("technical_narrative", ""),
            "team_qualifications": data.get("team_qualifications", ""),
            "supporting_doc": data.get("supporting_doc"),
            "submitted_by": user,
            "status": ProposalStatus.SUBMITTED,
        },
    )
    return proposal


# --- Award (bid → active project) -----------------------------------------
@transaction.atomic
def award_bid(*, bid, proposal_id, contract_file=None, contract_value=None,
              consultant_tenant_id=None, signed_date=None, user):
    """Award a bid to the winning proposal and instantiate the active Project.

    This is the system event (contract upload) that converts a Bid into an
    Active Project owned by the Client tenant, with the winning Contractor and
    the appointed Consultant attached as collaborating tenants (FREQ-14).
    """
    from apps.budget.models import BudgetPlan
    from apps.notifications.services import notify
    from apps.projects.models import Project

    if bid.tenant_id != user.tenant_id and not getattr(user, "is_super_admin", False):
        raise TenantIsolationError(detail="You can only award your own bids.")
    if bid.status == BidStatus.AWARDED:
        raise WorkflowError(detail="This bid has already been awarded.")

    proposal = BidProposal.all_objects.filter(pk=proposal_id, bid=bid).first()
    if proposal is None:
        raise BusinessRuleError(detail="The selected proposal does not belong to this bid.")

    value = contract_value if contract_value is not None else proposal.proposed_price

    # 1. Create the active project owned by the client tenant.
    project = Project.objects.create(
        tenant_id=bid.tenant_id,
        name=bid.title,
        description=bid.scope_summary,
        start_date=timezone.now().date(),
        end_date=timezone.now().date(),
        status="planned",
        contractor_tenant_id=proposal.tenant_id,
        consultant_tenant_id=consultant_tenant_id,
        budget_total=value,
    )

    # 2. Seed a budget plan from the contract value (SRS §3.7.2).
    BudgetPlan.objects.create(
        tenant_id=bid.tenant_id, project=project, total_amount=value
    )

    # 3. Record the contract.
    contract = Contract.objects.create(
        tenant_id=bid.tenant_id,
        bid=bid,
        winning_proposal=proposal,
        project=project,
        contract_file=contract_file,
        contract_value=value,
        signed_date=signed_date,
    )

    # 4. Update statuses: bid awarded, winner won, others lost.
    bid.status = BidStatus.AWARDED
    bid.save()
    proposal.status = ProposalStatus.WON
    proposal.save()
    BidProposal.all_objects.filter(bid=bid).exclude(pk=proposal.pk).update(
        status=ProposalStatus.LOST
    )

    # 5. Notify the winning contractor tenant.
    notify(
        tenant_id=proposal.tenant_id,
        title="Bid awarded",
        message=f"Your proposal for '{bid.title}' has been accepted.",
        level="info",
        link=f"/projects/{project.id}",
    )
    return contract
