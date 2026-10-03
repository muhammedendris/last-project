"""Serializers for budget plans, categories and expenses."""
from rest_framework import serializers

from apps.common.validators import validate_non_negative_amount, validate_upload_size

from .models import BudgetCategory, BudgetPlan, Expense


class BudgetCategorySerializer(serializers.ModelSerializer):
    actual_spent = serializers.DecimalField(
        max_digits=14, decimal_places=2, read_only=True
    )
    remaining = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)

    class Meta:
        model = BudgetCategory
        fields = ["id", "plan", "name", "planned_amount", "actual_spent", "remaining"]
        read_only_fields = ["id", "actual_spent", "remaining"]

    def validate_planned_amount(self, value):
        return validate_non_negative_amount(value)


class BudgetPlanSerializer(serializers.ModelSerializer):
    categories = BudgetCategorySerializer(many=True, read_only=True)
    total_spent = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    total_remaining = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)

    class Meta:
        model = BudgetPlan
        fields = [
            "id", "project", "total_amount", "currency", "alert_threshold_percent",
            "is_approved", "approved_by", "approved_at",
            "categories", "total_spent", "total_remaining", "created_at",
        ]
        read_only_fields = ["id", "is_approved", "approved_by", "approved_at",
                            "total_spent", "total_remaining", "created_at"]


class ExpenseSerializer(serializers.ModelSerializer):
    recorded_by_name = serializers.CharField(
        source="recorded_by.full_name", read_only=True, default=None
    )
    category_name = serializers.CharField(source="category.name", read_only=True, default=None)
    # Optional explicit confirmation to record an over-budget expense (UC-03 A1).
    force = serializers.BooleanField(write_only=True, required=False, default=False)

    class Meta:
        model = Expense
        fields = [
            "id", "project", "category", "category_name", "amount", "expense_date",
            "description", "receipt", "recorded_by", "recorded_by_name", "force", "created_at",
        ]
        read_only_fields = ["id", "recorded_by", "created_at"]

    def validate_amount(self, value):
        return validate_non_negative_amount(value)

    def validate_receipt(self, value):
        if value:
            validate_upload_size(value)
        return value
