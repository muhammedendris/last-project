from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.common.enums import Role, TenantType
from apps.tenants.models import Tenant


class OrganisationProfileTests(TestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(
            name="Atlas Developments",
            tenant_type=TenantType.CLIENT,
            contact_email="info@atlas.test",
        )
        self.admin = User.objects.create_user(
            email="admin@atlas.test",
            password="StrongPass123!",
            full_name="Atlas Admin",
            role=Role.CLIENT_ADMIN,
            tenant=self.tenant,
        )
        self.member = User.objects.create_user(
            email="viewer@atlas.test",
            password="StrongPass123!",
            full_name="Atlas Viewer",
            role=Role.CLIENT_VIEWER,
            tenant=self.tenant,
        )
        self.api = APIClient()

    def test_tenant_admin_can_rename_organisation(self):
        self.api.force_authenticate(self.admin)

        response = self.api.patch(
            "/api/v1/tenants/me/",
            {"name": "Atlas Group", "phone": "0911111111"},
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.tenant.refresh_from_db()
        self.assertEqual(self.tenant.name, "Atlas Group")
        self.assertEqual(self.tenant.phone, "0911111111")

    def test_duplicate_organisation_name_is_rejected(self):
        Tenant.objects.create(name="Builder Co", tenant_type=TenantType.CONTRACTOR)
        self.api.force_authenticate(self.admin)

        response = self.api.patch(
            "/api/v1/tenants/me/", {"name": "builder co"}, format="json"
        )

        self.assertEqual(response.status_code, 400)
        self.tenant.refresh_from_db()
        self.assertEqual(self.tenant.name, "Atlas Developments")

    def test_non_admin_cannot_rename_organisation(self):
        self.api.force_authenticate(self.member)

        response = self.api.patch(
            "/api/v1/tenants/me/", {"name": "Hijacked"}, format="json"
        )

        self.assertEqual(response.status_code, 403)
        self.tenant.refresh_from_db()
        self.assertEqual(self.tenant.name, "Atlas Developments")

    def test_platform_controlled_fields_cannot_be_changed(self):
        self.api.force_authenticate(self.admin)

        response = self.api.patch(
            "/api/v1/tenants/me/",
            {"name": "Atlas Group", "tenant_type": "contractor", "is_active": False},
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.tenant.refresh_from_db()
        self.assertEqual(self.tenant.name, "Atlas Group")
        self.assertEqual(self.tenant.tenant_type, TenantType.CLIENT)
        self.assertTrue(self.tenant.is_active)

    def test_admin_can_read_own_organisation(self):
        self.api.force_authenticate(self.admin)

        response = self.api.get("/api/v1/tenants/me/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["name"], "Atlas Developments")
        self.assertEqual(response.data["contact_email"], "info@atlas.test")
