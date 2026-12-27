"""
Budget business services — expense recording with budget validation and
threshold alerting (FREQ-6, UC-03).
"""
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.common.enums import Role
from apps.common.exceptions import BusinessRuleError, BudgetConfirmationRequired, TenantIsolationError
from apps.common.tenant_context import bypass_tenant_scope
from apps.projects.services import assert_project_visible, visible_projects_for

from .constants import ExpenseStatus
from .models import BudgetCategory, BudgetPlan, Expense

DEFAULT_CATEGORY_NAME = "General"


def ensure_default_categories(plan):
    """Give a plan at least one spendable category.

    A budget plan created from a project/contract value starts with no
    categories, which leaves field staff (the Site Engineer) unable to pick a
    category when recording an expense. Seed a single "General" category that
    holds the whole plan amount so every approved plan is immediately usable.
    """
    if BudgetCategory.all_objects.filter(plan=plan).exists():
        return
    BudgetCategory.all_objects.create(
        tenant_id=plan.tenant_id,
        plan=plan,
        name=DEFAULT_CATEGORY_NAME,
        planned_amount=plan.total_amount,
    )


def visible_plans_for(user):
    """Budget plans for any project visible to the user (shared project view)."""
    if getattr(user, "is_super_admin", False):
        with bypass_tenant_scope():
            return BudgetPlan.all_objects.all()
    project_ids = visible_projects_for(user).values_list("id", flat=True)
    return BudgetPlan.all_objects.filter(project_id__in=project_ids)


def visible_categories_for(user):
    """Budget categories for any project visible to the user."""
    if getattr(user, "is_super_admin", False):
        with bypass_tenant_scope():
            return BudgetCategory.all_objects.all()
    project_ids = visible_projects_for(user).values_list("id", flat=True)
    return BudgetCategory.all_objects.filter(plan__project_id__in=project_ids)


def visible_expenses_for(user):
    """Expenses recorded on any project visible to the user.

    A project's spend is part of the shared project record: the client owns
    the budget, the contractor's site engineer records field costs and the
    consultant supervises both, so all three tenants see the same ledger.
    """
    if getattr(user, "is_super_admin", False):
        with bypass_tenant_scope():
            return Expense.all_objects.all()
    project_ids = visible_projects_for(user).values_list("id", flat=True)
    return Expense.all_objects.filter(project_id__in=project_ids)


@transaction.atomic
def record_expense(*, project, amount, expense_date, description="", category=None,
                   receipt=None, user, force=False, instance=None):
    """Record an expense, validating it against the remaining category budget.

    UC-03 basic flow + A1: if the expense would exceed the category's
    remaining budget, it is rejected unless ``force=True`` (an explicit
    confirmation/escalation), in which case it is recorded and an over-budget
    alert is raised.
    """
    amount = Decimal(str(amount))
    if amount <= 0:
        raise BusinessRuleError(detail="Expense amount must be greater than zero.")
    assert_project_visible(user, project)
    if category and (category.tenant_id != project.tenant_id or category.plan.project_id != project.pk):
        raise TenantIsolationError(detail="The category must belong to this project's budget.")
    plan = BudgetPlan.all_objects.select_for_update().filter(project=project).first()
    if plan is None or not plan.is_approved:
        raise BusinessRuleError(detail="Approve this project's budget plan before recording expenses.")
    ensure_default_categories(plan)

    previous = instance.amount if instance else Decimal("0")
    total_over = bool(plan and amount > plan.total_remaining + previous)

    over_budget = False
    if category is not None:
        category = BudgetCategory.all_objects.select_for_update().get(pk=category.pk)
        remaining = category.remaining + (previous if instance and instance.category_id == category.pk else 0)
        if amount > remaining and not force:
            raise BudgetConfirmationRequired(
                detail=(
                    f"This expense ({amount}) exceeds the remaining budget for "
                    f"'{category.name}' ({remaining}). Confirm to record it anyway."
                )
            )
        over_budget = amount > remaining

    if total_over and not force:
        raise BudgetConfirmationRequired(detail="This expense exceeds the remaining project budget. Confirm to record it anyway.")

    values = dict(
        # Financial records belong to the tenant that owns the project, even
        # when a collaborating tenant's site engineer records them.
        tenant_id=project.tenant_id,
        project=project,
        category=category,
        amount=amount,
        expense_date=expense_date,
        description=description,
        receipt=receipt,
        recorded_by=user,
    )
    # Expenses raised by a collaborating tenant (e.g. the contractor's site
    # engineer) on a project with a supervising consultant await review; the
    # owner's own entries are trusted immediately.
    needs_review = bool(project.consultant_tenant_id and user.tenant_id != project.tenant_id)
    if instance is None:
        expense = Expense.all_objects.create(
            status=ExpenseStatus.PENDING if needs_review else ExpenseStatus.APPROVED,
            **values,
        )
        _notify_consultant(project=project, expense=expense, user=user)
    else:
        for key, value in values.items():
            if key != "recorded_by":
                setattr(instance, key, value)
        if needs_review:
            instance.status = ExpenseStatus.PENDING
            instance.reviewed_by = None
            instance.reviewed_at = None
            instance.review_notes = ""
        instance.save()
        expense = instance
        if needs_review:
            _notify_consultant(project=project, expense=expense, user=user, title="Expense resubmitted")

    _maybe_alert(project=project, category=category, over_budget=over_budget or total_over, user=user)
    return expense


@transaction.atomic
def review_expense(*, expense, user, approve, notes=""):
    """Consultant approves or rejects a pending expense from a collaborator."""
    if user.role != Role.CONSULTANT and not getattr(user, "is_super_admin", False):
        raise TenantIsolationError(detail="Only the assigned consultant may review expenses.")
    expense = Expense.all_objects.select_for_update().get(pk=expense.pk)
    project = expense.project
    assert_project_visible(user, project)
    if not getattr(user, "is_super_admin", False) and project.consultant_tenant_id != user.tenant_id:
        raise TenantIsolationError(detail="Only the appointed consultant may review this expense.")
    if expense.status != ExpenseStatus.PENDING:
        raise BusinessRuleError(detail="This expense has already been reviewed.")
    notes = (notes or "").strip()
    if not approve and not notes:
        raise BusinessRuleError(detail="Explain why the expense is rejected.")

    expense.status = ExpenseStatus.APPROVED if approve else ExpenseStatus.REJECTED
    expense.reviewed_by = user
    expense.reviewed_at = timezone.now()
    expense.review_notes = notes
    expense.save()

    from apps.notifications.services import notify
    recipient_tenant_id = expense.recorded_by.tenant_id if expense.recorded_by_id else project.tenant_id
    if approve:
        notify(tenant_id=recipient_tenant_id, title="Expense approved",
               message=f"Your expense of {expense.amount} on '{project.name}' was approved by the consultant.",
               level="info", link=f"/expenses?project={project.id}")
    else:
        notify(tenant_id=recipient_tenant_id, title="Expense rejected",
               message=f"Your expense of {expense.amount} on '{project.name}' was rejected: {notes}",
               level="warning", link=f"/expenses?project={project.id}")
    return expense


def _notify_consultant(*, project, expense, user, title="Expense recorded"):
    """Tell the supervising consultant about an expense from the field team."""
    # Only collaborating tenants' field staff (e.g. the contractor's site
    # engineer) raise this alert; the owner's own entries and settlement
    # postings stay in the owner's feed.
    if (not project.consultant_tenant_id
            or user.tenant_id in {project.consultant_tenant_id, project.tenant_id}):
        return
    from apps.notifications.services import notify

    recorded_by = getattr(user, "full_name", "") or "A project member"
    verb = "recorded" if title == "Expense recorded" else "updated"
    notify(
        tenant_id=project.consultant_tenant_id,
        title=title,
        message=(
            f"{recorded_by} {verb} an expense of {expense.amount} on "
            f"'{project.name}'."
        ),
        level="info",
        link=f"/expenses?project={project.id}",
    )


def _maybe_alert(*, project, category, over_budget, user):
    """Emit an in-app notification when spend crosses the alert threshold."""
    from apps.notifications.services import notify

    plan = BudgetPlan.all_objects.filter(project=project).first()
    if plan is None:
        return

    if over_budget:
        notify(
            tenant_id=project.tenant_id,
            recipient=project.manager,
            title="Budget exceeded",
            message=(
                f"Project '{project.name}': category "
                f"'{category.name if category else 'general'}' is over budget."
            ),
            level="critical",
            link=f"/expenses?project={project.id}",
        )
        return

    # Threshold warning (e.g. 90% of a category's plan consumed).
    if category is not None and category.planned_amount > 0:
        consumed_pct = (category.actual_spent / category.planned_amount) * 100
        if consumed_pct >= plan.alert_threshold_percent:
            notify(
                tenant_id=project.tenant_id,
                recipient=project.manager,
                title="Budget threshold reached",
                message=(
                    f"Project '{project.name}': category '{category.name}' has "
                    f"used {consumed_pct:.0f}% of its planned budget."
                ),
                level="warning",
                link=f"/expenses?project={project.id}",
            )
    elif plan.total_amount > 0 and plan.total_spent / plan.total_amount * 100 >= plan.alert_threshold_percent:
        notify(tenant_id=project.tenant_id, title="Budget threshold reached", level="warning",
               message=f"Project '{project.name}' has reached its budget warning threshold.",
               link=f"/expenses?project={project.id}")


def budget_summary(plan: BudgetPlan):
    """Return a planned-vs-actual summary for a budget plan (FREQ-6/FREQ-9)."""
    categories = []
    for category in BudgetCategory.all_objects.filter(plan=plan):
        categories.append(
            {
                "id": category.id,
                "name": category.name,
                "planned": category.planned_amount,
                "actual": category.actual_spent,
                "remaining": category.remaining,
            }
        )
    return {
        "project_id": plan.project_id,
        "currency": plan.currency,
        "total_planned": plan.total_amount,
        "total_actual": plan.total_spent,
        "total_remaining": plan.total_remaining,
        "categories": categories,
    }
