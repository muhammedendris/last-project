"""
Payment models.

``PaymentCertificate`` (FREQ-15) is a shared collaboration object spanning three
tenants: the Contractor's Site Engineer raises it, the Consultant verifies it,
and the Client's Finance Controller pays it.

``ConsultantFee`` and ``Disbursement`` extend that picture to the money actually
leaving the Client. The SRS stops at "the Finance Controller records the
disbursement" and says nothing about paying the Consultant at all — both are
deliberate extensions, so that (a) a payment draws down the project budget
instead of being an untracked status flip, and (b) the Consultant can bill for
supervision through the same audited machinery.

For all three, ``tenant`` stores the *originating* tenant and access is governed
by project visibility (see ``services.visible_*_for``), not the single-tenant
row filter.
"""
from django.conf import settings
from django.db import models

from apps.common.exceptions import WorkflowError
from apps.common.models import TenantAwareModel

from .constants import (
    CERTIFICATE_TRANSITIONS,
    CONSULTANT_FEE_TRANSITIONS,
    CertificateStatus,
    ConsultantFeeStatus,
    PayeeKind,
    PaymentMethod,
)



class PaymentCertificate(TenantAwareModel):
    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="payment_certificates"
    )
    contract = models.ForeignKey(
        "bidding.Contract", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="payment_certificates",
    )
    certificate_number = models.CharField(max_length=30, blank=True, db_index=True)

    period_description = models.CharField(max_length=255, blank=True)
    # Claimed work items: list of {description, quantity, unit, rate, amount}.
    work_items = models.JSONField(default=list, blank=True)
    approved_work_items = models.JSONField(default=list, blank=True)
    claimed_amount = models.DecimalField(max_digits=14, decimal_places=2)
    approved_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)

    status = models.CharField(
        max_length=24, choices=CertificateStatus.choices,
        default=CertificateStatus.PENDING_VERIFICATION,
    )

    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="raised_certificates",
    )
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="verified_certificates",
    )
    paid_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="paid_certificates",
    )

    consultant_notes = models.TextField(blank=True)
    finance_notes = models.TextField(blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta(TenantAwareModel.Meta):
        indexes = [models.Index(fields=["project", "status"])]

    def __str__(self):
        return f"{self.certificate_number or 'PC'} ({self.status})"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if not self.certificate_number:
            self.certificate_number = f"PC-{self.pk:05d}"
            super().save(update_fields=["certificate_number"])

    def assert_can_transition(self, new_status):
        allowed = CERTIFICATE_TRANSITIONS.get(self.status, set())
        if new_status not in allowed:
            raise WorkflowError(
                detail=f"Cannot move certificate from "
                       f"'{self.get_status_display()}' to '{new_status}'."
            )


class ConsultantFee(TenantAwareModel):
    """A Consultant's supervision-fee claim against a project it supervises.

    ``tenant`` is the *consultant* tenant that raised the claim, mirroring how
    ``PaymentCertificate.tenant`` is the contractor tenant that raised that.
    The client tenant that pays it is reached through ``project.tenant``.
    """

    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="consultant_fees"
    )
    fee_number = models.CharField(max_length=30, blank=True, db_index=True)

    period_description = models.CharField(max_length=255, blank=True)
    claimed_amount = models.DecimalField(max_digits=14, decimal_places=2)
    approved_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)

    status = models.CharField(
        max_length=24, choices=ConsultantFeeStatus.choices,
        default=ConsultantFeeStatus.PENDING_APPROVAL,
    )

    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="raised_consultant_fees",
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="approved_consultant_fees",
    )
    paid_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="paid_consultant_fees",
    )

    client_notes = models.TextField(blank=True)
    finance_notes = models.TextField(blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta(TenantAwareModel.Meta):
        indexes = [models.Index(fields=["project", "status"])]

    def __str__(self):
        return f"{self.fee_number or 'CF'} ({self.status})"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if not self.fee_number:
            self.fee_number = f"CF-{self.pk:05d}"
            super().save(update_fields=["fee_number"])

    def assert_can_transition(self, new_status):
        allowed = CONSULTANT_FEE_TRANSITIONS.get(self.status, set())
        if new_status not in allowed:
            raise WorkflowError(
                detail=f"Cannot move consultant fee from "
                       f"'{self.get_status_display()}' to '{new_status}'."
            )


class Disbursement(TenantAwareModel):
    """One movement of money out of the Client to a collaborating tenant.

    The settlement ledger behind both payee types. ``tenant`` is the *paying
    client*, which is what makes this row the client's financial record even
    though the claim it settles belongs to another tenant.

    Two invariants are enforced by the schema rather than by service code, so
    they hold against concurrent requests too:

    * ``certificate`` and ``consultant_fee`` are one-to-one, so a claim can be
      settled at most once — a double-pay is an ``IntegrityError``, not a race
      the service has to win;
    * a check constraint requires *exactly one* of them to be set, so a ledger
      row can never be orphaned from the claim that justifies it.
    """

    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="disbursements"
    )
    disbursement_number = models.CharField(max_length=30, blank=True, db_index=True)

    # PROTECT: an organisation that has been paid is part of the financial
    # record and must not vanish from under it.
    payee_tenant = models.ForeignKey(
        "tenants.Tenant", on_delete=models.PROTECT, related_name="received_disbursements"
    )
    payee_kind = models.CharField(max_length=16, choices=PayeeKind.choices)

    amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=8, default=settings.DEFAULT_CURRENCY)

    certificate = models.OneToOneField(
        PaymentCertificate, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="disbursement",
    )
    consultant_fee = models.OneToOneField(
        ConsultantFee, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="disbursement",
    )

    method = models.CharField(
        max_length=20, choices=PaymentMethod.choices, default=PaymentMethod.BANK_TRANSFER
    )
    # Bank transaction id, cheque number, etc. — what reconciles this row
    # against the client's bank statement.
    reference = models.CharField(max_length=120, blank=True)
    notes = models.TextField(blank=True)

    # The budget posting this disbursement created, so the ledger and
    # planned-vs-actual can never drift apart.
    expense = models.ForeignKey(
        "budget.Expense", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="disbursements",
    )

    paid_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="executed_disbursements",
    )
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta(TenantAwareModel.Meta):
        indexes = [
            models.Index(fields=["tenant", "project"]),
            models.Index(fields=["payee_tenant", "-created_at"]),
        ]
        constraints = [
            models.CheckConstraint(
                check=(
                    models.Q(certificate__isnull=False, consultant_fee__isnull=True)
                    | models.Q(certificate__isnull=True, consultant_fee__isnull=False)
                ),
                name="disbursement_settles_exactly_one_claim",
            ),
        ]

    def __str__(self):
        return f"{self.disbursement_number or 'DSB'} {self.amount} → {self.payee_tenant_id}"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if not self.disbursement_number:
            self.disbursement_number = f"DSB-{self.pk:05d}"
            super().save(update_fields=["disbursement_number"])

