"""Payment-certificate states and transition map (SRS FREQ-15, UC-15)."""
from django.db import models


class CertificateStatus(models.TextChoices):
    PENDING_VERIFICATION = "pending_verification", "Pending Verification"
    REVISION_REQUIRED = "revision_required", "Revision Required"
    PENDING_PAYMENT = "pending_payment", "Pending Payment"
    PAID = "paid", "Paid"


# Sequential approval: SiteEngineer → Consultant → Client Finance.
CERTIFICATE_TRANSITIONS = {
    CertificateStatus.PENDING_VERIFICATION: {
        CertificateStatus.PENDING_PAYMENT,      # consultant approves
        CertificateStatus.REVISION_REQUIRED,    # consultant rejects
    },
    CertificateStatus.REVISION_REQUIRED: {
        CertificateStatus.PENDING_VERIFICATION  # site engineer resubmits
    },
    CertificateStatus.PENDING_PAYMENT: {
        CertificateStatus.PAID                   # finance records payment
    },
    CertificateStatus.PAID: set(),
}


class ConsultantFeeStatus(models.TextChoices):
    PENDING_APPROVAL = "pending_approval", "Pending Approval"
    REVISION_REQUIRED = "revision_required", "Revision Required"
    APPROVED = "approved", "Approved"
    PAID = "paid", "Paid"


# The consultant's supervision fee runs a two-party chain — Consultant claims,
# Client approves, Client Finance pays — rather than the certificate's
# three-party one. There is no independent verifier step because the claimant
# *is* the verifier on every other document in the system; the control that
# replaces it is that the approving and paying roles both sit inside the client
# tenant, so the consultant never signs off their own money.
CONSULTANT_FEE_TRANSITIONS = {
    ConsultantFeeStatus.PENDING_APPROVAL: {
        ConsultantFeeStatus.APPROVED,            # client approves
        ConsultantFeeStatus.REVISION_REQUIRED,   # client rejects
    },
    ConsultantFeeStatus.REVISION_REQUIRED: {
        ConsultantFeeStatus.PENDING_APPROVAL     # consultant resubmits
    },
    ConsultantFeeStatus.APPROVED: {
        ConsultantFeeStatus.PAID                 # finance disburses
    },
    ConsultantFeeStatus.PAID: set(),
}


class PayeeKind(models.TextChoices):
    """Which collaborating tenant a disbursement paid."""

    CONTRACTOR = "contractor", "Contractor"
    CONSULTANT = "consultant", "Consultant"


class PaymentMethod(models.TextChoices):
    """How the money actually left the client.

    The platform *records* settlement rather than executing it: these are the
    instruments an Ethiopian client realistically uses, and the paired
    ``reference`` on the Disbursement is what reconciles the row against a bank
    statement. (Subscription billing is a different thing entirely — that is a
    live Chapa charge, handled in ``apps/tenants/billing.py``.)
    """

    BANK_TRANSFER = "bank_transfer", "Bank Transfer"
    CHEQUE = "cheque", "Cheque"
    CASH = "cash", "Cash"
    MOBILE_MONEY = "mobile_money", "Mobile Money"


