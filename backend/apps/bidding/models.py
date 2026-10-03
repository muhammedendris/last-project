"""
Bidding & contracting models (FREQ-14).

These are **shared collaboration objects** — the only sanctioned way data
crosses tenant boundaries (SRS FREQ-16):

* ``Bid`` is owned by a Client tenant; open bids are visible to all
  Contractor tenants so they can compete.
* ``BidProposal`` is owned by a Contractor tenant and is **private** — a
  competing Contractor must never see another's proposal. Visibility is
  enforced at the query layer (see ``services.py``), not by the row-level
  tenant filter (which the client bid-owner must legitimately cross).
* ``Contract`` links the winning proposal to a newly-instantiated Project.
"""
from django.conf import settings
from django.db import models

from apps.common.exceptions import WorkflowError
from apps.common.models import TenantAwareModel

from .constants import BID_TRANSITIONS, BidStatus, ProposalStatus


class Bid(TenantAwareModel):
    # ``tenant`` is the owning Client tenant.
    title = models.CharField(max_length=200)
    scope_summary = models.TextField(blank=True)
    evaluation_criteria = models.TextField(blank=True)
    submission_deadline = models.DateTimeField()
    status = models.CharField(max_length=20, choices=BidStatus.choices, default=BidStatus.OPEN)

    # The client's indicative budget for the works, shown to competing
    # contractors so they can price realistically. Nullable because bids posted
    # before this field existed have none.
    estimated_budget = models.DecimalField(
        max_digits=14, decimal_places=2, null=True, blank=True,
        help_text="Indicative budget for the works, in the tenant's currency.",
    )

    boq_file = models.FileField(upload_to="bids/boq/", null=True, blank=True)
    spec_file = models.FileField(upload_to="bids/specs/", null=True, blank=True)
    drawing_file = models.FileField(upload_to="bids/drawings/", null=True, blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="posted_bids",
    )

    class Meta(TenantAwareModel.Meta):
        indexes = [models.Index(fields=["status", "submission_deadline"])]

    def __str__(self):
        return self.title

    def transition_to(self, new_status):
        allowed = BID_TRANSITIONS.get(self.status, set())
        if new_status not in allowed:
            raise WorkflowError(
                detail=f"Cannot change bid status from "
                       f"'{self.get_status_display()}' to '{new_status}'."
            )
        self.status = new_status
        self.save()


class BidProposal(TenantAwareModel):
    # ``tenant`` is the owning Contractor tenant.
    bid = models.ForeignKey(Bid, on_delete=models.CASCADE, related_name="proposals")
    proposed_price = models.DecimalField(max_digits=14, decimal_places=2)
    completion_schedule = models.CharField(max_length=255, blank=True)
    technical_narrative = models.TextField(blank=True)
    team_qualifications = models.TextField(blank=True)
    supporting_doc = models.FileField(upload_to="bids/proposals/", null=True, blank=True)

    status = models.CharField(
        max_length=20, choices=ProposalStatus.choices, default=ProposalStatus.SUBMITTED
    )
    # Evaluation score (0-100) assigned by the client's procurement manager.
    score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="submitted_proposals",
    )

    class Meta(TenantAwareModel.Meta):
        constraints = [
            # One proposal per contractor tenant per bid (UC-14 A2 → update flow).
            models.UniqueConstraint(fields=["bid", "tenant"], name="uniq_proposal_per_contractor"),
        ]

    def __str__(self):
        return f"Proposal {self.pk} for bid {self.bid_id}"


class Contract(TenantAwareModel):
    # Owned by the Client tenant; links the winning proposal to a Project.
    bid = models.OneToOneField(Bid, on_delete=models.CASCADE, related_name="contract")
    winning_proposal = models.ForeignKey(
        BidProposal, on_delete=models.PROTECT, related_name="contracts"
    )
    project = models.OneToOneField(
        "projects.Project", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="contract",
    )
    contract_file = models.FileField(upload_to="contracts/", null=True, blank=True)
    contract_value = models.DecimalField(max_digits=14, decimal_places=2)
    signed_date = models.DateField(null=True, blank=True)

    def __str__(self):
        return f"Contract for bid {self.bid_id}"
