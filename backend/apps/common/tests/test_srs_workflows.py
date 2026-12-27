"""Acceptance and regression coverage traced to SRS FREQ-1–16."""
from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken
from PIL import Image

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.bidding.models import Bid, BidProposal
from apps.budget.models import BudgetCategory, BudgetPlan, Expense
from apps.documents.models import Document
from apps.materials.models import Material
from apps.notifications.models import Notification, NotificationRead
from apps.payments.models import PaymentCertificate, Disbursement
from apps.projects.models import Project, Task, Milestone, ProgressUpdate
from apps.tenants.models import Tenant
from apps.tenants.services import get_or_create_subscription
from apps.workforce.models import Worker, ProjectAssignment, Attendance


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class SRSWorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = Tenant.objects.create(name="SRS Owner", tenant_type="client")
        cls.builder = Tenant.objects.create(name="SRS Builder", tenant_type="contractor")
        cls.consultancy = Tenant.objects.create(name="SRS Consultant", tenant_type="consultant")
        cls.foreign = Tenant.objects.create(name="Other Builder", tenant_type="contractor")
        for tenant in (cls.owner, cls.builder, cls.consultancy, cls.foreign):
            get_or_create_subscription(tenant)
        roles = [
            ("admin", "client_admin", cls.owner), ("finance", "finance_controller", cls.owner),
            ("procurement", "procurement_manager", cls.owner), ("viewer", "client_viewer", cls.owner),
            ("engineer", "site_engineer", cls.builder), ("contractor", "contractor_admin", cls.builder),
            ("consultant", "consultant", cls.consultancy), ("outsider", "site_engineer", cls.foreign),
        ]
        for name, role, tenant in roles:
            setattr(cls, name, User.objects.create_user(email=name + "@srs.test", password="TestPassword123!",
                                                        full_name=name.title(), role=role, tenant=tenant))
        cls.today = timezone.localdate()
        cls.project = Project.all_objects.create(tenant=cls.owner, name="SRS Active Project",
            start_date=cls.today - timedelta(days=30), end_date=cls.today + timedelta(days=90),
            status="in_progress", contractor_tenant=cls.builder, consultant_tenant=cls.consultancy, budget_total=1000)
        cls.plan = BudgetPlan.all_objects.create(tenant=cls.owner, project=cls.project, total_amount=1000,
                                                 is_approved=True, alert_threshold_percent=80)
        cls.category = BudgetCategory.all_objects.create(tenant=cls.owner, plan=cls.plan, name="Works", planned_amount=1000)
        cls.worker = Worker.all_objects.create(tenant=cls.builder, full_name="Assigned worker")
        cls.foreign_worker = Worker.all_objects.create(tenant=cls.foreign, full_name="Other tenant worker")
        cls.assignment = ProjectAssignment.all_objects.create(tenant=cls.builder, worker=cls.worker,
            project=cls.project, assigned_date=cls.today - timedelta(days=20))
        cls.items = [{"description": "Concrete slab", "unit": "m3", "quantity": "10", "rate": "10.00"}]

    def setUp(self):
        self.api = APIClient()
        self.media = TemporaryDirectory()
        self.addCleanup(self.media.cleanup)
        setting = override_settings(MEDIA_ROOT=self.media.name)
        setting.enable()
        self.addCleanup(setting.disable)

    def as_user(self, user):
        self.api.credentials(HTTP_AUTHORIZATION="Bearer " + str(AccessToken.for_user(user)))
        return self.api

    def post(self, path, data, expected=201, user=None):
        if user:
            self.as_user(user)
        response = self.api.post("/api/v1/" + path, data, format="json")
        self.assertEqual(response.status_code, expected, getattr(response, "data", None))
        return response.data

    def certificate(self):
        return self.post("payments/certificates/raise/", {"project": self.project.pk, "claimed_amount": "100.00", "work_items": self.items},
                         user=self.engineer)

    def test_profile_and_avatar_are_self_service_for_viewer(self):
        api = self.as_user(self.viewer)
        response = api.patch("/api/v1/auth/profile/", {"full_name": "Updated viewer", "department": "Estates", "phone": "0911111111"}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        image = BytesIO()
        Image.new("RGB", (16, 16)).save(image, "PNG")
        response = api.patch("/api/v1/auth/profile/", {"avatar": SimpleUploadedFile("avatar.png", image.getvalue(), "image/png")}, format="multipart")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["avatar"].startswith("http://testserver/media/"))
        self.viewer.refresh_from_db()
        self.assertEqual(self.viewer.full_name, "Updated viewer")
        self.assertEqual(api.patch("/api/v1/projects/" + str(self.project.pk) + "/", {"name": "Forbidden"}, format="json").status_code, 403)

    def test_password_requires_current_password_and_rejects_history(self):
        self.as_user(self.viewer)
        body = {"current_password": "incorrect", "new_password": "NextPassword456!", "new_password_confirm": "NextPassword456!"}
        self.post("auth/change-password/", body, 400)
        body["current_password"] = "TestPassword123!"
        self.post("auth/change-password/", body, 200)
        self.viewer.refresh_from_db()
        self.assertTrue(self.viewer.check_password("NextPassword456!"))
        self.assertEqual(self.viewer.password_history.count(), 1)
        body = {"current_password": "NextPassword456!", "new_password": "TestPassword123!", "new_password_confirm": "TestPassword123!"}
        self.post("auth/change-password/", body, 400)

    def test_cookie_session_enforces_csrf_and_logs_authentication(self):
        browser = APIClient(enforce_csrf_checks=True)
        credentials = {"email": self.admin.email, "password": "TestPassword123!"}
        self.assertEqual(browser.post("/api/v1/auth/login/", credentials, format="json").status_code, 403)
        csrf = browser.get("/api/v1/auth/csrf/").data["csrfToken"]
        response = browser.post("/api/v1/auth/login/", credentials, format="json", HTTP_X_CSRFTOKEN=csrf)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.cookies[settings.JWT_ACCESS_COOKIE]["httponly"])
        self.assertEqual(browser.patch("/api/v1/auth/profile/", {"phone": "0900"}, format="json").status_code, 403)
        self.assertEqual(browser.patch("/api/v1/auth/profile/", {"phone": "0900"}, format="json", HTTP_X_CSRFTOKEN=csrf).status_code, 200)
        self.assertEqual(browser.post("/api/v1/auth/refresh/", {}, format="json", HTTP_X_CSRFTOKEN=csrf).status_code, 200)
        self.assertEqual(browser.post("/api/v1/auth/logout/", {}, format="json", HTTP_X_CSRFTOKEN=csrf).status_code, 205)
        self.assertTrue(AuditLog.objects.filter(actor=self.admin, action="login").exists())
        self.assertTrue(AuditLog.objects.filter(actor=self.admin, action="logout").exists())

    def test_suspended_organisation_cannot_access_session(self):
        self.foreign.is_active = False
        self.foreign.save()
        response = self.as_user(self.outsider).get("/api/v1/projects/")
        self.assertEqual(response.status_code, 403)

    def test_project_creation_budget_and_optimistic_edit(self):
        project = self.post("projects/", {"name": "New project", "start_date": str(self.today), "end_date": str(self.today), "budget_total": "500"}, user=self.admin)
        self.assertTrue(BudgetPlan.all_objects.filter(project_id=project["id"], total_amount=500).exists())
        self.assertEqual(BudgetCategory.all_objects.filter(plan__project_id=project["id"], name="General").count(), 1)
        path = "/api/v1/projects/" + str(project["id"]) + "/"
        response = self.api.patch(path, {"name": "Edited project", "row_version": project["row_version"]}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        response = self.api.patch(path, {"name": "Stale project", "row_version": project["row_version"]}, format="json")
        self.assertEqual(response.status_code, 409, response.data)
        response = self.api.patch(path, {"budget_total": "-1"}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_project_related_users_cannot_cross_tenants(self):
        self.as_user(self.admin)
        response = self.api.patch("/api/v1/projects/" + str(self.project.pk) + "/", {"manager": self.outsider.pk}, format="json")
        self.assertEqual(response.status_code, 400, response.data)

    def test_shared_project_task_workers_and_date_validation(self):
        task = self.post("projects/tasks/", {"project": self.project.pk, "title": "Pour slab", "workers": [self.worker.pk],
            "planned_start": str(self.today), "planned_end": str(self.today + timedelta(days=2))}, user=self.engineer)
        self.assertEqual(task["workers"], [self.worker.pk])
        for endpoint in ("projects/tasks/", "projects/milestones/", "projects/progress/", "workforce/assignments/",
                         "workforce/attendance/", "budget/expenses/", "documents/", "payments/certificates/"):
            response = self.api.get("/api/v1/" + endpoint, {"project": self.project.pk})
            self.assertEqual(response.status_code, 200, (endpoint, response.data))
        self.assertEqual(self.api.get("/api/v1/workforce/assignments/", {"project": self.project.pk}).data["count"], 1)
        self.assertEqual(self.as_user(self.outsider).get("/api/v1/projects/tasks/", {"project": self.project.pk}).data["count"], 0)
        self.as_user(self.engineer)
        response = self.api.patch("/api/v1/projects/tasks/" + str(task["id"]) + "/", {"workers": [self.foreign_worker.pk]}, format="json")
        self.assertEqual(response.status_code, 400, response.data)
        self.post("projects/tasks/", {"project": self.project.pk, "title": "Bad dates", "planned_start": str(self.today),
            "planned_end": str(self.today - timedelta(days=1))}, 400)
        self.post("projects/tasks/", {"project": self.project.pk, "title": "Invalid progress", "completion_percent": 101}, 400)

    def test_budget_changes_require_plan_workflow_and_category_reapproval(self):
        api = self.as_user(self.admin)
        response = api.patch(f"/api/v1/projects/{self.project.pk}/", {"budget_total": "1200"}, format="json")
        self.assertEqual(response.status_code, 400)
        response = api.patch(f"/api/v1/budget/plans/{self.plan.pk}/", {"total_amount": "1200"}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.project.refresh_from_db()
        self.assertEqual(self.project.budget_total, 1200)
        self.assertFalse(response.data["is_approved"])
        self.post(f"budget/plans/{self.plan.pk}/approve/", {}, 200)
        self.post("budget/categories/", {"plan": self.plan.pk, "name": "Tools", "planned_amount": "100"})
        self.plan.refresh_from_db()
        self.assertFalse(self.plan.is_approved)
        self.post("budget/categories/", {"plan": self.plan.pk, "name": "Excess", "planned_amount": "101"}, 400)
        response = api.patch(f"/api/v1/budget/plans/{self.plan.pk}/", {"total_amount": "1000"}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_rescheduling_missed_milestone_updates_status(self):
        milestone = Milestone.all_objects.create(tenant=self.owner, project=self.project, title="Reschedule",
            due_date=self.today - timedelta(days=2), status="missed")
        response = self.as_user(self.admin).patch(f"/api/v1/projects/milestones/{milestone.pk}/",
            {"due_date": str(self.today + timedelta(days=2))}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "pending")

    def test_progress_validates_and_keeps_latest_report(self):
        path = "projects/" + str(self.project.pk) + "/record-progress/"
        self.post(path, {"percent_complete": 101}, 400, self.engineer)
        self.post(path, {"percent_complete": "40", "report_date": str(self.today)}, user=self.engineer)
        self.post("projects/progress/", {"project": self.project.pk, "percent_complete": "20",
            "report_date": str(self.today - timedelta(days=1))}, user=self.engineer)
        self.project.refresh_from_db()
        self.assertEqual(self.project.progress_percent, 40)
        self.post(path, {"percent_complete": "50", "report_date": str(self.today + timedelta(days=1))}, 400)

    def test_attendance_rejects_unassigned_and_foreign_workers_atomically(self):
        self.as_user(self.engineer)
        self.post("workforce/attendance/bulk-submit/", {"project": self.project.pk, "date": str(self.today),
            "entries": [{"worker": self.worker.pk, "status": "present"}, {"worker": self.foreign_worker.pk, "status": "present"}]}, 400)
        self.assertEqual(Attendance.all_objects.count(), 0)
        self.assignment.is_active = False
        self.assignment.save()
        self.post("workforce/attendance/", {"project": self.project.pk, "worker": self.worker.pk, "date": str(self.today), "status": "present"}, 400)

    def test_attendance_correction_is_audited_and_idempotent(self):
        body = {"project": self.project.pk, "date": str(self.today), "entries": [{"worker": self.worker.pk, "status": "present"}]}
        self.post("workforce/attendance/bulk-submit/", body, 200, self.engineer)
        body["entries"][0]["status"] = "late"
        self.post("workforce/attendance/bulk-submit/", body, 200)
        self.post("workforce/attendance/bulk-submit/", body, 200)
        self.assertEqual(Attendance.all_objects.count(), 1)
        self.assertEqual(Attendance.all_objects.first().status, "late")
        self.assertTrue(AuditLog.objects.filter(entity="Attendance", action="update", details__previous_status="present").exists())

    def test_budget_requires_approval_and_explicit_overspend_confirmation(self):
        self.plan.is_approved = False
        self.plan.save()
        body = {"project": self.project.pk, "amount": "1100", "expense_date": str(self.today)}
        self.post("budget/expenses/", body, 400, self.finance)
        self.post("budget/plans/" + str(self.plan.pk) + "/approve/", {}, 200)
        response = self.post("budget/expenses/", body, 400)
        self.assertEqual(response["error"]["error_code"], "budget_confirmation_required")
        body["force"] = True
        self.post("budget/expenses/", body)
        self.assertTrue(Notification.all_objects.filter(title="Budget exceeded").exists())

    def test_budget_rejects_wrong_category_and_negative_plan(self):
        other_project = Project.all_objects.create(tenant=self.owner, name="Other client project",
            start_date=self.today, end_date=self.today)
        other_plan = BudgetPlan.all_objects.create(tenant=self.owner, project=other_project, total_amount=100)
        other_category = BudgetCategory.all_objects.create(tenant=self.owner, plan=other_plan, name="Other category", planned_amount=100)
        self.post("budget/expenses/", {"project": self.project.pk, "category": other_category.pk,
            "amount": "10", "expense_date": str(self.today)}, 400, self.finance)
        response = self.api.patch("/api/v1/budget/plans/" + str(self.plan.pk) + "/", {"total_amount": "-1", "alert_threshold_percent": 101}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_site_engineer_expense_uses_project_categories_and_reaches_consultant(self):
        # The contractor's site engineer can read the client's plan and its
        # categories for the shared project (so the Category select is usable).
        self.as_user(self.engineer)
        plans = self.api.get("/api/v1/budget/plans/", {"project": self.project.pk})
        self.assertEqual(plans.status_code, 200, plans.data)
        self.assertEqual(plans.data["count"], 1)
        self.assertEqual([c["name"] for c in plans.data["results"][0]["categories"]], ["Works"])

        created = self.post("budget/expenses/", {
            "project": self.project.pk, "category": self.category.pk,
            "amount": "120.00", "expense_date": str(self.today),
            "description": "Cement delivery",
        }, user=self.engineer)
        expense = Expense.all_objects.get(pk=created["id"])
        self.assertEqual(expense.tenant_id, self.owner.id)
        self.assertEqual(expense.recorded_by_id, self.engineer.id)
        self.assertEqual(self.plan.total_spent, Decimal("120.00"))
        self.assertEqual(self.category.actual_spent, Decimal("120.00"))

        # The supervising consultant sees the expense and is notified about it.
        self.as_user(self.consultant)
        listed = self.api.get("/api/v1/budget/expenses/", {"project": self.project.pk})
        self.assertEqual(listed.status_code, 200, listed.data)
        self.assertEqual([row["id"] for row in listed.data["results"]], [expense.id])
        self.assertTrue(Notification.all_objects.filter(
            tenant_id=self.consultancy.id, title="Expense recorded").exists())

    def test_consultant_approves_or_rejects_site_engineer_expense(self):
        self.post("budget/expenses/", {
            "project": self.project.pk, "category": self.category.pk,
            "amount": "120.00", "expense_date": str(self.today),
            "description": "Cement delivery",
        }, user=self.engineer)
        self.post("budget/expenses/", {
            "project": self.project.pk, "category": self.category.pk,
            "amount": "80.00", "expense_date": str(self.today),
            "description": "Duplicate hire",
        })
        expenses = list(Expense.all_objects.filter(project=self.project).order_by("id"))
        self.assertEqual([e.status for e in expenses], ["pending", "pending"])
        self.assertEqual(self.plan.total_spent, Decimal("200.00"))

        self.as_user(self.consultant)
        approved = self.api.post(f"/api/v1/budget/expenses/{expenses[0].pk}/approve/",
                                 {"notes": "Receipt checked"}, format="json")
        self.assertEqual(approved.status_code, 200, approved.data)
        self.assertEqual(approved.data["status"], "approved")

        # Rejection needs a reason.
        rejected = self.api.post(f"/api/v1/budget/expenses/{expenses[1].pk}/reject/",
                                 {"notes": ""}, format="json")
        self.assertEqual(rejected.status_code, 400, rejected.data)
        rejected = self.api.post(f"/api/v1/budget/expenses/{expenses[1].pk}/reject/",
                                 {"notes": "Duplicate entry"}, format="json")
        self.assertEqual(rejected.status_code, 200, rejected.data)
        self.assertEqual(rejected.data["status"], "rejected")

        # A rejected expense no longer counts against the budget.
        self.assertEqual(self.plan.total_spent, Decimal("120.00"))
        self.assertEqual(self.category.actual_spent, Decimal("120.00"))
        self.assertTrue(Notification.all_objects.filter(
            tenant_id=self.builder.id, title="Expense rejected").exists())

        # Only the appointed consultant may review.
        self.as_user(self.engineer)
        response = self.api.post(f"/api/v1/budget/expenses/{expenses[0].pk}/approve/", {}, format="json")
        self.assertEqual(response.status_code, 403, response.data)
        self.as_user(self.admin)
        response = self.api.post(f"/api/v1/budget/expenses/{expenses[0].pk}/reject/",
                                 {"notes": "x"}, format="json")
        self.assertEqual(response.status_code, 403, response.data)

    def test_collaborators_cannot_change_client_budget(self):
        self.as_user(self.contractor)
        response = self.api.patch(f"/api/v1/budget/plans/{self.plan.pk}/",
                                  {"total_amount": "1500"}, format="json")
        self.assertEqual(response.status_code, 403, response.data)
        response = self.api.post(f"/api/v1/budget/plans/{self.plan.pk}/approve/", {}, format="json")
        self.assertEqual(response.status_code, 403, response.data)
        response = self.api.post("/api/v1/budget/categories/",
                                 {"plan": self.plan.pk, "name": "Sneaky", "planned_amount": "10"},
                                 format="json")
        self.assertIn(response.status_code, (400, 403), response.data)

    def test_material_out_requires_visible_destination_and_stock(self):
        material = Material.all_objects.create(tenant=self.builder, name="Cement", unit="bag", balance=10, min_threshold=5)
        self.post("materials/movements/", {"material": material.pk, "quantity": "2", "movement_type": "out"}, 400, self.engineer)
        self.post("materials/movements/", {"material": material.pk, "quantity": "20", "movement_type": "out", "project": self.project.pk}, 400)
        self.post("materials/movements/", {"material": material.pk, "quantity": "7", "movement_type": "out", "project": self.project.pk})
        material.refresh_from_db()
        self.assertEqual(material.balance, 3)
        self.assertTrue(Notification.all_objects.filter(tenant=self.builder, title="Low material stock").exists())

    def test_document_download_is_private_and_replacement_updates_metadata(self):
        self.as_user(self.engineer)
        response = self.api.post("/api/v1/documents/", {"project": self.project.pk, "title": "Private drawing",
            "file": SimpleUploadedFile("drawing.pdf", b"%PDF-test", "application/pdf")}, format="multipart")
        self.assertEqual(response.status_code, 201, response.data)
        doc = Document.all_objects.get(pk=response.data["id"])
        path = doc.file.url
        download = self.api.get(path)
        self.assertEqual(download.status_code, 200)
        self.assertEqual(b"".join(download.streaming_content), b"%PDF-test")
        self.assertEqual(self.as_user(self.outsider).get(path).status_code, 404)
        self.api.credentials()
        self.assertEqual(self.api.get(path).status_code, 401)
        self.as_user(self.engineer)
        response = self.api.patch("/api/v1/documents/" + str(doc.pk) + "/",
            {"file": SimpleUploadedFile("replacement.pdf", b"%PDF-longer-file", "application/pdf")}, format="multipart")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["size_bytes"], len(b"%PDF-longer-file"))

    def test_document_storage_quota_blocks_upload(self):
        self.as_user(self.engineer)
        with patch("apps.tenants.services._used_storage_mb", return_value=512):
            response = self.api.post("/api/v1/documents/", {"title": "Too much", "file": SimpleUploadedFile("x.pdf", b"%PDF", "application/pdf")}, format="multipart")
        self.assertEqual(response.status_code, 402, response.data)

    def test_deadline_reminders_deduplicate_and_reads_are_personal(self):
        Milestone.all_objects.create(tenant=self.owner, project=self.project, title="Inspection", due_date=self.today + timedelta(days=1))
        self.as_user(self.admin)
        response = self.api.get("/api/v1/notifications/")
        self.assertEqual(response.status_code, 200, response.data)
        reminder = response.data["results"][0]
        self.api.get("/api/v1/notifications/")
        self.assertEqual(Notification.all_objects.filter(event_key__startswith="milestone:").count(), 1)
        self.post("notifications/" + str(reminder["id"]) + "/mark-read/", {}, 200)
        self.assertEqual(self.api.get("/api/v1/notifications/unread-count/").data["unread"], 0)
        self.assertEqual(self.as_user(self.viewer).get("/api/v1/notifications/unread-count/").data["unread"], 1)

    def test_milestone_reopening_clears_completion_date(self):
        milestone = self.post("projects/milestones/", {"project": self.project.pk, "title": "Handover", "due_date": str(self.today), "status": "completed"}, user=self.admin)
        self.assertEqual(milestone["completed_at"], str(self.today))
        response = self.api.patch("/api/v1/projects/milestones/" + str(milestone["id"]) + "/", {"status": "pending"}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertIsNone(response.data["completed_at"])

    def test_tender_requires_documents_and_prevents_early_award(self):
        self.as_user(self.procurement)
        self.post("bidding/", {"title": "New tender", "submission_deadline": (timezone.now() + timedelta(days=5)).isoformat()}, 400)
        response = self.api.post("/api/v1/bidding/", {"title": "New tender", "submission_deadline": (timezone.now() + timedelta(days=5)).isoformat(),
            "boq_file": SimpleUploadedFile("boq.pdf", b"%PDF", "application/pdf"),
            "spec_file": SimpleUploadedFile("spec.pdf", b"%PDF", "application/pdf")}, format="multipart")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertTrue(Notification.all_objects.filter(tenant=self.builder, title="New bid invitation").exists())
        bid = Bid.all_objects.get(pk=response.data["id"])
        proposal = BidProposal.all_objects.create(tenant=self.builder, bid=bid, proposed_price=200)
        response = self.api.post("/api/v1/bidding/" + str(bid.pk) + "/award/", {"proposal_id": proposal.pk,
            "contract_file": SimpleUploadedFile("signed.pdf", b"%PDF", "application/pdf")}, format="multipart")
        self.assertEqual(response.status_code, 409, response.data)

    def test_proposal_privacy_and_closed_deadline_edits(self):
        bid = Bid.all_objects.create(tenant=self.owner, title="Open tender", submission_deadline=timezone.now() + timedelta(days=1))
        own = self.post("bidding/" + str(bid.pk) + "/submit-proposal/", {"proposed_price": "100"}, user=self.contractor)
        competitor = BidProposal.all_objects.create(tenant=self.foreign, bid=bid, proposed_price=80)
        response = self.api.get("/api/v1/bidding/proposals/", {"bid": bid.pk})
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual([item["id"] for item in response.data["results"]], [own["id"]])
        self.assertEqual(self.api.get("/api/v1/bidding/proposals/" + str(competitor.pk) + "/").status_code, 404)

        # The bid owner's list shows the true proposal count across contractors,
        # while a contractor's own view never leaks the competing count.
        self.as_user(self.procurement)
        listed = self.api.get("/api/v1/bidding/")
        self.assertEqual(listed.status_code, 200, listed.data)
        row = next(item for item in listed.data["results"] if item["id"] == bid.pk)
        self.assertEqual(row["proposal_count"], 2)
        self.as_user(self.contractor)
        mine = self.api.get("/api/v1/bidding/")
        row = next(item for item in mine.data["results"] if item["id"] == bid.pk)
        self.assertIsNone(row["proposal_count"])

        self.as_user(self.contractor)
        bid.submission_deadline = timezone.now() - timedelta(seconds=1)
        bid.save()
        response = self.api.patch("/api/v1/bidding/proposals/" + str(own["id"]) + "/", {"proposed_price": "90"}, format="json")
        self.assertEqual(response.status_code, 409, response.data)

    def test_award_creates_active_shared_project_and_checks_consultant(self):
        bid = Bid.all_objects.create(tenant=self.owner, title="Awarded build", submission_deadline=timezone.now() - timedelta(days=1))
        proposal = BidProposal.all_objects.create(tenant=self.builder, bid=bid, proposed_price=200)
        self.as_user(self.procurement)
        path = "/api/v1/bidding/" + str(bid.pk) + "/award/"
        response = self.api.post(path, {"proposal_id": proposal.pk, "consultant_tenant_id": self.foreign.pk,
            "contract_file": SimpleUploadedFile("signed.pdf", b"%PDF", "application/pdf")}, format="multipart")
        self.assertEqual(response.status_code, 400, response.data)
        response = self.api.post(path, {"proposal_id": proposal.pk, "consultant_tenant_id": self.consultancy.pk,
            "contract_file": SimpleUploadedFile("signed.pdf", b"%PDF", "application/pdf")}, format="multipart")
        self.assertEqual(response.status_code, 201, response.data)
        project = Project.all_objects.get(pk=response.data["project"])
        self.assertEqual(project.status, "in_progress")
        self.assertEqual(project.contractor_tenant_id, self.builder.pk)
        self.assertEqual(project.consultant_tenant_id, self.consultancy.pk)

        # An awarded bid gets an approved plan with a default category, so the
        # winning contractor's site engineer can record an expense right away.
        plan = BudgetPlan.all_objects.get(project=project)
        self.assertTrue(plan.is_approved)
        self.assertEqual([c.name for c in BudgetCategory.all_objects.filter(plan=plan)], ["General"])
        self.post("budget/expenses/", {"project": project.pk, "amount": "50",
            "expense_date": str(self.today)}, user=self.engineer)

    def test_expense_without_category_gets_default_category(self):
        # A plan with no categories still accepts an uncategorised expense and
        # gains a default "General" category.
        empty_project = Project.all_objects.create(tenant=self.owner, name="Uncategorised project",
            start_date=self.today, end_date=self.today, status="in_progress",
            contractor_tenant=self.builder, consultant_tenant=self.consultancy, budget_total=500)
        empty_plan = BudgetPlan.all_objects.create(tenant=self.owner, project=empty_project,
            total_amount=500, is_approved=True)
        created = self.post("budget/expenses/", {"project": empty_project.pk, "amount": "50",
            "expense_date": str(self.today)}, user=self.engineer)
        self.assertEqual(created["category_name"], "General")
        self.assertEqual([c.name for c in BudgetCategory.all_objects.filter(plan=empty_plan)], ["General"])

    def test_certificate_full_partial_approval_and_single_disbursement(self):
        cert = self.certificate()
        pk = cert["id"]
        self.post("payments/certificates/" + str(pk) + "/verify/", {"approve": True, "approved_quantities": ["8"]}, 400, self.consultant)
        reviewed = self.post("payments/certificates/" + str(pk) + "/verify/", {"approve": True, "approved_quantities": ["8"], "notes": "Two cubic metres are incomplete."}, 200)
        self.assertEqual(reviewed["approved_amount"], "80.00")
        paid = self.post("payments/certificates/" + str(pk) + "/record-payment/", {"method": "bank_transfer", "reference": "BANK-123"}, 200, self.finance)
        self.assertEqual(paid["status"], "paid")
        self.assertEqual(paid["settlement"]["reference"], "BANK-123")
        self.assertEqual(Expense.all_objects.get(project=self.project).amount, Decimal("80"))
        self.post("payments/certificates/" + str(pk) + "/record-payment/", {}, 409)
        self.assertEqual(Disbursement.all_objects.filter(certificate_id=pk).count(), 1)
        self.assertEqual(len(paid["history"]), 3)

    def test_rejected_certificate_can_be_revised_and_reverified(self):
        cert = self.certificate()
        path = "payments/certificates/" + str(cert["id"]) + "/"
        self.post(path + "verify/", {"approve": False, "notes": "Correct measured quantities."}, 200, self.consultant)
        self.post(path + "resubmit/", {"claimed_amount": "-5"}, 400, self.engineer)
        revised = self.post(path + "resubmit/", {"claimed_amount": "50", "work_items": [{**self.items[0], "quantity": "5"}]}, 200)
        self.assertEqual(revised["status"], "pending_verification")
        self.assertIsNone(revised["verified_at"])
        self.post(path + "verify/", {"approve": True}, 200, self.consultant)

    def test_certificate_rejects_missing_measurements_and_unrelated_tenant(self):
        self.post("payments/certificates/raise/", {"project": self.project.pk, "claimed_amount": "100"}, 400, self.engineer)
        self.post("payments/certificates/raise/", {"project": self.project.pk, "claimed_amount": "90", "work_items": self.items}, 400)
        cert = self.certificate()
        self.assertEqual(self.as_user(self.outsider).get("/api/v1/payments/certificates/" + str(cert["id"]) + "/").status_code, 404)
