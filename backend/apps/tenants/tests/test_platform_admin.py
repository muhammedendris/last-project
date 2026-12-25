from unittest.mock import Mock, patch

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.common.enums import Role, TenantType
from apps.tenants.models import ChapaTransaction, SubscriptionPlan, Tenant
from apps.tenants.services import ensure_plans_seeded, get_or_create_subscription


@override_settings(GEMINI_API_KEY="", OPENAI_API_KEY="")
class PlatformAdministrationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        ensure_plans_seeded()
        cls.admin = User.objects.create_superuser(email="platform@example.test", password="PlatformTest123!", full_name="Platform Admin")
        cls.tenant = Tenant.objects.create(name="Construction Client", tenant_type=TenantType.CLIENT)
        cls.other = Tenant.objects.create(name="Second Client", tenant_type=TenantType.CLIENT)
        cls.owner = User.objects.create_user(email="owner@example.test", password="OwnerTest123!", full_name="Tenant Owner",
                                            tenant=cls.tenant, role=Role.CLIENT_ADMIN)
        cls.member = User.objects.create_user(email="member@example.test", password="MemberTest123!", full_name="Member",
                                             tenant=cls.tenant, role=Role.CLIENT_VIEWER)
        cls.subscription = get_or_create_subscription(cls.tenant)

    def setUp(self):
        self.api = APIClient()
        self.api.force_authenticate(self.admin)

    def patch_user(self, user, **data):
        return self.api.patch(f"/api/v1/platform/users/{user.pk}/", data, format="json")

    def test_new_platform_endpoints_require_super_admin(self):
        for user in (None, self.owner, self.member):
            self.api.force_authenticate(user)
            for path in ("users/", "plans/", "audit/", "system/", "subscriptions/"):
                response = self.api.get("/api/v1/platform/" + path)
                self.assertIn(response.status_code, (401, 403), (path, user))
            self.assertIn(self.patch_user(self.member, role=Role.CLIENT_ADMIN).status_code, (401, 403))

    def test_create_user_enforces_tenant_roles_and_never_exposes_password(self):
        payload = {"email": "new@example.test", "full_name": "New Member", "password": "NewMemberPass123!",
                   "tenant": self.tenant.pk, "role": Role.SITE_ENGINEER}
        response = self.api.post("/api/v1/platform/users/", payload, format="json")
        self.assertEqual(response.status_code, 400)
        payload["role"] = Role.PROCUREMENT_MANAGER
        response = self.api.post("/api/v1/platform/users/", payload, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertNotIn("password", response.data)
        user = User.objects.get(pk=response.data["id"])
        self.assertTrue(user.check_password(payload["password"]))
        log = AuditLog.objects.get(entity="User", entity_id=str(user.pk))
        self.assertNotIn(payload["password"], str(log.details))
        self.assertFalse(user.is_staff)

    def test_can_create_another_platform_admin(self):
        response = self.api.post("/api/v1/platform/users/", {
            "email": "second.admin@example.test", "full_name": "Second Admin", "password": "AnotherAdminPass123!",
            "tenant": None, "role": Role.SUPER_ADMIN,
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        user = User.objects.get(pk=response.data["id"])
        self.assertTrue(user.is_staff and user.is_superuser)
        self.assertIsNone(user.tenant_id)

    def test_case_insensitive_duplicate_email_and_weak_password_rejected(self):
        payload = {"email": "OWNER@example.test", "full_name": "Duplicate", "password": "12345678",
                   "tenant": self.tenant.pk, "role": Role.CLIENT_VIEWER}
        self.assertEqual(self.api.post("/api/v1/platform/users/", payload, format="json").status_code, 400)
        payload["email"] = "weak@example.test"
        self.assertEqual(self.api.post("/api/v1/platform/users/", payload, format="json").status_code, 400)

    def test_tenancy_cannot_be_changed_and_self_cannot_be_disabled(self):
        self.assertEqual(self.patch_user(self.member, tenant=self.other.pk).status_code, 400)
        self.assertEqual(self.patch_user(self.admin, is_active=False).status_code, 400)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)

    def test_last_tenant_admin_cannot_be_disabled_or_demoted(self):
        self.assertEqual(self.patch_user(self.owner, is_active=False).status_code, 400)
        self.assertEqual(self.patch_user(self.owner, role=Role.CLIENT_VIEWER).status_code, 400)
        self.assertEqual(self.patch_user(self.member, role=Role.CLIENT_ADMIN).status_code, 200)
        self.assertEqual(self.patch_user(self.owner, is_active=False).status_code, 200)

    def test_user_creation_and_reactivation_honour_quota(self):
        self.subscription.plan.max_users = 2
        self.subscription.plan.save()
        payload = {"email": "overquota@example.test", "full_name": "Over Quota", "password": "OverQuotaPass123!",
                   "tenant": self.tenant.pk, "role": Role.CLIENT_VIEWER}
        self.assertEqual(self.api.post("/api/v1/platform/users/", payload, format="json").status_code, 402)
        self.assertEqual(self.patch_user(self.member, is_active=False).status_code, 200)
        self.assertEqual(self.api.post("/api/v1/platform/users/", payload, format="json").status_code, 201)
        self.assertEqual(self.patch_user(self.member, is_active=True).status_code, 402)

    def test_disabled_users_tokens_stop_working_immediately(self):
        access = str(RefreshToken.for_user(self.member).access_token)
        self.assertEqual(self.patch_user(self.member, is_active=False).status_code, 200)
        self.api.force_authenticate(None)
        self.api.credentials(HTTP_AUTHORIZATION="Bearer " + access)
        self.assertEqual(self.api.get("/api/v1/auth/me/").status_code, 401)

    def test_user_list_filtering_and_pagination(self):
        response = self.api.get("/api/v1/platform/users/", {"tenant": self.tenant.pk, "page_size": 1})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 2)
        self.assertEqual(len(response.data["results"]), 1)
        response = self.api.get("/api/v1/platform/users/", {"search": "member@example.test"})
        self.assertEqual(response.data["count"], 1)

    def test_plan_edits_persist_across_new_tenant_onboarding(self):
        plan = SubscriptionPlan.objects.get(code="standard")
        response = self.api.patch(f"/api/v1/platform/plans/{plan.pk}/", {
            "name": "Standard Updated", "price_monthly": "1800.00", "max_projects": 12, "is_active": False,
        }, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        get_or_create_subscription(self.other)
        plan.refresh_from_db()
        self.assertEqual(str(plan.price_monthly), "1800.00")
        self.assertEqual(plan.max_projects, 12)
        self.assertFalse(plan.is_active)
        self.assertTrue(AuditLog.objects.filter(entity="SubscriptionPlan", entity_id=str(plan.pk)).exists())
        response = self.api.post(f"/api/v1/platform/tenants/{self.tenant.pk}/assign-plan/", {"plan_code": "standard"})
        self.assertEqual(response.status_code, 400)

    def test_free_plan_and_negative_limits_are_protected(self):
        plan = SubscriptionPlan.objects.get(code="free")
        for data in ({"price_monthly": "1.00"}, {"is_active": False}, {"max_projects": -1}, {"max_users": 0}, {"max_projects": 2147483648}):
            self.assertEqual(self.api.patch(f"/api/v1/platform/plans/{plan.pk}/", data, format="json").status_code, 400)
        self.assertEqual(self.api.delete(f"/api/v1/platform/plans/{plan.pk}/").status_code, 405)

    @override_settings(CHAPA_SECRET_KEY="CHASECK_TEST-test-key")
    @patch("apps.tenants.billing.requests.get")
    def test_retired_tier_honours_verified_existing_checkout(self, verify):
        from apps.tenants import billing
        plan = SubscriptionPlan.objects.get(code="standard")
        txn = ChapaTransaction.objects.create(tenant=self.tenant, plan=plan, tx_ref="platform-pending-payment", amount=1500, currency="ETB")
        response = self.api.patch(f"/api/v1/platform/plans/{plan.pk}/", {"price_monthly": "1800.00", "is_active": False}, format="json")
        self.assertEqual(response.status_code, 200)
        verify.return_value = Mock(status_code=200, json=Mock(return_value={"status": "success", "data": {
            "status": "success", "amount": "1500.00", "currency": "ETB", "reference": "verified-pending-payment",
        }}))
        confirmed = billing.verify_chapa_payment(txn.tx_ref, expected_tenant_id=self.tenant.pk)
        self.assertEqual(confirmed.status, ChapaTransaction.Status.SUCCESS)
        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.plan_id, plan.pk)
        self.assertEqual(self.subscription.status, "active")

    def test_subscription_tracking_includes_tenant_and_supports_filters(self):
        response = self.api.get("/api/v1/platform/subscriptions/", {"search": "Construction", "status": "trialing"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["results"][0]["tenant_name"], self.tenant.name)
        self.assertEqual(self.api.get("/api/v1/platform/subscriptions/", {"status": "canceled"}).data["count"], 0)

    def test_audit_filters_dates_pagination_and_immutability(self):
        for index in range(3):
            AuditLog.objects.create(actor=self.admin, tenant=self.tenant, action="update", entity="Tenant", entity_id=str(index))
        self.patch_user(self.member, role=Role.FINANCE_CONTROLLER)
        response = self.api.get("/api/v1/platform/audit/", {"action": "role_change", "tenant": self.tenant.pk,
                                                         "start_date": timezone.localdate().isoformat()})
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["tenant_name"], self.tenant.name)
        response = self.api.get("/api/v1/platform/audit/", {"page_size": 2})
        self.assertTrue(response.data["next"])
        record_id = response.data["results"][0]["id"]
        self.assertEqual(self.api.delete(f"/api/v1/platform/audit/{record_id}/").status_code, 405)
        self.assertEqual(self.api.patch(f"/api/v1/platform/audit/{record_id}/", {"action": "delete"}).status_code, 405)
        self.assertEqual(self.api.get("/api/v1/platform/audit/", {"start_date": "2026-12-31", "end_date": "2026-01-01"}).status_code, 400)
        self.assertEqual(self.api.get("/api/v1/platform/activity/", {"limit": -1}).status_code, 200)

    def test_system_status_reports_real_checks_without_secrets(self):
        response = self.api.get("/api/v1/platform/system/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "healthy")
        self.assertEqual(response.data["backup"]["status"], "not_monitored")
        self.assertNotIn("SECRET_KEY", str(response.data))
        with patch("django.core.cache.cache.get", side_effect=RuntimeError("secret connection URL")):
            response = self.api.get("/api/v1/platform/system/")
        self.assertEqual(response.data["status"], "degraded")
        self.assertNotIn("secret connection URL", str(response.data))

    def test_suspending_with_active_filter_returns_updated_tenant(self):
        self.subscription.status = "active"
        self.subscription.save()
        response = self.api.post(f"/api/v1/platform/tenants/{self.tenant.pk}/suspend/?status=active", {"reason": "Test"})
        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(response.data["is_active"])
