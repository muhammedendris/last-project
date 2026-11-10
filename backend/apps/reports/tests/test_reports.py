from datetime import date, timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.budget.models import BudgetPlan, Expense
from apps.common.enums import Role, TenantType
from apps.materials.models import Material, MaterialMovement, MovementType
from apps.projects.constants import MilestoneStatus, ProjectStatus
from apps.projects.models import Milestone, Project
from apps.tenants.models import Tenant
from apps.workforce.models import Attendance, AttendanceStatus, Worker


class ReportingApiTests(TestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(
            name="Reporting Contractor", tenant_type=TenantType.CONTRACTOR
        )
        self.user = User.objects.create_user(
            email="reports@example.test",
            password="StrongPass123!",
            full_name="Reporting Manager",
            role=Role.CONTRACTOR_PM,
            tenant=self.tenant,
        )
        self.today = timezone.localdate()
        self.project = Project.all_objects.create(
            tenant=self.tenant,
            name="Reportable Project",
            start_date=self.today - timedelta(days=30),
            end_date=self.today + timedelta(days=60),
            status=ProjectStatus.IN_PROGRESS,
            progress_percent=Decimal("45.00"),
            budget_total=Decimal("1000.00"),
        )
        BudgetPlan.all_objects.create(
            tenant=self.tenant,
            project=self.project,
            total_amount=Decimal("1000.00"),
        )
        Expense.all_objects.create(
            tenant=self.tenant,
            project=self.project,
            amount=Decimal("850.00"),
            expense_date=self.today,
        )
        self.worker = Worker.all_objects.create(
            tenant=self.tenant, full_name="Marta Bekele"
        )
        for offset, status in enumerate(
            [AttendanceStatus.PRESENT, AttendanceStatus.PRESENT, AttendanceStatus.ABSENT]
        ):
            Attendance.all_objects.create(
                tenant=self.tenant,
                worker=self.worker,
                project=self.project,
                date=self.today - timedelta(days=offset),
                status=status,
            )
        Attendance.all_objects.create(
            tenant=self.tenant,
            worker=self.worker,
            project=self.project,
            date=self.today - timedelta(days=20),
            status=AttendanceStatus.LATE,
        )
        Milestone.all_objects.create(
            tenant=self.tenant,
            project=self.project,
            title="Overdue foundation",
            due_date=self.today - timedelta(days=1),
            status=MilestoneStatus.PENDING,
        )
        material = Material.all_objects.create(
            tenant=self.tenant,
            name="Cement",
            unit="bag",
            balance=Decimal("25.00"),
            min_threshold=Decimal("10.00"),
        )
        MaterialMovement.all_objects.create(
            tenant=self.tenant,
            material=material,
            movement_type=MovementType.STOCK_OUT,
            quantity=Decimal("5.00"),
            project=self.project,
        )
        self.api = APIClient()
        self.api.force_authenticate(self.user)

    def test_workforce_report_applies_project_and_date_filters(self):
        response = self.api.get(
            "/api/v1/reports/workforce-attendance/",
            {
                "project_id": self.project.id,
                "start_date": self.today - timedelta(days=2),
                "end_date": self.today,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        row = response.data[0]
        self.assertEqual(row["worker"], "Marta Bekele")
        self.assertEqual(row["present_days"], 2)
        self.assertEqual(row["absent_days"], 1)
        self.assertEqual(row["late_days"], 0)
        self.assertEqual(row["attendance_rate"], 66.7)

    def test_performance_report_consolidates_project_metrics(self):
        response = self.api.get(
            "/api/v1/reports/project-performance/",
            {"project_id": self.project.id},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        row = response.data[0]
        self.assertEqual(Decimal(row["actual_spend"]), Decimal("850.00"))
        self.assertEqual(row["budget_used_percent"], 85.0)
        self.assertEqual(row["milestones_overdue"], 1)
        self.assertEqual(Decimal(row["material_issued"]), Decimal("5.00"))
        self.assertEqual(row["performance_status"], "at_risk")

    def test_reports_export_to_excel_and_pdf(self):
        common = {
            "report_type": "workforce-attendance",
            "project_id": self.project.id,
        }
        excel = self.api.get(
            "/api/v1/reports/export/", {**common, "export_format": "xlsx"}
        )
        pdf = self.api.get(
            "/api/v1/reports/export/", {**common, "export_format": "pdf"}
        )

        self.assertEqual(excel.status_code, 200)
        self.assertEqual(excel.content[:2], b"PK")
        self.assertIn("spreadsheetml", excel["Content-Type"])
        self.assertEqual(pdf.status_code, 200)
        self.assertTrue(pdf.content.startswith(b"%PDF-1.4"))
        self.assertEqual(pdf["Content-Type"], "application/pdf")

    def test_invalid_date_range_is_rejected(self):
        response = self.api.get(
            "/api/v1/reports/project-progress/",
            {
                "start_date": self.today,
                "end_date": self.today - timedelta(days=1),
            },
        )

        self.assertEqual(response.status_code, 400)

    def test_other_tenant_project_is_not_visible(self):
        other_tenant = Tenant.objects.create(
            name="Other Contractor", tenant_type=TenantType.CONTRACTOR
        )
        hidden_project = Project.all_objects.create(
            tenant=other_tenant,
            name="Hidden Project",
            start_date=self.today,
            end_date=self.today + timedelta(days=30),
        )

        response = self.api.get(
            "/api/v1/reports/project-performance/",
            {"project_id": hidden_project.id},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [])
