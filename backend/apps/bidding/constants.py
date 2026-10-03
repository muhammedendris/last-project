"""Bidding status enumerations and transition maps (SRS §3.7.2, FREQ-14)."""
from django.db import models


class BidStatus(models.TextChoices):
    OPEN = "open", "Open"
    UNDER_EVALUATION = "under_evaluation", "Under Evaluation"
    AWARDED = "awarded", "Awarded"
    CANCELLED = "cancelled", "Cancelled"


# Open → Under Evaluation → Awarded; cancellable while open or evaluating.
BID_TRANSITIONS = {
    BidStatus.OPEN: {BidStatus.UNDER_EVALUATION, BidStatus.CANCELLED},
    BidStatus.UNDER_EVALUATION: {BidStatus.AWARDED, BidStatus.CANCELLED, BidStatus.OPEN},
    BidStatus.AWARDED: set(),
    BidStatus.CANCELLED: set(),
}


class ProposalStatus(models.TextChoices):
    SUBMITTED = "submitted", "Submitted"
    SHORTLISTED = "shortlisted", "Shortlisted"
    WON = "won", "Won"
    LOST = "lost", "Lost"
    WITHDRAWN = "withdrawn", "Withdrawn"
