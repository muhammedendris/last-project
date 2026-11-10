"""Budget plan, category and expense API endpoints."""
from django.utils import timezone
from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.common.enums import Role
from apps.common.permissions import DenyTenantBusinessData, RoleBasedAccessPermission
from apps.common.viewsets import TenantScopedModelViewSet
from apps.projects.services import assert_project_visible

from . import services
from .models import BudgetCategory, BudgetPlan, Expense
from .serializers import (
    BudgetCategorySerializer,
    BudgetPlanSerializer,
    ExpenseSerializer,
)

BUDGET_WRITE_ROLES = {Role.CLIENT_ADMIN, Role.FINANCE_CONTROLLER,
                      Role.CONTRACTOR_ADMIN, Role.CONTRACTOR_PM}
BUDGET_APPROVE_ROLES = BUDGET_WRITE_ROLES
EXPENSE_WRITE_ROLES = BUDGET_WRITE_ROLES | {Role.SITE_ENGINEER}

# Financial records belong to the tenant that owns them. The platform
# administrator manages tenant *accounts*, not their books, so this app is
# closed to the Super Admin (see permissions.DenyTenantBusinessData).
BUDGET_PERMISSIONS = [RoleBasedAccessPermission, DenyTenantBusinessData]


class BudgetPlanViewSet(TenantScopedModelViewSet):
    serializer_class = BudgetPlanSerializer
    queryset = BudgetPlan.objects.select_related("project").prefetch_related("categories")
    permission_classes = BUDGET_PERMISSIONS
    audit_entity = "BudgetPlan"
    filterset_fields = ["project", "is_approved"]
    role_permissions = {
        "create": BUDGET_WRITE_ROLES,
        "update": BUDGET_WRITE_ROLES,
        "partial_update": BUDGET_WRITE_ROLES,
        "destroy": BUDGET_APPROVE_ROLES,
        "approve": BUDGET_APPROVE_ROLES,
    }

    @transaction.atomic
    def perform_update(self, serializer):
        # A changed plan needs a fresh approval before more expenditure.
        serializer.instance = self.get_queryset().select_for_update().get(pk=serializer.instance.pk)
        if "total_amount" in serializer.validated_data:
            serializer.validate_total_amount(serializer.validated_data["total_amount"])
        serializer.validated_data.update(is_approved=False, approved_by=None, approved_at=None)
        super().perform_update(serializer)
        project = serializer.instance.project
        project.budget_total = serializer.instance.total_amount
        project.save(update_fields=["budget_total", "updated_at"])

    @transaction.atomic
    def perform_create(self, serializer):
        super().perform_create(serializer)
        project = serializer.instance.project
        project.budget_total = serializer.instance.total_amount
        project.save(update_fields=["budget_total", "updated_at"])

    @action(detail=True, methods=["get"])
    def summary(self, request, pk=None):
        """Planned-vs-actual budget summary (FREQ-6/FREQ-9)."""
        plan = self.get_object()
        return Response(services.budget_summary(plan))

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def approve(self, request, pk=None):
        """Approve the budget plan (capabilities per SRS Table 4.22)."""
        plan = self.get_queryset().select_for_update().get(pk=self.get_object().pk)
        plan.is_approved = True
        plan.approved_by = request.user
        plan.approved_at = timezone.now()
        plan.save()
        self._audit("approve", plan)
        return Response(BudgetPlanSerializer(plan).data)


class BudgetCategoryViewSet(TenantScopedModelViewSet):
    serializer_class = BudgetCategorySerializer
    queryset = BudgetCategory.objects.select_related("plan")
    permission_classes = BUDGET_PERMISSIONS
    audit_entity = "BudgetCategory"
    filterset_fields = ["plan"]
    role_permissions = {
        "create": BUDGET_WRITE_ROLES,
        "update": BUDGET_WRITE_ROLES,
        "partial_update": BUDGET_WRITE_ROLES,
        "destroy": BUDGET_WRITE_ROLES,
    }

    def _require_reapproval(self, plan_id, serializer=None):
        plan = BudgetPlan.objects.select_for_update().get(pk=plan_id)
        if serializer:
            serializer.validate({**serializer.validated_data, "plan": plan})
        plan.is_approved, plan.approved_by, plan.approved_at = False, None, None
        plan.save()

    @transaction.atomic
    def perform_create(self, serializer):
        self._require_reapproval(serializer.validated_data["plan"].pk, serializer)
        super().perform_create(serializer)

    @transaction.atomic
    def perform_update(self, serializer):
        self._require_reapproval(serializer.instance.plan_id, serializer)
        super().perform_update(serializer)

    @transaction.atomic
    def perform_destroy(self, instance):
        self._require_reapproval(instance.plan_id)
        super().perform_destroy(instance)


class ExpenseViewSet(TenantScopedModelViewSet):
    serializer_class = ExpenseSerializer
    queryset = Expense.objects.select_related("project", "category", "recorded_by")
    permission_classes = BUDGET_PERMISSIONS
    audit_entity = "Expense"
    filterset_fields = ["project", "category"]
    search_fields = ["description"]
    ordering_fields = ["expense_date", "amount", "created_at"]
    role_permissions = {
        "create": EXPENSE_WRITE_ROLES,
        "update": EXPENSE_WRITE_ROLES,
        "partial_update": EXPENSE_WRITE_ROLES,
        "destroy": BUDGET_APPROVE_ROLES,
    }

    @extend_schema(request=ExpenseSerializer, responses=ExpenseSerializer)
    def perform_create(self, serializer):
        # Route creation through the service so budget validation + alerts run.
        data = serializer.validated_data
        project = data["project"]
        assert_project_visible(self.request.user, project)
        expense = services.record_expense(
            project=project,
            amount=data["amount"],
            expense_date=data["expense_date"],
            description=data.get("description", ""),
            category=data.get("category"),
            receipt=data.get("receipt"),
            user=self.request.user,
            force=data.get("force", False),
        )
        serializer.instance = expense
        self._audit("create", expense)

    @transaction.atomic
    def perform_update(self, serializer):
        instance = self.get_queryset().select_for_update().get(pk=serializer.instance.pk)
        data = serializer.validated_data
        expense = services.record_expense(
            project=instance.project, user=self.request.user, instance=instance,
            amount=data.get("amount", instance.amount), expense_date=data.get("expense_date", instance.expense_date),
            description=data.get("description", instance.description), category=data.get("category", instance.category),
            receipt=data.get("receipt", instance.receipt), force=data.get("force", False),
        )
        serializer.instance = expense
        self._audit("update", expense)
