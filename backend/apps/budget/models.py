"""
Budget models: BudgetPlan (one per project), BudgetCategory (planned
breakdown) and Expense (actual spend). Implements the planned-vs-actual
tracking, remaining-balance computation and threshold alerting of FREQ-6 /
UC-03.
"""
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import Sum

from apps.common.models import TenantAwareModel

from .constants import ExpenseStatus


class BudgetPlan(TenantAwareModel):
    project = models.OneToOneField(
        "projects.Project", on_delete=models.CASCADE, related_name="budget_plan"
    )
    total_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    currency = models.CharField(max_length=8, default=settings.DEFAULT_CURRENCY)
    # Percentage of a category's planned amount at which an alert fires.
    alert_threshold_percent = models.PositiveSmallIntegerField(default=90)
    is_approved = models.BooleanField(default=False)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="approved_budgets",
    )
    approved_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Budget for {self.project_id} ({self.total_amount} {self.currency})"

    @property
    def total_spent(self):
        # Aggregate across every tenant's rows: an expense recorded by a
        # collaborating contractor/site engineer on this project is still spend
        # against the owner's budget plan. Rejected expenses are not spend.
        total = Expense.all_objects.filter(project_id=self.project_id).exclude(
            status=ExpenseStatus.REJECTED
        ).aggregate(s=Sum("amount"))["s"]
        return total or Decimal("0.00")

    @property
    def total_remaining(self):
        return self.total_amount - self.total_spent


class BudgetCategory(TenantAwareModel):
    plan = models.ForeignKey(BudgetPlan, on_delete=models.CASCADE, related_name="categories")
    name = models.CharField(max_length=60)
    planned_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)

    class Meta(TenantAwareModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["plan", "name"], name="uniq_category_per_plan"),
        ]
        verbose_name_plural = "Budget categories"

    def __str__(self):
        return f"{self.name} ({self.planned_amount})"

    @property
    def actual_spent(self):
        total = Expense.all_objects.filter(category_id=self.pk).exclude(
            status=ExpenseStatus.REJECTED
        ).aggregate(s=Sum("amount"))["s"]
        return total or Decimal("0.00")

    @property
    def remaining(self):
        return self.planned_amount - self.actual_spent

    @property
    def variance(self):
        """Negative means over budget."""
        return self.remaining


class Expense(TenantAwareModel):
    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="expenses"
    )
    category = models.ForeignKey(
        BudgetCategory, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="expenses",
    )
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    expense_date = models.DateField()
    description = models.CharField(max_length=255, blank=True)
    receipt = models.FileField(upload_to="receipts/", null=True, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="recorded_expenses",
    )
    status = models.CharField(
        max_length=16, choices=ExpenseStatus.choices,
        default=ExpenseStatus.APPROVED, db_index=True,
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="reviewed_expenses",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_notes = models.CharField(max_length=255, blank=True)

    class Meta(TenantAwareModel.Meta):
        ordering = ["-expense_date", "-created_at"]
        indexes = [models.Index(fields=["tenant", "project", "expense_date"])]

    def __str__(self):
        return f"{self.amount} on {self.expense_date}"
