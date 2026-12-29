from datetime import date, timedelta
from decimal import Decimal
import tempfile
from urllib.parse import urlparse

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.common.enums import Role, TenantType
from apps.projects.constants import ProjectStatus
from apps.projects.models import Project
from apps.tenants.models import ConsultantProfile, Tenant


class ConsultantDiscoveryAndAssignmentTests(TestCase):
    def setUp(self):
        self.client_tenant = Tenant.objects.create(
            name="Atlas Developments",
            tenant_type=TenantType.CLIENT,
        )
        self.client_user = User.objects.create_user(
            email="admin@atlas.test",
            password="StrongPass123!",
            full_name="Atlas Admin",
            role=Role.CLIENT_ADMIN,
            tenant=self.client_tenant,
        )
        self.consultant_tenant = Tenant.objects.create(
            name="North Star Consulting",
            tenant_type=TenantType.CONSULTANT,
            contact_email="hello@northstar.test",
            address="Suva",
        )
        self.profile = ConsultantProfile.objects.get(tenant=self.consultant_tenant)
        self.profile.specialization = "Structural Engineering"
        self.profile.years_of_experience = 12
        self.profile.license_number = "CONS-1200"
        self.profile.bio = "Structural review and construction supervision."
        self.profile.average_rating = Decimal("4.70")
        self.profile.save()

        self.api = APIClient()
        self.api.force_authenticate(self.client_user)

    def test_client_can_filter_consultant_profiles(self):
        response = self.api.get(
            "/api/v1/consultants/",
            {
                "specialization": "structural",
                "min_experience": 10,
                "min_rating": 4.5,
                "location": "suva",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        row = response.data["results"][0]
        self.assertEqual(row["tenant_id"], self.consultant_tenant.id)
        self.assertEqual(row["specialization"], "Structural Engineering")
        self.assertEqual(row["license_number"], "CONS-1200")

    def test_inactive_consultants_are_not_discoverable(self):
        self.consultant_tenant.is_active = False
        self.consultant_tenant.save(update_fields=["is_active"])

        response = self.api.get("/api/v1/consultants/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 0)

    def test_non_client_tenant_cannot_browse_directory(self):
        contractor = Tenant.objects.create(
            name="Builder Co",
            tenant_type=TenantType.CONTRACTOR,
        )
        contractor_user = User.objects.create_user(
            email="admin@builder.test",
            password="StrongPass123!",
            full_name="Builder Admin",
            role=Role.CONTRACTOR_ADMIN,
            tenant=contractor,
        )
        self.api.force_authenticate(contractor_user)

        response = self.api.get("/api/v1/consultants/")

        self.assertEqual(response.status_code, 403)

    def test_client_can_assign_profile_tenant_to_active_project(self):
        project = Project.all_objects.create(
            tenant=self.client_tenant,
            name="Harbour Offices",
            start_date=date.today(),
            end_date=date.today() + timedelta(days=120),
            status=ProjectStatus.IN_PROGRESS,
        )

        response = self.api.patch(
            f"/api/v1/projects/{project.id}/assign-consultant/",
            {"consultant_tenant": self.consultant_tenant.id},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        project.refresh_from_db()
        self.assertEqual(project.consultant_tenant_id, self.consultant_tenant.id)
        self.assertEqual(response.data["consultant_tenant_name"], "North Star Consulting")

    def test_completed_project_rejects_new_assignment(self):
        project = Project.all_objects.create(
            tenant=self.client_tenant,
            name="Completed Tower",
            start_date=date.today() - timedelta(days=120),
            end_date=date.today() - timedelta(days=1),
            status=ProjectStatus.COMPLETED,
        )

        response = self.api.patch(
            f"/api/v1/projects/{project.id}/assign-consultant/",
            {"consultant_tenant": self.consultant_tenant.id},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        project.refresh_from_db()
        self.assertIsNone(project.consultant_tenant_id)


class ConsultantProfileUploadTests(TestCase):
    def setUp(self):
        media_dir = tempfile.TemporaryDirectory()
        self.addCleanup(media_dir.cleanup)
        self.media_override = override_settings(MEDIA_ROOT=media_dir.name)
        self.media_override.enable()
        self.addCleanup(self.media_override.disable)

        self.client_tenant = Tenant.objects.create(
            name="Atlas Developments", tenant_type=TenantType.CLIENT
        )
        self.client_user = User.objects.create_user(
            email="admin@atlas.test",
            password="StrongPass123!",
            full_name="Atlas Admin",
            role=Role.CLIENT_ADMIN,
            tenant=self.client_tenant,
        )
        self.consultant_tenant = Tenant.objects.create(
            name="North Star Consulting", tenant_type=TenantType.CONSULTANT
        )
        self.consultant_user = User.objects.create_user(
            email="consultant@northstar.test",
            password="StrongPass123!",
            full_name="North Star Consultant",
            role=Role.CONSULTANT,
            tenant=self.consultant_tenant,
        )
        self.api = APIClient()

    def _pdf(self, name):
        return SimpleUploadedFile(name, b"%PDF-1.4 test content", content_type="application/pdf")

    def test_consultant_can_upload_documents_and_client_can_view_them(self):
        self.api.force_authenticate(self.consultant_user)

        response = self.api.get("/api/v1/consultants/me/")
        self.assertEqual(response.status_code, 200)

        response = self.api.patch(
            "/api/v1/consultants/me/",
            {
                "specialization": "Structural Engineering",
                "years_of_experience": 8,
                "license_number": "CONS-1200",
                "bio": "Bridges and high-rise supervision.",
                "cv_file": self._pdf("cv.pdf"),
                "experience_file": self._pdf("experience.pdf"),
                "license_file": self._pdf("license.pdf"),
            },
            format="multipart",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertIn("cv_url", response.data)
        self.assertIn("experience_url", response.data)
        self.assertIn("license_url", response.data)
        self.assertIsNotNone(response.data["cv_url"])
        self.assertIsNotNone(response.data["experience_url"])
        self.assertIsNotNone(response.data["license_url"])

        # A Client sees the uploaded documents in the directory.
        self.api.force_authenticate(self.client_user)
        listing = self.api.get("/api/v1/consultants/")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.data["count"], 1)
        row = listing.data["results"][0]
        self.assertEqual(row["cv_url"], response.data["cv_url"])
        self.assertEqual(row["experience_url"], response.data["experience_url"])
        self.assertEqual(row["license_url"], response.data["license_url"])

        # The Client can download each file through the private media endpoint.
        for key in ("cv_url", "experience_url", "license_url"):
            path = urlparse(row[key]).path
            download = self.api.get(path)
            self.assertEqual(download.status_code, 200, key)

        # A different organisation cannot download the consultant's documents.
        contractor = Tenant.objects.create(
            name="Builder Co", tenant_type=TenantType.CONTRACTOR
        )
        contractor_user = User.objects.create_user(
            email="admin@builder.test",
            password="StrongPass123!",
            full_name="Builder Admin",
            role=Role.CONTRACTOR_ADMIN,
            tenant=contractor,
        )
        self.api.force_authenticate(contractor_user)
        path = urlparse(row["cv_url"]).path
        self.assertEqual(self.api.get(path).status_code, 404)

    def test_non_consultant_cannot_use_profile_endpoint(self):
        self.api.force_authenticate(self.client_user)

        response = self.api.get("/api/v1/consultants/me/")

        self.assertEqual(response.status_code, 403)

    def test_consultant_upload_rejects_oversized_file(self):
        self.api.force_authenticate(self.consultant_user)
        oversized = SimpleUploadedFile(
            "big.pdf", b"x" * (11 * 1024 * 1024), content_type="application/pdf"
        )

        response = self.api.patch(
            "/api/v1/consultants/me/", {"cv_file": oversized}, format="multipart"
        )

        self.assertEqual(response.status_code, 400)
