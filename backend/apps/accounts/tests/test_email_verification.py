"""Exercise signup through Django's SMTP backend without sending external mail."""
import re
import smtplib
from email import policy
from email.parser import BytesParser
from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts import otp
from apps.accounts.models import User


@override_settings(
    DEBUG=False,
    SECURE_SSL_REDIRECT=False,
    ALLOWED_HOSTS=["testserver"],
    EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend",
    EMAIL_HOST="smtp.example.com",
    EMAIL_PORT=465,
    EMAIL_USE_SSL=True,
    EMAIL_USE_TLS=False,
    EMAIL_HOST_USER="verification@example.com",
    EMAIL_HOST_PASSWORD="test-password",
    DEFAULT_FROM_EMAIL="verification@example.com",
    CACHES={"default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "email-verification-tests",
    }},
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
)
class SignupEmailTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        smtp_patch = patch("django.core.mail.backends.smtp.smtplib.SMTP_SSL")
        self.smtp_factory = smtp_patch.start()
        self.addCleanup(smtp_patch.stop)
        self.smtp = self.smtp_factory.return_value
        self.smtp.sendmail.return_value = {}
        self.client = APIClient()
        self.details = {
            "organization_name": "Verification Test Organisation",
            "tenant_type": "client",
            "full_name": "Verification Test User",
            "email": "signup@example.com",
            "password": "SecureSignup928!",
            "password_confirm": "SecureSignup928!",
        }

    def register(self):
        return self.client.post("/api/v1/auth/register/", self.details, format="json")

    def emailed_code(self):
        sender, recipients, raw = self.smtp.sendmail.call_args.args
        self.assertEqual(sender, "verification@example.com")
        self.assertEqual(recipients, [self.details["email"]])
        message = BytesParser(policy=policy.default).parsebytes(raw)
        self.assertEqual(message["Subject"], "Verify your WCPMS account")
        self.assertIsNotNone(message.get_body(preferencelist=("html",)))
        body = message.get_body(preferencelist=("plain",)).get_content()
        return re.search(r"Your code: (\d{6})", body).group(1)

    def verify(self, code):
        return self.client.post("/api/v1/auth/register/verify/", {
            "email": self.details["email"], "code": code,
        }, format="json")

    def test_email_contains_code_and_account_is_created_only_after_verification(self):
        response = self.register()
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["delivered"])
        self.assertNotIn("dev_code", response.data)
        self.smtp.login.assert_called_once_with("verification@example.com", "test-password")
        self.assertFalse(User.objects.filter(email=self.details["email"]).exists())
        code = self.emailed_code()
        self.assertEqual(self.verify(code).status_code, 201)
        user = User.objects.get(email=self.details["email"])
        self.assertEqual(user.tenant.name, self.details["organization_name"])
        self.assertEqual(user.role, "client_admin")
        self.assertEqual(self.verify(code).status_code, 400)

    def test_resend_emails_a_new_code_and_preserves_registration(self):
        with patch("apps.accounts.otp.secrets.randbelow", side_effect=[123456, 654321]):
            self.assertEqual(self.register().status_code, 200)
            original = self.emailed_code()
            cooldown = self.client.post("/api/v1/auth/register/resend/", {
                "email": self.details["email"],
            }, format="json")
            self.assertEqual(cooldown.status_code, 429)
            cache.delete(otp._cooldown_key(otp.SIGNUP, self.details["email"]))
            response = self.client.post("/api/v1/auth/register/resend/", {
                "email": self.details["email"],
            }, format="json")
        self.assertTrue(response.data["delivered"])
        new_code = self.emailed_code()
        self.assertNotEqual(original, new_code)
        self.assertEqual(self.verify(original).status_code, 400)
        self.assertEqual(self.verify(new_code).status_code, 201)

    def test_smtp_rejection_reports_failure_and_can_be_retried(self):
        self.smtp.sendmail.side_effect = smtplib.SMTPRecipientsRefused({
            self.details["email"]: (550, b"Recipient refused"),
        })
        with self.assertLogs("wcpms", level="ERROR"):
            response = self.register()
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["delivered"])
        self.assertNotIn("dev_code", response.data)
        self.assertFalse(User.objects.filter(email=self.details["email"]).exists())
        self.assertTrue(otp.has_pending(otp.SIGNUP, self.details["email"]))
        self.smtp.sendmail.side_effect = None
        cache.delete(otp._cooldown_key(otp.SIGNUP, self.details["email"]))
        resent = self.client.post("/api/v1/auth/register/resend/", {
            "email": self.details["email"],
        }, format="json")
        self.assertTrue(resent.data["delivered"])
        self.assertEqual(self.verify(self.emailed_code()).status_code, 201)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", DEBUG=True)
    def test_local_mail_backend_does_not_claim_delivery(self):
        with self.assertLogs("wcpms", level="WARNING"):
            response = self.register()
        self.assertFalse(response.data["delivered"])
        self.smtp.sendmail.assert_not_called()
        self.assertEqual(self.verify(response.data["dev_code"]).status_code, 201)

    def test_zero_messages_sent_is_reported_as_failure(self):
        with patch("apps.accounts.otp.EmailMultiAlternatives.send", return_value=0):
            with self.assertLogs("wcpms", level="ERROR"):
                response = self.register()
        self.assertFalse(response.data["delivered"])
        self.assertFalse(User.objects.filter(email=self.details["email"]).exists())
