"""Exercise signup through SMTP and HTTPS without sending external mail."""
import json
import re
import smtplib
from email import policy
from email.parser import BytesParser
from unittest.mock import patch

from django.conf import settings
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts import otp
from apps.accounts.models import User


RESEND_SETTINGS = {
    "EMAIL_BACKEND": "anymail.backends.resend.EmailBackend",
    "ANYMAIL": {"RESEND_API_KEY": "test-sending-key", "REQUESTS_TIMEOUT": 5},
}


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

    def emailed_code(self, smtp=None):
        connection = self.smtp if smtp is None else smtp
        sender, recipients, raw = connection.sendmail.call_args.args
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

    @override_settings(
        EMAIL_HOST="smtp-relay.brevo.com", EMAIL_PORT=587,
        EMAIL_USE_SSL=False, EMAIL_USE_TLS=True,
        EMAIL_HOST_USER="fixture-relay@smtp-brevo.com", EMAIL_HOST_PASSWORD="test-only-smtp-key",
    )
    @patch("django.core.mail.backends.smtp.smtplib.SMTP")
    def test_brevo_relay_authenticates_after_starttls_and_sends_from_verified_sender(self, relay):
        smtp = relay.return_value
        smtp.sendmail.return_value = {}
        response = self.register()
        self.assertTrue(response.data["delivered"])
        self.assertNotIn("dev_code", response.data)
        self.assertEqual(relay.call_args.args[:2], ("smtp-relay.brevo.com", 587))
        self.assertEqual([call[0] for call in smtp.method_calls][:2], ["starttls", "login"])
        smtp.login.assert_called_once_with("fixture-relay@smtp-brevo.com", "test-only-smtp-key")
        self.assertEqual(self.verify(self.emailed_code(smtp)).status_code, 201)
        self.smtp_factory.assert_not_called()

    @override_settings(
        EMAIL_BACKEND="anymail.backends.brevo.EmailBackend",
        ANYMAIL={"BREVO_API_KEY": "test-only-api-key", "REQUESTS_TIMEOUT": 5},
    )
    @patch("requests.sessions.Session.send")
    def test_brevo_https_signup_sends_a_verifiable_code_without_smtp(self, send):
        send.return_value.status_code = 201
        send.return_value.json.return_value = {"messageId": "<test-message@example.com>"}
        response = self.register()
        self.assertTrue(response.data["delivered"])
        self.assertNotIn("dev_code", response.data)
        self.assertFalse(User.objects.filter(email=self.details["email"]).exists())
        send.assert_called_once()
        request = send.call_args.args[0]
        self.assertEqual((request.method, request.url), ("POST", "https://api.brevo.com/v3/smtp/email"))
        self.assertEqual(request.headers["api-key"], "test-only-api-key")
        self.assertEqual(send.call_args.kwargs["timeout"], 5)
        payload = json.loads(request.body)
        self.assertEqual(payload["sender"]["email"], "verification@example.com")
        self.assertEqual([recipient["email"] for recipient in payload["to"]], [self.details["email"]])
        self.assertEqual(payload["subject"], "Verify your WCPMS account")
        code = re.search(r"Your code: (\d{6})", payload["textContent"]).group(1)
        self.assertIn(" ".join(code), payload["htmlContent"])
        self.assertEqual(self.verify(code).status_code, 201)
        self.smtp_factory.assert_not_called()

    @override_settings(
        CORS_ALLOWED_ORIGINS=["https://spa.example.org"],
        CSRF_TRUSTED_ORIGINS=["https://spa.example.org"],
    )
    def test_cross_site_cookie_signup_and_login(self):
        origin = "https://spa.example.org"
        browser = APIClient(enforce_csrf_checks=True, HTTP_ORIGIN=origin)

        def post(action, data):
            return browser.post(f"/api/v1/auth/{action}/", data, format="json", secure=True)

        bootstrap = browser.get("/api/v1/auth/csrf/", secure=True)
        self.assertEqual(bootstrap["Access-Control-Allow-Origin"], origin)
        self.assertEqual(bootstrap["Access-Control-Allow-Credentials"], "true")
        token = bootstrap.data["csrfToken"]
        browser.credentials(HTTP_X_CSRFTOKEN=token)
        cookie = browser.cookies.pop(settings.CSRF_COOKIE_NAME)
        for action in ("register", "login"):
            self.assertEqual(post(action, {}).status_code, 403)
        browser.cookies[settings.CSRF_COOKIE_NAME] = cookie

        self.assertEqual(post("register", self.details).status_code, 200)
        credentials = {"email": self.details["email"], "password": self.details["password"]}
        self.assertEqual(post("register/verify", {"email": credentials["email"], "code": self.emailed_code()}).status_code, 201)
        login = post("login", credentials)
        self.assertEqual(login.status_code, 200)
        self.assertEqual(browser.get("/api/v1/auth/me/", secure=True).status_code, 200)
        logout = post("logout", {})
        self.assertEqual(logout.status_code, 205)
        for name in (settings.JWT_ACCESS_COOKIE, settings.JWT_REFRESH_COOKIE):
            self.assertTrue(login.cookies[name]["httponly"])
            self.assertEqual(logout.cookies[name]["samesite"], login.cookies[name]["samesite"])
            self.assertEqual(logout.cookies[name]["max-age"], 0)

    @override_settings(**RESEND_SETTINGS)
    @patch("requests.sessions.Session.send")
    def test_signup_sends_verifiable_code_over_https(self, send):
        send.return_value.status_code = 200
        send.return_value.json.return_value = {"id": "test-message"}
        response = self.register()
        self.assertTrue(response.data["delivered"])
        self.assertNotIn("dev_code", response.data)
        self.assertFalse(User.objects.filter(email=self.details["email"]).exists())
        send.assert_called_once()
        request = send.call_args.args[0]
        self.assertEqual((request.method, request.url), ("POST", "https://api.resend.com/emails"))
        self.assertEqual(request.headers["Authorization"], "Bearer test-sending-key")
        self.assertEqual(send.call_args.kwargs["timeout"], 5)
        payload = json.loads(request.body)
        self.assertEqual(payload["from"], "verification@example.com")
        self.assertEqual(payload["to"], [self.details["email"]])
        self.assertEqual(payload["subject"], "Verify your WCPMS account")
        code = re.search(r"Your code: (\d{6})", payload["text"]).group(1)
        self.assertIn(" ".join(code), payload["html"])
        self.assertEqual(self.verify(code).status_code, 201)
        self.smtp_factory.assert_not_called()

    @override_settings(**RESEND_SETTINGS)
    @patch("requests.sessions.Session.send")
    def test_https_rejection_is_private_and_registration_can_be_retried(self, send):
        send.return_value.status_code = 403
        send.return_value.json.return_value = {"message": "private provider diagnostic"}
        with self.assertLogs("wcpms", level="ERROR") as logged:
            response = self.register()
        self.assertFalse(response.data["delivered"])
        self.assertNotIn("dev_code", response.data)
        self.assertIn("HTTP status: 403", "\n".join(logged.output))
        self.assertNotIn("private provider diagnostic", "\n".join(logged.output))
        self.assertNotIn("private provider diagnostic", str(response.data))
        self.assertFalse(User.objects.filter(email=self.details["email"]).exists())

        cache.delete(otp._cooldown_key(otp.SIGNUP, self.details["email"]))
        send.return_value.status_code = 200
        send.return_value.json.return_value = {"id": "replacement-message"}
        resent = self.client.post("/api/v1/auth/register/resend/", {"email": self.details["email"]}, format="json")
        self.assertTrue(resent.data["delivered"])
        text = json.loads(send.call_args.args[0].body)["text"]
        self.assertEqual(self.verify(re.search(r"Your code: (\d{6})", text).group(1)).status_code, 201)
        self.smtp_factory.assert_not_called()

    @override_settings(ANYMAIL={})
    @patch("requests.sessions.Session.send")
    def test_missing_https_key_does_not_claim_delivery(self, send):
        for provider in ("brevo", "resend"):
            with self.subTest(provider=provider), override_settings(EMAIL_BACKEND=f"anymail.backends.{provider}.EmailBackend"):
                with self.assertLogs("wcpms", level="ERROR") as logged:
                    response = self.register()
                self.assertFalse(response.data["delivered"])
                self.assertNotIn("dev_code", response.data)
                self.assertIn(f"{provider.upper()}_API_KEY", "\n".join(logged.output))
        send.assert_not_called()
        self.smtp_factory.assert_not_called()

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

    def test_smtp_authentication_failure_reports_status_without_server_text(self):
        self.smtp.login.side_effect = smtplib.SMTPAuthenticationError(535, b"private provider diagnostic")
        with self.assertLogs("wcpms", level="ERROR") as logged:
            response = self.register()
        self.assertFalse(response.data["delivered"])
        self.assertNotIn("dev_code", response.data)
        self.assertIn("SMTP status: 535", "\n".join(logged.output))
        self.assertNotIn("private provider diagnostic", "\n".join(logged.output))
        self.smtp.sendmail.assert_not_called()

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
