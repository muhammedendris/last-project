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


def require_subscription(user):
    from apps.tenants.services import get_or_create_subscription
    if not user.tenant or not user.tenant.is_active or not get_or_create_subscription(user.tenant).is_active:
        raise BusinessRuleError(detail="An active organisation subscription is required for bidding.")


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
    require_subscription(user)
    bid = Bid.all_objects.select_for_update().get(pk=bid.pk)
    if bid.status != BidStatus.OPEN:
        raise WorkflowError(detail="This bid is not open for proposals.")
    if bid.submission_deadline <= timezone.now():
        raise WorkflowError(detail="The submission deadline for this bid has passed.")

    # UC-14 A2: one proposal per contractor — update the existing one if present.
    previous = BidProposal.all_objects.filter(bid=bid, tenant_id=user.tenant_id).first()
    proposal, _created = BidProposal.all_objects.update_or_create(
        bid=bid,
        tenant_id=user.tenant_id,
        defaults={
            "proposed_price": data["proposed_price"],
            "completion_schedule": data.get("completion_schedule", ""),
            "technical_narrative": data.get("technical_narrative", ""),
            "team_qualifications": data.get("team_qualifications", ""),
            "supporting_doc": data.get("supporting_doc", getattr(previous, "supporting_doc", None)),
            "submitted_by": user,
            "status": ProposalStatus.SUBMITTED,
        },
    )
    return proposal


# --- Award (bid → active project) -----------------------------------------
@transaction.atomic
def award_bid(*, bid, proposal_id, contract_file=None, contract_value=None,
              consultant_tenant_id=None, signed_date=None, user, project_start_date=None, project_end_date=None):
    """Award a bid to the winning proposal and instantiate the active Project.

    This is the system event (contract upload) that converts a Bid into an
    Active Project owned by the Client tenant, with the winning Contractor and
    the appointed Consultant attached as collaborating tenants (FREQ-14).
    """
    from apps.budget.models import BudgetPlan
    from apps.notifications.services import notify
    from apps.projects.models import Project
    from apps.tenants.models import Tenant
    from apps.tenants.services import check_project_quota
    require_subscription(user)
    bid = Bid.all_objects.select_for_update().get(pk=bid.pk)

    if bid.tenant_id != user.tenant_id and not getattr(user, "is_super_admin", False):
        raise TenantIsolationError(detail="You can only award your own bids.")
    if bid.status not in {BidStatus.OPEN, BidStatus.UNDER_EVALUATION}:
        raise WorkflowError(detail="Only an open or evaluated bid may be awarded.")
    if bid.submission_deadline > timezone.now():
        raise WorkflowError(detail="Wait until the submission deadline before selecting a winner.")
    if not contract_file:
        raise BusinessRuleError(detail="Upload the signed contract before activating the project.")
    from apps.common.validators import validate_upload_size
    validate_upload_size(contract_file)
    if consultant_tenant_id is not None and not Tenant.objects.filter(pk=consultant_tenant_id, tenant_type=TenantType.CONSULTANT, is_active=True).exists():
        raise BusinessRuleError(detail="Choose an active consultant organisation.")
    tenant = Tenant.objects.select_for_update().get(pk=bid.tenant_id)
    check_project_quota(tenant)

    proposal = BidProposal.all_objects.filter(pk=proposal_id, bid=bid).first()
    if proposal is None:
        raise BusinessRuleError(detail="The selected proposal does not belong to this bid.")

    value = contract_value if contract_value is not None else proposal.proposed_price
    if value < 0:
        raise BusinessRuleError(detail="Contract value cannot be negative.")
    start = project_start_date or timezone.localdate()
    end = project_end_date or start
    if end < start:
        raise BusinessRuleError(detail="Project end date must be on or after its start date.")
    name = bid.title
    if Project.all_objects.filter(tenant_id=bid.tenant_id, name=name).exists():
        name = f"{name[:180]} (Bid {bid.pk})"

    # 1. Create the active project owned by the client tenant.
    project = Project.objects.create(
        tenant_id=bid.tenant_id,
        name=name,
        description=bid.scope_summary,
        start_date=start,
        end_date=end,
        status="in_progress",
        contractor_tenant_id=proposal.tenant_id,
        consultant_tenant_id=consultant_tenant_id,
        budget_total=value,
    )

    # 2. Seed a budget plan from the contract value (SRS §3.7.2). The contract
    # is signed at award, so the plan is approved and gets a default category
    # that field staff can immediately book expenses against.
    plan = BudgetPlan.objects.create(
        tenant_id=bid.tenant_id, project=project, total_amount=value,
        is_approved=True, approved_at=timezone.now(),
    )
    from apps.budget.services import ensure_default_categories
    ensure_default_categories(plan)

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
    if bid.status == BidStatus.OPEN:
        bid.transition_to(BidStatus.UNDER_EVALUATION)
    bid.transition_to(BidStatus.AWARDED)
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
