from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.budget.models import BudgetCategory, BudgetPlan, Expense
from apps.common.enums import Role, TenantType
from apps.common.tenant_context import tenant_context
from apps.materials.models import Material, MaterialMovement, MovementType
from apps.projects.constants import ProjectStatus
from apps.projects.models import Project
from apps.recommendations import services, similarity
from apps.tenants.models import Tenant
from apps.workforce.models import Attendance, AttendanceStatus, ProjectAssignment, Worker


@override_settings(GEMINI_API_KEY="", OPENAI_API_KEY="")
class RecommendationEngineTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.today = timezone.localdate()
        cls.tenant = Tenant.objects.create(name="Client", tenant_type=TenantType.CLIENT)
        cls.other = Tenant.objects.create(name="Contractor", tenant_type=TenantType.CONTRACTOR)
        cls.user = User.objects.create_user(email="client@rec.test", full_name="Client Admin", password="TestPassword123!", role=Role.CLIENT_ADMIN, tenant=cls.tenant)
        cls.contractor = User.objects.create_user(email="contractor@rec.test", full_name="Contractor Admin", password="TestPassword123!", role=Role.CONTRACTOR_ADMIN, tenant=cls.other)
        cls.project = Project.all_objects.create(tenant=cls.tenant, name="Current build", status=ProjectStatus.IN_PROGRESS,
            budget_total=1000, start_date=cls.today - timedelta(days=30), end_date=cls.today + timedelta(days=60))

    def setUp(self):
        self.api = APIClient()
        self.api.force_authenticate(self.user)

    def feed(self, **params):
        response = self.api.get("/api/v1/recommendations/", {"include_ai": "false", **params})
        self.assertEqual(response.status_code, 200, response.data)
        return response.data

    def material(self, name="Cement", **kwargs):
        return Material.all_objects.create(tenant=self.tenant, name=name, unit="bag", balance=kwargs.pop("balance", 5), min_threshold=10, **kwargs)

    def budget(self, amount=1000, spent=850):
        plan = BudgetPlan.all_objects.create(tenant=self.tenant, project=self.project, total_amount=amount)
        category = BudgetCategory.all_objects.create(tenant=self.tenant, plan=plan, name="Concrete", planned_amount=amount)
        Expense.all_objects.create(tenant=self.tenant, project=self.project, category=category, amount=spent, expense_date=self.today)
        return category

    def worker(self, name="Worker", tenant=None, project=None, days=10):
        worker = Worker.all_objects.create(tenant=tenant or self.tenant, full_name=name)
        ProjectAssignment.all_objects.create(tenant=tenant or self.tenant, worker=worker, project=project or self.project,
            assigned_date=self.today - timedelta(days=days))
        return worker

    def attendance(self, worker, offset, status=AttendanceStatus.PRESENT, project=None):
        return Attendance.all_objects.create(tenant_id=worker.tenant_id, worker=worker, project=project or self.project,
            date=self.today - timedelta(days=offset), status=status)

    def test_dashboard_contains_category_and_rest_alerts(self):
        category = self.budget()
        worker = self.worker()
        for offset in range(7):
            self.attendance(worker, offset)
        cards = self.feed()["results"]
        self.assertTrue(any(card.get("data", {}).get("category_id") == category.id for card in cards))
        self.assertTrue(any(card.get("data", {}).get("worker_id") == worker.id for card in cards))

    def test_critical_stock_is_prioritized_before_pagination(self):
        for index in range(15):
            self.material(name=f"Material {index}")
        self.material(name="Zero stock", balance=0)
        first = self.feed(type="material", limit=3)
        second = self.feed(type="material", limit=3, offset=3)
        self.assertEqual(first["count"], 16)
        self.assertTrue(first["has_more"])
        self.assertEqual(first["results"][0]["severity"], "critical")
        self.assertEqual(first["summary"]["by_severity"], {"info": 0, "warning": 15, "critical": 1})
        self.assertFalse({c["id"] for c in first["results"]} & {c["id"] for c in second["results"]})
        self.assertEqual(len(self.feed(type="material", severity="critical")["results"]), 1)

    def test_rules_use_user_tenant_even_when_ambient_context_differs(self):
        self.material()
        Material.all_objects.create(tenant=self.other, name="Private material", unit="kg", balance=0, min_threshold=10)
        with tenant_context(self.other.id):
            cards = services.recommendations_for(self.user, rec_type="material", include_ai=False)
        self.assertEqual(len(cards), 1)
        self.assertEqual(cards[0]["title"], "Reorder Cement")

    def test_inaccessible_project_is_rejected(self):
        hidden = Project.all_objects.create(tenant=self.other, name="Private project", start_date=self.today, end_date=self.today)
        for key in ("project", "project_id"):
            response = self.api.get("/api/v1/recommendations/", {key: hidden.id})
            self.assertEqual(response.status_code, 403)
        response = self.api.get("/api/v1/recommendations/budget-reference/", {"exclude_project": hidden.id})
        self.assertEqual(response.status_code, 403)

    def test_shared_project_uses_only_collaborators_own_operational_data(self):
        self.project.contractor_tenant = self.other
        self.project.save()
        self.budget()
        worker = self.worker("Contractor worker", tenant=self.other)
        for offset in range(7):
            self.attendance(worker, offset)
        self.api.force_authenticate(self.contractor)
        cards = self.feed(project=self.project.id)["results"]
        self.assertTrue(any(c.get("data", {}).get("worker_id") == worker.id for c in cards))
        self.assertFalse(any(c["type"] == "budget" for c in cards))

    def test_project_suppliers_use_central_store_purchase_history(self):
        material = self.material()
        MaterialMovement.all_objects.create(tenant=self.tenant, material=material, movement_type=MovementType.STOCK_OUT, quantity=1, project=self.project)
        for supplier, cost in (("Affordable", 80), ("Affordable", 80), ("Expensive", 120), ("Expensive", 120)):
            MaterialMovement.all_objects.create(tenant=self.tenant, material=material, movement_type=MovementType.STOCK_IN,
                quantity=10, unit_cost=cost, supplier=supplier)
        cards = self.feed(type="supplier", project=self.project.id)["results"]
        self.assertEqual(len(cards), 1)
        self.assertEqual(cards[0]["data"]["supplier"], "Affordable")
        self.assertEqual(cards[0]["data"]["saving_percent"], 20)
        self.assertTrue(cards[0]["data"]["proven"])

    def test_suppliers_with_single_purchase_are_still_compared(self):
        material = self.material()
        for supplier, cost in (("Alpha Supplies", 80), ("Beta Traders", 120)):
            MaterialMovement.all_objects.create(tenant=self.tenant, material=material, movement_type=MovementType.STOCK_IN,
                quantity=10, unit_cost=cost, supplier=supplier)
        cards = self.feed(type="supplier")["results"]
        self.assertEqual(len(cards), 1)
        self.assertEqual(cards[0]["data"]["supplier"], "Alpha Supplies")
        self.assertFalse(cards[0]["data"]["proven"])
        self.assertEqual(len(cards[0]["data"]["alternatives"]), 2)
        self.assertIn("1 recorded purchase", cards[0]["message"])

    def test_supplier_names_merge_case_and_whitespace_variants(self):
        material = self.material()
        for supplier, cost in (("Abay Trading", 80), (" abay trading ", 82), ("Other Supplier", 120), ("Other Supplier", 125)):
            MaterialMovement.all_objects.create(tenant=self.tenant, material=material, movement_type=MovementType.STOCK_IN,
                quantity=10, unit_cost=cost, supplier=supplier)
        cards = self.feed(type="supplier")["results"]
        self.assertEqual(len(cards), 1)
        self.assertEqual(cards[0]["data"]["purchases"], 2)
        self.assertEqual(cards[0]["data"]["alternatives"][0]["supplier"].strip().lower(), "abay trading")

    def test_suppliers_without_unit_cost_get_a_data_needed_card(self):
        material = self.material()
        for supplier in ("Alpha Supplies", "Beta Traders"):
            MaterialMovement.all_objects.create(tenant=self.tenant, material=material, movement_type=MovementType.STOCK_IN,
                quantity=10, supplier=supplier)
        cards = self.feed(type="supplier")["results"]
        self.assertEqual(len(cards), 1)
        self.assertIn("Supplier prices needed", cards[0]["title"])
        self.assertEqual(cards[0]["data"]["supplier_count"], 2)

    def test_zero_cost_and_unproven_suppliers_are_not_recommended(self):
        material = self.material()
        for supplier, cost in (("Free", 0), ("Free", 0), ("One purchase", 20), ("Proven", 100), ("Proven", 100)):
            MaterialMovement.all_objects.create(tenant=self.tenant, material=material, movement_type=MovementType.STOCK_IN, quantity=10, unit_cost=cost, supplier=supplier)
        self.assertEqual(self.feed(type="supplier")["results"], [])

    def test_missing_attendance_is_not_absence_and_future_days_are_excluded(self):
        missing = self.worker("Missing records")
        recorded = self.worker("Recorded absence")
        for offset in range(7):
            self.attendance(recorded, offset, AttendanceStatus.ABSENT)
        for offset in range(-7, 0):
            self.attendance(recorded, offset)
        cards = self.feed(type="workforce")["results"]
        utilization = next(c for c in cards if c["title"] == "Underutilized this week")
        self.assertEqual(utilization["data"]["worker_ids"], [recorded.id])
        self.assertNotIn(missing.id, utilization["data"]["worker_ids"])

    def test_multiple_sites_on_same_day_count_once(self):
        second = Project.all_objects.create(tenant=self.tenant, name="Second build", status=ProjectStatus.IN_PROGRESS,
            start_date=self.today, end_date=self.today)
        worker = self.worker()
        for offset in range(7):
            self.attendance(worker, offset, AttendanceStatus.PRESENT if offset < 2 else AttendanceStatus.ABSENT)
            if offset < 2:
                self.attendance(worker, offset, project=second)
        cards = self.feed(type="workforce")["results"]
        self.assertTrue(any(c["title"] == "Underutilized this week" for c in cards))

    def test_consecutive_work_across_sites_still_requires_rest(self):
        second = Project.all_objects.create(tenant=self.tenant, name="Second site", status=ProjectStatus.IN_PROGRESS,
            start_date=self.today, end_date=self.today)
        worker = self.worker()
        for offset in range(7):
            self.attendance(worker, offset, project=self.project if offset % 2 else second)
        cards = self.feed(type="workforce")["results"]
        rest = [c for c in cards if c["title"] == "Workforce Alert"]
        self.assertEqual(len(rest), 1)
        self.assertEqual(rest[0]["data"]["consecutive_present_days"], 7)

    def test_exact_budget_is_not_an_overrun_and_closed_projects_are_excluded(self):
        self.budget(spent=1000)
        cards = self.feed(type="budget")["results"]
        self.assertTrue(cards)
        self.assertFalse(any(c["severity"] == "critical" for c in cards))
        self.project.status = ProjectStatus.CLOSED
        self.project.save()
        cards = self.feed(type="budget", project=self.project.id)["results"]
        self.assertEqual(cards, [])

    def test_optional_ai_does_not_block_operational_feed(self):
        with patch("apps.recommendations.ai.generate_ai_insights") as provider:
            self.feed()
            provider.assert_not_called()

    @override_settings(GEMINI_API_KEY="test-key")
    def test_ai_feed_reports_status_when_provider_fails(self):
        from apps.recommendations.ai import _ProviderError
        self.material(balance=0)
        with patch("apps.recommendations.ai._call_gemini", side_effect=_ProviderError(503, "overloaded", reason="provider_error")):
            response = self.feed(type="ai")
        self.assertGreaterEqual(response["count"], 1)
        self.assertTrue(all(card["type"] == "ai" for card in response["results"]))
        status = response["ai_status"]
        self.assertTrue(status["available"])
        self.assertEqual(status["reason"], "fallback")
        self.assertIn("locally generated", status["message"])

    @override_settings(GEMINI_API_KEY="test-key")
    def test_ai_feed_status_for_model_not_found_uses_fallback(self):
        from apps.recommendations.ai import _ProviderError
        with patch("apps.recommendations.ai._call_gemini", side_effect=_ProviderError(404, "model gone", reason="model_not_found")):
            response = self.feed(type="ai")
        self.assertGreaterEqual(response["count"], 1)
        self.assertEqual(response["ai_status"]["reason"], "fallback")

    @override_settings(GEMINI_API_KEY="test-key")
    def test_ai_feed_returns_insights_and_ok_status(self):
        payload = '{"insights": [{"title": "Watch cement spend", "message": "Cement is 20% over plan.", "severity": "warning"}]}'
        with patch("apps.recommendations.ai._call_gemini", return_value=(payload, "STOP")):
            response = self.feed(type="ai")
        self.assertEqual(response["count"], 1)
        self.assertEqual(response["results"][0]["type"], "ai")
        self.assertTrue(response["ai_status"]["ok"])
        self.assertEqual(response["ai_status"]["reason"], "ok")

    @override_settings(GEMINI_API_KEY="test-key")
    def test_gemini_tries_next_model_candidate_after_503(self):
        from apps.recommendations.ai import _ProviderError, _call_gemini
        payload = {"candidates": [{"content": {"parts": [{"text": '{"insights": [{"title": "T", "message": "M"}]}'}]}, "finishReason": "STOP"}]}
        with patch("apps.recommendations.ai._gemini_model_candidates",
                   return_value=["gemini-flash-latest", "gemini-2.5-flash"]), \
             patch("apps.recommendations.ai._gemini_post",
                   side_effect=[_ProviderError(503, "busy", reason="provider_error"), payload]) as post:
            text, finish = _call_gemini({"projects_total": 1}, "test-key", "gemini-flash-latest")
        self.assertEqual(post.call_count, 2)
        self.assertIn("insights", text)
        self.assertEqual(finish, "STOP")

    def test_ai_status_reports_no_provider_when_key_missing(self):
        from apps.recommendations import ai
        with override_settings(GEMINI_API_KEY="", OPENAI_API_KEY=""):
            status = ai.last_ai_status(self.user)
        self.assertFalse(status["available"])
        self.assertEqual(status["reason"], "no_provider")

    def test_filters_validation_and_authentication(self):
        for params in ({"type": "unknown"}, {"severity": "bad"}, {"limit": 0}, {"limit": 101}, {"offset": -1}, {"project": 1, "project_id": 2}):
            response = self.api.get("/api/v1/recommendations/", params)
            self.assertEqual(response.status_code, 400, params)
        self.api.force_authenticate(None)
        self.assertIn(self.api.get("/api/v1/recommendations/").status_code, (401, 403))

    def test_budget_reference_excludes_zero_budgets_and_unknown_draft_scope(self):
        for name, budget in (("Known budget", 2000), ("No budget", 0)):
            Project.all_objects.create(tenant=self.tenant, name=name, status=ProjectStatus.COMPLETED, budget_total=budget,
                start_date=self.today, end_date=self.today)
        card = services.budget_reference(self.user)
        self.assertEqual(card["data"]["estimate"], 2000)
        self.assertEqual(card["data"]["sample_size"], 1)
        self.assertIsNone(similarity.draft_features()["scope"])
        self.assertEqual(similarity.similar_projects(self.user), [])

    def test_phase_two_activates_at_fifty_visible_completed_projects(self):
        projects = [Project(tenant=self.tenant, name=f"Completed {i}", status=ProjectStatus.COMPLETED, budget_total=1000 + i,
            location="Dessie", start_date=self.today, end_date=self.today + timedelta(days=90)) for i in range(49)]
        Project.all_objects.bulk_create(projects)
        self.assertFalse(similarity.phase2_active(self.user))
        Project.all_objects.create(tenant=self.other, name="Private completed", status=ProjectStatus.COMPLETED,
            budget_total=100000, start_date=self.today, end_date=self.today)
        self.assertFalse(similarity.phase2_active(self.user))
        Project.all_objects.create(tenant=self.tenant, name="Fiftieth", status=ProjectStatus.COMPLETED, budget_total=1000,
            location="Dessie", start_date=self.today, end_date=self.today + timedelta(days=90))
        response = self.api.get("/api/v1/recommendations/budget-reference/", {"budget": "1000.00", "location": "Dessie"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["phase"], 2)
        self.assertEqual(response.data["result"]["data"]["phase"], 2)
        self.assertEqual(response.data["result"]["data"]["sample_size"], 5)
        self.assertNotIn("Private completed", [p["name"] for p in response.data["result"]["data"]["comparables"]])

    def test_empty_portfolio_and_user_without_tenant(self):
        self.api.force_authenticate(self.contractor)
        self.assertEqual(self.feed()["results"], [])
        admin = User.objects.create_user(email="platform@rec.test", full_name="Platform Admin", password="TestPassword123!", role=Role.SUPER_ADMIN)
        self.api.force_authenticate(admin)
        self.assertEqual(self.feed()["results"], [])
