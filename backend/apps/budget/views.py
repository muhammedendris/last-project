"""Budget plan, category and expense API endpoints."""
from django.utils import timezone
from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.common.enums import Role
from apps.common.exceptions import TenantIsolationError
from apps.common.permissions import (
    DenyTenantBusinessData,
    IsConsultantQC,
    RoleBasedAccessPermission,
)
from apps.common.viewsets import TenantScopedModelViewSet
from apps.projects.services import assert_project_visible

from . import services
from .models import BudgetCategory, BudgetPlan, Expense
from .serializers import (
    BudgetCategorySerializer,
    BudgetPlanSerializer,
    ExpenseReviewSerializer,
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


def _assert_budget_owner(user, tenant_id, message):
    """Only the tenant that owns the project may change its budget records."""
    if getattr(user, "is_super_admin", False):
        return
    if tenant_id != user.tenant_id:
        raise TenantIsolationError(detail=message)


class BudgetPlanViewSet(TenantScopedModelViewSet):
    serializer_class = BudgetPlanSerializer
    queryset = BudgetPlan.objects.select_related("project").prefetch_related("categories")
    permission_classes = BUDGET_PERMISSIONS
    audit_entity = "BudgetPlan"
    filterset_fields = ["project", "is_approved"]
    # Budget plans are part of the shared project record: collaborating
    # tenants read them (the site engineer needs the categories when recording
    # expenses), but only the owning tenant may change or approve them.
    cross_tenant_shared = True
    role_permissions = {
        "create": BUDGET_WRITE_ROLES,
        "update": BUDGET_WRITE_ROLES,
        "partial_update": BUDGET_WRITE_ROLES,
        "destroy": BUDGET_APPROVE_ROLES,
        "approve": BUDGET_APPROVE_ROLES,
    }

    def get_queryset(self):
        return services.visible_plans_for(self.request.user)

    @transaction.atomic
    def perform_update(self, serializer):
        # A changed plan needs a fresh approval before more expenditure.
        serializer.instance = self.get_queryset().select_for_update().get(pk=serializer.instance.pk)
        _assert_budget_owner(
            self.request.user, serializer.instance.tenant_id,
            "Only the organisation that owns this project can manage its budget plan.",
        )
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
        plan = serializer.instance
        services.ensure_default_categories(plan)
        project = plan.project
        project.budget_total = plan.total_amount
        project.save(update_fields=["budget_total", "updated_at"])

    def perform_destroy(self, instance):
        _assert_budget_owner(
            self.request.user, instance.tenant_id,
            "Only the organisation that owns this project can manage its budget plan.",
        )
        super().perform_destroy(instance)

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
        _assert_budget_owner(
            request.user, plan.tenant_id,
            "Only the organisation that owns this project can approve its budget plan.",
        )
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
    cross_tenant_shared = True
    role_permissions = {
        "create": BUDGET_WRITE_ROLES,
        "update": BUDGET_WRITE_ROLES,
        "partial_update": BUDGET_WRITE_ROLES,
        "destroy": BUDGET_WRITE_ROLES,
    }

    def get_queryset(self):
        return services.visible_categories_for(self.request.user)

    def _require_reapproval(self, plan_id, serializer=None):
        plan = BudgetPlan.all_objects.select_for_update().get(pk=plan_id)
        _assert_budget_owner(
            self.request.user, plan.tenant_id,
            "Only the organisation that owns this project can manage its budget categories.",
        )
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
    # Expenses are the shared project ledger: the client, contractor and
    # consultant all see the spend recorded against a project they collaborate
    # on, so a site engineer's expense reaches the supervising consultant.
    cross_tenant_shared = True
    role_permissions = {
        "create": EXPENSE_WRITE_ROLES,
        "update": EXPENSE_WRITE_ROLES,
        "partial_update": EXPENSE_WRITE_ROLES,
        "destroy": BUDGET_APPROVE_ROLES,
        "approve": {Role.CONSULTANT},
        "reject": {Role.CONSULTANT},
    }

    def get_queryset(self):
        return services.visible_expenses_for(self.request.user).select_related(
            "project", "category", "recorded_by"
        )

    def _assert_can_modify(self, expense):
        user = self.request.user
        if getattr(user, "is_super_admin", False):
            return
        owner_tenant_id = expense.tenant_id
        recorder_tenant_id = expense.recorded_by.tenant_id if expense.recorded_by_id else None
        if user.tenant_id not in {owner_tenant_id, recorder_tenant_id}:
            raise TenantIsolationError(
                detail="Only the project owner or the recording organisation can change this expense."
            )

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
        # No select_related here: locking a query with nullable outer joins is
        # rejected by PostgreSQL.
        instance = services.visible_expenses_for(self.request.user).select_for_update().get(pk=serializer.instance.pk)
        self._assert_can_modify(instance)
        data = serializer.validated_data
        expense = services.record_expense(
            project=instance.project, user=self.request.user, instance=instance,
            amount=data.get("amount", instance.amount), expense_date=data.get("expense_date", instance.expense_date),
            description=data.get("description", instance.description), category=data.get("category", instance.category),
            receipt=data.get("receipt", instance.receipt), force=data.get("force", False),
        )
        serializer.instance = expense
        self._audit("update", expense)

    def perform_destroy(self, instance):
        self._assert_can_modify(instance)
        super().perform_destroy(instance)

    @extend_schema(request=ExpenseReviewSerializer, responses=ExpenseSerializer)
    @action(detail=True, methods=["post"],
            permission_classes=[*BUDGET_PERMISSIONS, IsConsultantQC])
    def approve(self, request, pk=None):
        """Consultant approves a pending expense recorded on the project."""
        expense = self.get_object()
        payload = ExpenseReviewSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        expense = services.review_expense(
            expense=expense, user=request.user, approve=True,
            notes=payload.validated_data.get("notes", ""),
        )
        self._audit("approve", expense)
        return Response(ExpenseSerializer(expense, context={"request": request}).data)

    @extend_schema(request=ExpenseReviewSerializer, responses=ExpenseSerializer)
    @action(detail=True, methods=["post"],
            permission_classes=[*BUDGET_PERMISSIONS, IsConsultantQC])
    def reject(self, request, pk=None):
        """Consultant rejects a pending expense (a reason is required)."""
        expense = self.get_object()
        payload = ExpenseReviewSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        expense = services.review_expense(
            expense=expense, user=request.user, approve=False,
            notes=payload.validated_data.get("notes", ""),
        )
        self._audit("reject", expense)
        return Response(ExpenseSerializer(expense, context={"request": request}).data)
