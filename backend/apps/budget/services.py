"""
Budget business services — expense recording with budget validation and
threshold alerting (FREQ-6, UC-03).
"""
from decimal import Decimal

from django.db import transaction

from apps.common.exceptions import BusinessRuleError

from .models import BudgetCategory, BudgetPlan, Expense


@transaction.atomic
def record_expense(*, project, amount, expense_date, description="", category=None,
                   receipt=None, user, force=False):
    """Record an expense, validating it against the remaining category budget.

    UC-03 basic flow + A1: if the expense would exceed the category's
    remaining budget, it is rejected unless ``force=True`` (an explicit
    confirmation/escalation), in which case it is recorded and an over-budget
    alert is raised.
    """
    amount = Decimal(str(amount))
    if amount <= 0:
        raise BusinessRuleError(detail="Expense amount must be greater than zero.")

    over_budget = False
    if category is not None:
        remaining = category.remaining
        if amount > remaining and not force:
            raise BusinessRuleError(
                detail=(
                    f"This expense ({amount}) exceeds the remaining budget for "
                    f"'{category.name}' ({remaining}). Confirm to record it anyway."
                )
            )
        over_budget = amount > remaining

    expense = Expense.objects.create(
        tenant_id=user.tenant_id,
        project=project,
        category=category,
        amount=amount,
        expense_date=expense_date,
        description=description,
        receipt=receipt,
        recorded_by=user,
    )

    _maybe_alert(project=project, category=category, over_budget=over_budget, user=user)
    return expense


def _maybe_alert(*, project, category, over_budget, user):
    """Emit an in-app notification when spend crosses the alert threshold."""
    from apps.notifications.services import notify

    plan = getattr(project, "budget_plan", None)
    if plan is None:
        return

    if over_budget:
        notify(
            tenant_id=user.tenant_id,
            recipient=project.manager,
            title="Budget exceeded",
            message=(
                f"Project '{project.name}': category "
                f"'{category.name if category else 'general'}' is over budget."
            ),
            level="critical",
            link=f"/projects/{project.id}/budget",
        )
        return

    # Threshold warning (e.g. 90% of a category's plan consumed).
    if category is not None and category.planned_amount > 0:
        consumed_pct = (category.actual_spent / category.planned_amount) * 100
        if consumed_pct >= plan.alert_threshold_percent:
            notify(
                tenant_id=user.tenant_id,
                recipient=project.manager,
                title="Budget threshold reached",
                message=(
                    f"Project '{project.name}': category '{category.name}' has "
                    f"used {consumed_pct:.0f}% of its planned budget."
                ),
                level="warning",
                link=f"/projects/{project.id}/budget",
            )


def budget_summary(plan: BudgetPlan):
    """Return a planned-vs-actual summary for a budget plan (FREQ-6/FREQ-9)."""
    categories = []
    for category in plan.categories.all():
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
