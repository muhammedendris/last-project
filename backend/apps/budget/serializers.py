"""Serializers for budget plans, categories and expenses."""
from rest_framework import serializers

from apps.common.validators import validate_non_negative_amount, validate_upload_size
from apps.common.serializers import TenantModelSerializer
from pathlib import Path
from django.db.models import Sum

from .models import BudgetCategory, BudgetPlan, Expense


class BudgetCategorySerializer(TenantModelSerializer):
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

    def validate(self, attrs):
        attrs = super().validate(attrs)
        plan = attrs.get("plan", getattr(self.instance, "plan", None))
        amount = attrs.get("planned_amount", getattr(self.instance, "planned_amount", 0))
        allocated = BudgetCategory.all_objects.filter(plan=plan).exclude(pk=getattr(self.instance, "pk", None)).aggregate(total=Sum("planned_amount"))["total"] or 0
        if plan and allocated + amount > plan.total_amount:
            raise serializers.ValidationError({"planned_amount": "Category allocations cannot exceed the total budget."})
        return attrs


class BudgetPlanSerializer(TenantModelSerializer):
    alert_threshold_percent = serializers.IntegerField(min_value=0, max_value=100, required=False)
    categories = serializers.SerializerMethodField()
    total_spent = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    total_remaining = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)

    class Meta:
        model = BudgetPlan
        fields = [
            "id", "project", "total_amount", "currency", "alert_threshold_percent",
            "is_approved", "approved_by", "approved_at",
            "categories", "total_spent", "total_remaining", "row_version", "created_at",
        ]
        read_only_fields = ["id", "is_approved", "approved_by", "approved_at",
                            "total_spent", "total_remaining", "row_version", "created_at"]

    def get_categories(self, obj):
        # Use the unscoped manager: a collaborating tenant viewing the plan
        # must see the owner's categories (and use them when recording spend).
        categories = BudgetCategory.all_objects.filter(plan=obj).order_by("id")
        return BudgetCategorySerializer(categories, many=True, context=self.context).data

    def validate_total_amount(self, value):
        validate_non_negative_amount(value)
        if self.instance and value < (BudgetCategory.all_objects.filter(plan=self.instance).aggregate(total=Sum("planned_amount"))["total"] or 0):
            raise serializers.ValidationError("Reduce the category allocations before lowering the total budget.")
        return value

    def validate_project(self, value):
        if value.tenant_id != self.context["request"].user.tenant_id:
            raise serializers.ValidationError("Only the owning organisation can manage this project's budget plan.")
        return value


class ExpenseSerializer(TenantModelSerializer):
    recorded_by_name = serializers.CharField(
        source="recorded_by.full_name", read_only=True, default=None
    )
    category_name = serializers.CharField(source="category.name", read_only=True, default=None)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    reviewed_by_name = serializers.CharField(
        source="reviewed_by.full_name", read_only=True, default=None
    )
    # Optional explicit confirmation to record an over-budget expense (UC-03 A1).
    force = serializers.BooleanField(write_only=True, required=False, default=False)

    class Meta:
        model = Expense
        fields = [
            "id", "project", "category", "category_name", "amount", "expense_date",
            "description", "receipt", "recorded_by", "recorded_by_name",
            "status", "status_display", "reviewed_by", "reviewed_by_name",
            "reviewed_at", "review_notes", "force", "created_at",
        ]
        read_only_fields = [
            "id", "recorded_by", "status", "reviewed_by", "reviewed_at",
            "review_notes", "created_at",
        ]

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user and user.is_authenticated and "category" in fields:
            # A site engineer belongs to the contractor tenant, but the
            # categories belong to the project's owning (client) tenant.
            from .services import visible_categories_for
            fields["category"].queryset = visible_categories_for(user)
        return fields

    def validate_amount(self, value):
        return validate_non_negative_amount(value)

    def validate_receipt(self, value):
        if value:
            validate_upload_size(value)
            if Path(value.name).suffix.lower() not in {".pdf", ".jpg", ".jpeg", ".png", ".webp"}:
                raise serializers.ValidationError("Use a PDF, JPG, PNG or WebP receipt.")
        return value

    def validate(self, attrs):
        attrs = super().validate(attrs)
        category = attrs.get("category", getattr(self.instance, "category", None))
        project = attrs.get("project", getattr(self.instance, "project", None))
        if category and category.plan.project_id != project.pk:
            raise serializers.ValidationError({"category": "Choose a category belonging to this project's budget."})
        return attrs


class ExpenseReviewSerializer(serializers.Serializer):
    notes = serializers.CharField(required=False, allow_blank=True, max_length=255)
