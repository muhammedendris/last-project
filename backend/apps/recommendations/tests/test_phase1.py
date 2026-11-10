from datetime import date, timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.budget.models import BudgetCategory, BudgetPlan, Expense
from apps.common.enums import Role, TenantType
from apps.materials.models import Material, MaterialMovement, MovementType
from apps.projects.constants import ProjectStatus
from apps.projects.models import Project
from apps.tenants.models import Tenant
from apps.workforce.models import Attendance, AttendanceStatus, Worker


class Phase1RecommendationServiceTests(TestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(
            name="Recommendation Client",
            tenant_type=TenantType.CLIENT,
        )
        self.user = User.objects.create_user(
            email="recommendations@example.test",
            password="StrongPass123!",
            full_name="Recommendation Admin",
            role=Role.CLIENT_ADMIN,
            tenant=self.tenant,
        )
        self.project = Project.all_objects.create(
            tenant=self.tenant,
            name="Active Build",
            start_date=date.today() - timedelta(days=30),
            end_date=date.today() + timedelta(days=90),
            status=ProjectStatus.IN_PROGRESS,
        )
        self.api = APIClient()
        self.api.force_authenticate(self.user)

    def test_project_endpoint_returns_all_three_actionable_rules(self):
        material = Material.all_objects.create(
            tenant=self.tenant,
            name="Cement",
            unit="bag",
            balance=Decimal("9.00"),
            min_threshold=Decimal("10.00"),
        )
        MaterialMovement.all_objects.create(
            tenant=self.tenant,
            material=material,
            movement_type=MovementType.STOCK_OUT,
            quantity=Decimal("1.00"),
            project=self.project,
        )

        plan = BudgetPlan.all_objects.create(
            tenant=self.tenant,
            project=self.project,
            total_amount=Decimal("1000.00"),
        )
        category = BudgetCategory.all_objects.create(
            tenant=self.tenant,
            plan=plan,
            name="Concrete Works",
            planned_amount=Decimal("1000.00"),
        )
        Expense.all_objects.create(
            tenant=self.tenant,
            project=self.project,
            category=category,
            amount=Decimal("801.00"),
            expense_date=date.today(),
        )

        worker = Worker.all_objects.create(
            tenant=self.tenant,
            full_name="Abel Tesfaye",
        )
        today = timezone.localdate()
        for offset in range(7):
            Attendance.all_objects.create(
                tenant=self.tenant,
                worker=worker,
                project=self.project,
                date=today - timedelta(days=offset),
                status=AttendanceStatus.PRESENT,
            )

        response = self.api.get(
            "/api/v1/recommendations/",
            {"project_id": self.project.id},
        )

        self.assertEqual(response.status_code, 200)
        self.assertIsInstance(response.data, list)
        self.assertEqual(
            {item["message"] for item in response.data},
            {
                "Order more Cement",
                "Review spending for Concrete Works",
                "Give Abel Tesfaye a rest day",
            },
        )

    def test_rules_do_not_fire_at_or_below_boundaries(self):
        Material.all_objects.create(
            tenant=self.tenant,
            name="Steel",
            unit="kg",
            balance=Decimal("10.00"),
            min_threshold=Decimal("10.00"),
        )
        plan = BudgetPlan.all_objects.create(
            tenant=self.tenant,
            project=self.project,
            total_amount=Decimal("1000.00"),
        )
        category = BudgetCategory.all_objects.create(
            tenant=self.tenant,
            plan=plan,
            name="Steel Works",
            planned_amount=Decimal("1000.00"),
        )
        Expense.all_objects.create(
            tenant=self.tenant,
            project=self.project,
            category=category,
            amount=Decimal("800.00"),
            expense_date=date.today(),
        )
        worker = Worker.all_objects.create(tenant=self.tenant, full_name="Six Day Worker")
        today = timezone.localdate()
        for offset in range(6):
            Attendance.all_objects.create(
                tenant=self.tenant,
                worker=worker,
                project=self.project,
                date=today - timedelta(days=offset),
                status=AttendanceStatus.PRESENT,
            )

        response = self.api.get(
            "/api/v1/recommendations/",
            {"project_id": self.project.id},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [])
