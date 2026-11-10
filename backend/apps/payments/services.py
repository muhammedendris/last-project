"""
Payment services.

Two chains live here, sharing one money-out path:

* the **payment certificate** (FREQ-15, UC-15) — Site Engineer raises,
  Consultant verifies, Client Finance pays;
* the **consultant fee** — Consultant claims, Client approves, Client Finance
  pays. The SRS has no such concept (it casts the Consultant purely as a
  verifier); this is a deliberate extension so the supervising party can bill
  through the same audited, tenant-isolated machinery.

Both end in :func:`_settle`, which is the only code path that moves money: it
guards the project budget, posts a real ``Expense`` and writes a
``Disbursement`` ledger row. Before it existed, "record the payment" was a bare
status flip and the budget never saw a birr of it.
"""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.audit.services import record_audit
from apps.common.enums import Role
from apps.common.exceptions import BusinessRuleError, BudgetConfirmationRequired, TenantIsolationError
from apps.common.tenant_context import bypass_tenant_scope
from apps.notifications.services import notify
from apps.projects.services import assert_project_visible, visible_projects_for

from .constants import CertificateStatus, ConsultantFeeStatus, PayeeKind, PaymentMethod
from .models import ConsultantFee, Disbursement, PaymentCertificate


def visible_certificates_for(user):
    """Certificates for any project visible to the user (3-tenant shared view)."""
    if getattr(user, "is_super_admin", False):
        with bypass_tenant_scope():
            return PaymentCertificate.all_objects.all()
    project_ids = visible_projects_for(user).values_list("id", flat=True)
    return PaymentCertificate.all_objects.filter(project_id__in=project_ids)


def visible_consultant_fees_for(user):
    """Consultant fees for any project visible to the user.

    Same project-scoped rule as certificates: the claiming consultant, the
    paying client and the project's contractor all see the row. A contractor
    seeing what the consultant bills is intentional — it is the same shared
    project record, and the SRS's shared-certificate view already works that way.
    """
    if getattr(user, "is_super_admin", False):
        with bypass_tenant_scope():
            return ConsultantFee.all_objects.all()
    project_ids = visible_projects_for(user).values_list("id", flat=True)
    return ConsultantFee.all_objects.filter(project_id__in=project_ids)


def visible_disbursements_for(user):
    """Settlement ledger rows for any project visible to the user."""
    if getattr(user, "is_super_admin", False):
        with bypass_tenant_scope():
            return Disbursement.all_objects.all()
    project_ids = visible_projects_for(user).values_list("id", flat=True)
    return Disbursement.all_objects.filter(project_id__in=project_ids)


def _require_role(user, role, message):
    if user.role != role and not getattr(user, "is_super_admin", False):
        raise TenantIsolationError(detail=message)


def _require_project_owner(user, project, message):
    """Assert the acting user's tenant is the Client that owns the project.

    Role checks alone are not enough on these actions. ``visible_*_for()``
    deliberately admits all three collaborating tenants, so a client_admin at
    *another* client tenant could resolve the row; only the owner may approve or
    release money against it.
    """
    if getattr(user, "is_super_admin", False):
        return
    if project.tenant_id != user.tenant_id:
        raise TenantIsolationError(detail=message)


def measured_items(items):
    if not items:
        raise BusinessRuleError(detail="Include the measured work items for this certificate.")
    result = []
    try:
        for item in items:
            quantity, rate = Decimal(str(item["quantity"])), Decimal(str(item["rate"]))
            if not quantity.is_finite() or not rate.is_finite() or quantity <= 0 or rate < 0:
                raise ValueError()
            amount = (quantity * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            if not str(item.get("description", "")).strip() or not str(item.get("unit", "")).strip():
                raise ValueError()
            result.append({"description": item["description"], "unit": item["unit"],
                           "quantity": str(quantity), "rate": str(rate), "amount": str(amount)})
    except (KeyError, InvalidOperation, ValueError, TypeError):
        raise BusinessRuleError(detail="Each measured item needs a description, unit, positive quantity and non-negative rate.")
    return result, sum((Decimal(item["amount"]) for item in result), Decimal("0.00"))



@transaction.atomic
def raise_certificate(*, project, user, claimed_amount, period_description="", work_items=None):
    """Site Engineer raises a payment request against measured work (UC-15)."""
    _require_role(user, Role.SITE_ENGINEER,
                  "Only a Site Engineer may raise a payment certificate.")
    assert_project_visible(user, project)

    if project.status != "in_progress":
        raise BusinessRuleError(detail="Payment certificates can only be raised for active projects.")
    if project.contractor_tenant_id != user.tenant_id or not project.consultant_tenant_id:
        raise TenantIsolationError(detail="Only the appointed contractor may claim, and a consultant must be assigned.")
    work_items, total = measured_items(work_items)

    claimed_amount = Decimal(str(claimed_amount))
    if claimed_amount <= 0:
        raise BusinessRuleError(detail="Claimed amount must be greater than zero.")
    if claimed_amount != total:
        raise BusinessRuleError(detail="The claimed amount must equal the total of the measured work items.")

    certificate = PaymentCertificate.objects.create(
        tenant_id=user.tenant_id,
        project=project,
        contract=getattr(project, "contract", None),
        period_description=period_description,
        work_items=work_items or [],
        claimed_amount=claimed_amount,
        status=CertificateStatus.PENDING_VERIFICATION,
        requested_by=user,
    )
    record_audit(request=None, actor=user, tenant_id=user.tenant_id, action="submit",
                 entity="PaymentCertificate", entity_id=certificate.pk,
                 details={"claimed_amount": str(claimed_amount)})

    # Notify the consultant tenant that a certificate awaits verification.
    if project.consultant_tenant_id:
        notify(tenant_id=project.consultant_tenant_id, title="Certificate to verify",
               message=f"A payment certificate for '{project.name}' awaits your verification.",
               level="info", link=f"/payments/{certificate.pk}")
    return certificate


@transaction.atomic
def verify_certificate(*, certificate, user, approve, notes="", approved_amount=None, approved_quantities=None):
    """Consultant verifies: approve (→ Pending Payment) or reject (→ Revision)."""
    _require_role(user, Role.CONSULTANT,
                  "Only the assigned Consultant may verify a payment certificate.")
    certificate = PaymentCertificate.all_objects.select_for_update().get(pk=certificate.pk)
    assert_project_visible(user, certificate.project)
    if certificate.project.consultant_tenant_id != user.tenant_id:
        raise TenantIsolationError(detail="Only the appointed consultant may verify this certificate.")
    if not approve and not notes.strip():
        raise BusinessRuleError(detail="Explain why the certificate needs revision.")

    target = (CertificateStatus.PENDING_PAYMENT if approve
              else CertificateStatus.REVISION_REQUIRED)
    certificate.assert_can_transition(target)

    certificate.consultant_notes = notes
    certificate.verified_by = user
    certificate.verified_at = timezone.now()

    if approve:
        if approved_quantities is not None:
            if len(approved_quantities) != len(certificate.work_items) or not certificate.work_items:
                raise BusinessRuleError(detail="Provide one approved quantity for every claimed item.")
            approved_items = []
            for item, quantity in zip(certificate.work_items, approved_quantities):
                quantity = Decimal(str(quantity))
                if quantity < 0 or quantity > Decimal(item["quantity"]):
                    raise BusinessRuleError(detail="Approved quantities cannot exceed the measured quantities.")
                amount = (quantity * Decimal(item["rate"])).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                approved_items.append({**item, "quantity": str(quantity), "amount": str(amount)})
            calculated = sum((Decimal(item["amount"]) for item in approved_items), Decimal("0.00"))
            if approved_amount is not None and Decimal(str(approved_amount)) != calculated:
                raise BusinessRuleError(detail="The approved amount must equal the approved work total.")
            approved_amount = calculated
            certificate.approved_work_items = approved_items
        elif certificate.work_items:
            if approved_amount is not None and Decimal(str(approved_amount)) != certificate.claimed_amount:
                raise BusinessRuleError(detail="Reduce the approved work quantities to partially approve this certificate.")
            certificate.approved_work_items = certificate.work_items
        if approved_amount is not None and Decimal(str(approved_amount)) < certificate.claimed_amount and not notes.strip():
            raise BusinessRuleError(detail="Explain the reduction when partially approving a certificate.")
        # UC-15 A2: partial approval reduces the approved amount with justification.
        if approved_amount is not None:
            approved_amount = Decimal(str(approved_amount))
            if approved_amount <= 0 or approved_amount > certificate.claimed_amount:
                raise BusinessRuleError(
                    detail="Approved amount must be between 0 and the claimed amount."
                )
            certificate.approved_amount = approved_amount
        else:
            certificate.approved_amount = certificate.claimed_amount
        certificate.status = CertificateStatus.PENDING_PAYMENT
        action = "approve"
        # Notify client finance that a verified certificate awaits payment.
        notify(tenant_id=certificate.project.tenant_id, title="Certificate to pay",
               message=f"A verified payment certificate for "
                       f"'{certificate.project.name}' awaits payment.",
               level="info", link=f"/payments/{certificate.pk}")
    else:
        certificate.status = CertificateStatus.REVISION_REQUIRED
        action = "reject"
        # Notify the contractor (raiser) that revision is needed.
        notify(tenant_id=certificate.tenant_id, title="Certificate returned for revision",
               message=f"Your payment certificate for "
                       f"'{certificate.project.name}' needs revision.",
               level="warning", link=f"/payments/{certificate.pk}")

    certificate.save()
    record_audit(request=None, actor=user, tenant_id=user.tenant_id, action=action,
                 entity="PaymentCertificate", entity_id=certificate.pk,
                 details={"notes": notes, "approved_amount": str(certificate.approved_amount),
                          "approved_work_items": certificate.approved_work_items})
    return certificate


@transaction.atomic
def resubmit_certificate(*, certificate, user, claimed_amount=None, work_items=None,
                         period_description=None):
    """Site Engineer resubmits a revised certificate (Revision → Verification)."""
    _require_role(user, Role.SITE_ENGINEER,
                  "Only a Site Engineer may resubmit a payment certificate.")
    certificate = PaymentCertificate.all_objects.select_for_update().get(pk=certificate.pk)
    assert_project_visible(user, certificate.project)
    if certificate.tenant_id != user.tenant_id or certificate.project.contractor_tenant_id != user.tenant_id:
        raise TenantIsolationError(detail="You may only resubmit your organisation's certificate.")
    certificate.assert_can_transition(CertificateStatus.PENDING_VERIFICATION)

    if claimed_amount is not None:
        certificate.claimed_amount = Decimal(str(claimed_amount))
    if work_items is not None:
        certificate.work_items = work_items
    if period_description is not None:
        certificate.period_description = period_description
    items, total = measured_items(certificate.work_items)
    if certificate.claimed_amount <= 0 or certificate.claimed_amount != total:
        raise BusinessRuleError(detail="The revised claimed amount must match the measured work total.")
    certificate.work_items = items
    certificate.approved_amount = None
    certificate.approved_work_items = []
    certificate.verified_by = None
    certificate.verified_at = None
    certificate.consultant_notes = ""
    certificate.status = CertificateStatus.PENDING_VERIFICATION
    certificate.save()

    record_audit(request=None, actor=user, tenant_id=user.tenant_id, action="submit",
                 entity="PaymentCertificate", entity_id=certificate.pk,
                 details={"resubmitted": True, "claimed_amount": str(certificate.claimed_amount), "work_items": items})
    if certificate.project.consultant_tenant_id:
        notify(tenant_id=certificate.project.consultant_tenant_id,
               title="Revised certificate to verify",
               message=f"A revised certificate for '{certificate.project.name}' "
                       f"awaits verification.",
               level="info", link=f"/payments/{certificate.pk}")
    return certificate


# --- The money-out path ---------------------------------------------------
def _settle(*, project, payee_tenant_id, payee_kind, amount, user, method,
            reference="", notes="", certificate=None, consultant_fee=None, force=False):
    """Move money out of the Client: guard the budget, post it, ledger it.

    The single place a payment becomes real. Callers have already run their own
    role and state-machine checks; this adds the financial ones.

    The budget guard is at **plan** level (``BudgetPlan.total_remaining``), not
    category level. A disbursement is a draw against the project's whole purse,
    and the alternative — auto-creating a "Contractor payments" category — would
    start at zero planned and reject every payment until someone hand-budgeted
    it. Per-payee breakdown is better served by querying this ledger on
    ``payee_kind`` than by a budget category.

    ``force=True`` records an over-budget payment anyway; ``record_expense``
    then raises the over-budget alert (UC-03 A1).
    """
    from apps.budget.services import record_expense

    amount = Decimal(str(amount))
    if amount <= 0:
        raise BusinessRuleError(detail="Payment amount must be greater than zero.")

    from apps.budget.models import BudgetPlan
    plan = BudgetPlan.objects.select_for_update().filter(project=project).first()
    if plan is not None and not force:
        remaining = plan.total_remaining
        if amount > remaining:
            raise BudgetConfirmationRequired(
                detail=(
                    f"This payment ({amount}) exceeds the remaining budget for "
                    f"'{project.name}' ({remaining}). Confirm to record it anyway."
                )
            )

    claim_ref = getattr(certificate, "certificate_number", None) or \
        getattr(consultant_fee, "fee_number", "")
    label = "Payment certificate" if certificate is not None else "Consultant fee"

    # Reuse the budget service so the expense is validated, alerted and audited
    # exactly like any other spend. force=True here: the plan-level decision has
    # already been made above, and passing no category means record_expense does
    # no second check of its own.
    expense = record_expense(
        project=project,
        amount=amount,
        expense_date=timezone.now().date(),
        description=f"{label} {claim_ref}".strip(),
        category=None,
        user=user,
        force=True,
    )

    disbursement = Disbursement.objects.create(
        tenant_id=project.tenant_id,          # the paying client owns this row
        project=project,
        payee_tenant_id=payee_tenant_id,
        payee_kind=payee_kind,
        amount=amount,
        currency=getattr(plan, "currency", None) or settings.DEFAULT_CURRENCY,
        certificate=certificate,
        consultant_fee=consultant_fee,
        method=method,
        reference=reference,
        notes=notes,
        expense=expense,
        paid_by=user,
        paid_at=timezone.now(),
    )

    record_audit(request=None, actor=user, tenant_id=project.tenant_id,
                 action="transition", entity="Disbursement", entity_id=disbursement.pk,
                 details={"amount": str(amount), "payee_kind": payee_kind,
                          "method": method, "reference": reference,
                          "claim": claim_ref})
    notify(tenant_id=payee_tenant_id, title="Payment disbursed",
           message=f"{disbursement.disbursement_number}: {amount} paid for "
                   f"'{project.name}' ({label} {claim_ref}).",
           level="info", link=f"/payments/{certificate.pk}" if certificate is not None else "/payments")
    return disbursement


@transaction.atomic
def record_payment(*, certificate, user, notes="", method=PaymentMethod.BANK_TRANSFER,
                   reference="", force=False):
    """Client Finance Controller disburses against a verified certificate.

    UC-15 step 3. Advances the certificate to Paid (terminal) *and* settles it —
    posting the approved amount against the project budget and writing the
    ledger row. The two happen in one transaction, so a rejected budget guard
    leaves no certificate marked paid.
    """
    _require_role(user, Role.FINANCE_CONTROLLER,
                  "Only the Client Finance Controller may record a payment.")
    certificate = PaymentCertificate.all_objects.select_for_update().get(pk=certificate.pk)
    assert_project_visible(user, certificate.project)
    _require_project_owner(user, certificate.project,
                           "Only the Client that owns this project may pay against it.")
    certificate.assert_can_transition(CertificateStatus.PAID)

    if not certificate.project.contractor_tenant_id:
        raise BusinessRuleError(
            detail="This project has no contractor tenant to pay."
        )

    certificate.status = CertificateStatus.PAID
    certificate.finance_notes = notes
    certificate.paid_by = user
    certificate.paid_at = timezone.now()
    certificate.save()

    _settle(
        project=certificate.project,
        payee_tenant_id=certificate.project.contractor_tenant_id,
        payee_kind=PayeeKind.CONTRACTOR,
        # The verified figure is what gets paid, never the raw claim.
        amount=certificate.approved_amount or certificate.claimed_amount,
        user=user, method=method, reference=reference, notes=notes,
        certificate=certificate, force=force,
    )

    record_audit(request=None, actor=user, tenant_id=user.tenant_id, action="transition",
                 entity="PaymentCertificate", entity_id=certificate.pk,
                 details={"status": "paid", "notes": notes})
    # Notify the contractor that payment has been made.
    notify(tenant_id=certificate.tenant_id, title="Payment recorded",
           message=f"Payment for certificate {certificate.certificate_number} has been recorded.",
           level="info", link=f"/payments/{certificate.pk}")
    return certificate


# --- Consultant fee chain -------------------------------------------------
# Consultant claims → Client approves → Client Finance pays. Mirrors the
# certificate chain's shape so the two read the same way, but with a two-party
# approval: see CONSULTANT_FEE_TRANSITIONS for why there is no verifier step.
@transaction.atomic
def raise_consultant_fee(*, project, user, claimed_amount, period_description=""):
    """The supervising Consultant claims its fee for a period."""
    _require_role(user, Role.CONSULTANT,
                  "Only a Consultant may raise a consultant fee.")
    assert_project_visible(user, project)
    # A consultant may only bill the project it was actually appointed to —
    # visibility alone would also admit a consultant on a different project.
    if project.consultant_tenant_id != user.tenant_id and not getattr(
        user, "is_super_admin", False
    ):
        raise TenantIsolationError(
            detail="You are not the appointed consultant on this project."
        )

    claimed_amount = Decimal(str(claimed_amount))
    if claimed_amount <= 0:
        raise BusinessRuleError(detail="Claimed amount must be greater than zero.")

    fee = ConsultantFee.objects.create(
        tenant_id=user.tenant_id,
        project=project,
        period_description=period_description,
        claimed_amount=claimed_amount,
        status=ConsultantFeeStatus.PENDING_APPROVAL,
        requested_by=user,
    )
    record_audit(request=None, actor=user, tenant_id=user.tenant_id, action="submit",
                 entity="ConsultantFee", entity_id=fee.pk,
                 details={"claimed_amount": str(claimed_amount)})
    notify(tenant_id=project.tenant_id, title="Consultant fee to approve",
           message=f"A consultant fee claim for '{project.name}' awaits your approval.",
           level="info", link=f"/payments/fees/{fee.pk}")
    return fee


@transaction.atomic
def review_consultant_fee(*, fee, user, approve, notes="", approved_amount=None):
    """The Client approves (optionally reducing) or rejects the fee claim.

    Restricted to the owning Client's admin or finance roles — the consultant
    can never sign off its own money, which is the control that replaces the
    certificate chain's independent verifier.
    """
    if user.role not in {Role.CLIENT_ADMIN, Role.FINANCE_CONTROLLER} and not getattr(
        user, "is_super_admin", False
    ):
        raise TenantIsolationError(
            detail="Only the Client Admin or Finance Controller may review a consultant fee."
        )
    assert_project_visible(user, fee.project)
    _require_project_owner(user, fee.project,
                           "Only the Client that owns this project may review this fee.")

    target = (ConsultantFeeStatus.APPROVED if approve
              else ConsultantFeeStatus.REVISION_REQUIRED)
    fee.assert_can_transition(target)

    fee.client_notes = notes
    fee.approved_by = user
    fee.approved_at = timezone.now()

    if approve:
        if approved_amount is not None:
            approved_amount = Decimal(str(approved_amount))
            if approved_amount <= 0 or approved_amount > fee.claimed_amount:
                raise BusinessRuleError(
                    detail="Approved amount must be between 0 and the claimed amount."
                )
            fee.approved_amount = approved_amount
        else:
            fee.approved_amount = fee.claimed_amount
        fee.status = ConsultantFeeStatus.APPROVED
        action = "approve"
        notify(tenant_id=fee.tenant_id, title="Consultant fee approved",
               message=f"Your fee claim {fee.fee_number} for '{fee.project.name}' "
                       f"was approved and awaits payment.",
               level="info", link=f"/payments/fees/{fee.pk}")
    else:
        fee.status = ConsultantFeeStatus.REVISION_REQUIRED
        action = "reject"
        notify(tenant_id=fee.tenant_id, title="Consultant fee returned",
               message=f"Your fee claim {fee.fee_number} for '{fee.project.name}' "
                       f"needs revision.",
               level="warning", link=f"/payments/fees/{fee.pk}")

    fee.save()
    record_audit(request=None, actor=user, tenant_id=user.tenant_id, action=action,
                 entity="ConsultantFee", entity_id=fee.pk,
                 details={"notes": notes, "approved_amount": str(fee.approved_amount)})
    return fee


@transaction.atomic
def resubmit_consultant_fee(*, fee, user, claimed_amount=None, period_description=None):
    """The Consultant resubmits a revised claim (Revision → Pending Approval)."""
    _require_role(user, Role.CONSULTANT,
                  "Only a Consultant may resubmit a consultant fee.")
    assert_project_visible(user, fee.project)
    if fee.tenant_id != user.tenant_id and not getattr(user, "is_super_admin", False):
        raise TenantIsolationError(detail="You may only resubmit your own fee claim.")
    fee.assert_can_transition(ConsultantFeeStatus.PENDING_APPROVAL)

    if claimed_amount is not None:
        claimed_amount = Decimal(str(claimed_amount))
        if claimed_amount <= 0:
            raise BusinessRuleError(detail="Claimed amount must be greater than zero.")
        fee.claimed_amount = claimed_amount
    if period_description is not None:
        fee.period_description = period_description
    fee.status = ConsultantFeeStatus.PENDING_APPROVAL
    fee.save()

    record_audit(request=None, actor=user, tenant_id=user.tenant_id, action="submit",
                 entity="ConsultantFee", entity_id=fee.pk, details={"resubmitted": True})
    notify(tenant_id=fee.project.tenant_id, title="Revised consultant fee to approve",
           message=f"A revised fee claim for '{fee.project.name}' awaits your approval.",
           level="info", link=f"/payments/fees/{fee.pk}")
    return fee


@transaction.atomic
def pay_consultant_fee(*, fee, user, notes="", method=PaymentMethod.BANK_TRANSFER,
                       reference="", force=False):
    """Client Finance Controller disburses an approved consultant fee."""
    _require_role(user, Role.FINANCE_CONTROLLER,
                  "Only the Client Finance Controller may pay a consultant fee.")
    assert_project_visible(user, fee.project)
    _require_project_owner(user, fee.project,
                           "Only the Client that owns this project may pay this fee.")
    fee.assert_can_transition(ConsultantFeeStatus.PAID)

    fee.status = ConsultantFeeStatus.PAID
    fee.finance_notes = notes
    fee.paid_by = user
    fee.paid_at = timezone.now()
    fee.save()

    _settle(
        project=fee.project,
        payee_tenant_id=fee.tenant_id,        # the claiming consultant tenant
        payee_kind=PayeeKind.CONSULTANT,
        amount=fee.approved_amount or fee.claimed_amount,
        user=user, method=method, reference=reference, notes=notes,
        consultant_fee=fee, force=force,
    )

    record_audit(request=None, actor=user, tenant_id=user.tenant_id, action="transition",
                 entity="ConsultantFee", entity_id=fee.pk,
                 details={"status": "paid", "notes": notes})
    return fee

