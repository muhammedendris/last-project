import os
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.common.enums import Role, TenantType
from apps.tenants.models import Tenant


@override_settings(
    ALLOWED_HOSTS=["testserver"],
    SECURE_SSL_REDIRECT=False,
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "bootstrap-tests"}},
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
)
class BootstrapSuperAdminTests(TestCase):
    email = "operator@example.org"
    password = "  Synthetic!Lime72-River  "

    def bootstrap(self, email="", password=""):
        output = StringIO()
        with patch.dict(os.environ, {"SUPERADMIN_EMAIL": email, "SUPERADMIN_PASSWORD": password}):
            call_command("bootstrap_superadmin", stdout=output)
        return output.getvalue()

    def test_created_admin_can_sign_in_using_the_normal_csrf_flow(self):
        output = self.bootstrap(f"  {self.email.upper()}  ", self.password)
        self.assertIn("Super Admin created.", output)
        self.assertNotIn(self.password.strip(), output)
        user = User.objects.get(email=self.email)
        self.assertTrue(user.is_staff and user.is_superuser and user.is_active)
        self.assertIsNone(user.tenant_id)
        self.assertNotEqual(user.password, self.password)

        browser = APIClient(enforce_csrf_checks=True)
        csrf = browser.get("/api/v1/auth/csrf/").data["csrfToken"]
        response = browser.post("/api/v1/auth/login/", {"email": self.email, "password": self.password},
                                format="json", HTTP_X_CSRFTOKEN=csrf)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(browser.get("/api/v1/auth/me/").data["role"], Role.SUPER_ADMIN)

    def test_repeat_deploy_preserves_an_existing_admins_changed_password(self):
        self.bootstrap(self.email, self.password)
        user = User.objects.get()
        user.set_password("Other!Synthetic-Sun93")
        user.save(update_fields=["password"])
        changed_hash = user.password

        output = self.bootstrap(self.email.upper(), self.password)
        self.assertIn("Super Admin password mismatch", output)
        self.assertNotIn(self.password.strip(), output)
        self.assertEqual(User.objects.get().password, changed_hash)

    def test_reports_matching_credentials_without_touching_the_password(self):
        self.bootstrap(self.email, self.password)
        original_hash = User.objects.get().password
        output = self.bootstrap(self.email, self.password)
        self.assertIn("Super Admin ready", output)
        self.assertNotIn(self.password.strip(), output)
        self.assertEqual(User.objects.get().password, original_hash)

    def test_refuses_to_replace_a_tenant_user(self):
        tenant = Tenant.objects.create(name="Example Org", tenant_type=TenantType.CLIENT)
        member = User.objects.create_user(self.email.upper(), "Prior!Synthetic72", full_name="Member",
                                          tenant=tenant, role=Role.CLIENT_ADMIN)
        original_hash = member.password
        with self.assertRaisesMessage(CommandError, "no account was changed"):
            self.bootstrap(self.email, self.password)
        member.refresh_from_db()
        self.assertEqual(User.objects.count(), 1)
        self.assertEqual(member.password, original_hash)
        self.assertEqual(member.role, Role.CLIENT_ADMIN)
        self.assertEqual(member.tenant_id, tenant.pk)
        self.assertFalse(member.is_superuser)

    def test_does_not_reactivate_a_disabled_admin(self):
        self.bootstrap(self.email, self.password)
        User.objects.update(is_active=False)
        with self.assertRaises(CommandError):
            self.bootstrap(self.email, self.password)
        self.assertFalse(User.objects.get().is_active)

    def test_unconfigured_is_optional_but_partial_configuration_is_an_error(self):
        with self.assertNumQueries(0):
            self.assertIn("Super Admin setup skipped", self.bootstrap())
            for email, password in [(self.email, ""), ("", self.password)]:
                with self.assertRaisesMessage(CommandError, "Set both"):
                    self.bootstrap(email, password)

    def test_rejects_invalid_email_and_weak_password_without_disclosing_credentials(self):
        for email, password in [("invalid-address", self.password), (self.email, "12345")]:
            with self.subTest(email=email), self.assertRaises(CommandError) as failure:
                self.bootstrap(email, password)
            self.assertNotIn(password.strip(), str(failure.exception))
        self.assertFalse(User.objects.exists())
