from decimal import Decimal
from unittest.mock import Mock, patch

from django.test import TestCase, override_settings

from apps.common.enums import TenantType
from apps.common.exceptions import TenantIsolationError
from apps.tenants import billing
from apps.tenants.constants import PlanCode
from apps.tenants.models import ChapaTransaction, SubscriptionPlan, Tenant
from apps.tenants.services import get_or_create_subscription


@override_settings(CHAPA_SECRET_KEY="CHASECK_TEST-test-key", BACKEND_URL="http://localhost:8000")
class ChapaCheckoutTests(TestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(name="Checkout Test", tenant_type=TenantType.CLIENT)
        self.subscription = get_or_create_subscription(self.tenant)
        self.plan = SubscriptionPlan.objects.get(code=PlanCode.STANDARD)

    def transaction(self):
        return ChapaTransaction.objects.create(
            tenant=self.tenant, plan=self.plan, tx_ref="test-checkout-reference",
            amount=self.plan.price_monthly, currency=self.plan.currency,
        )

    def provider_response(self, amount=None):
        return Mock(status_code=200, json=Mock(return_value={
            "status": "success",
            "data": {
                "status": "success", "amount": str(amount or self.plan.price_monthly),
                "currency": self.plan.currency, "reference": "chapa-test-reference",
            },
        }))

    @patch("apps.tenants.billing.requests.post")
    def test_checkout_keeps_chapa_receipt_open_without_activating_plan(self, initialize):
        initialize.return_value = Mock(status_code=200, json=Mock(return_value={
            "status": "success", "data": {"checkout_url": "https://checkout.chapa.test/pay"},
        }))
        result = billing.start_plan_change(self.tenant, self.plan.code)

        payload = initialize.call_args.kwargs["json"]
        self.assertNotIn("return_url", payload)
        self.assertIn("/tenants/chapa/callback/", payload["callback_url"])
        self.assertEqual(result["checkout"]["tx_ref"], payload["tx_ref"])
        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.plan.code, PlanCode.FREE)

    @patch("apps.tenants.billing.requests.get")
    def test_refreshing_confirmation_does_not_apply_payment_twice(self, verify):
        txn = self.transaction()
        verify.return_value = self.provider_response()
        confirmed = billing.verify_chapa_payment(txn.tx_ref, expected_tenant_id=self.tenant.id)
        self.assertEqual(confirmed.status, ChapaTransaction.Status.SUCCESS)
        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.plan_id, self.plan.id)
        period_end = self.subscription.current_period_end

        billing.verify_chapa_payment(txn.tx_ref, expected_tenant_id=self.tenant.id)
        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.current_period_end, period_end)
        verify.assert_called_once()

    @patch("apps.tenants.billing.requests.get")
    def test_insufficient_payment_does_not_activate_plan(self, verify):
        txn = self.transaction()
        verify.return_value = self.provider_response(amount=Decimal("1.00"))
        confirmed = billing.verify_chapa_payment(txn.tx_ref, expected_tenant_id=self.tenant.id)
        self.assertNotEqual(confirmed.status, ChapaTransaction.Status.SUCCESS)
        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.plan.code, PlanCode.FREE)

    @patch("apps.tenants.billing.requests.get")
    def test_another_tenant_cannot_retrieve_confirmation(self, verify):
        txn = self.transaction()
        with self.assertRaises(TenantIsolationError):
            billing.verify_chapa_payment(txn.tx_ref, expected_tenant_id=self.tenant.id + 1)
        verify.assert_not_called()

    @override_settings(CHAPA_SECRET_KEY='  "Bearer CHASECK_TEST-quoted-key"  ')
    @patch("apps.tenants.billing.requests.post")
    def test_initialize_strips_quotes_whitespace_and_bearer_prefix(self, initialize):
        initialize.return_value = Mock(status_code=200, json=Mock(return_value={
            "status": "success", "data": {"checkout_url": "https://checkout.chapa.test/pay"},
        }))
        billing.start_plan_change(self.tenant, self.plan.code)
        self.assertEqual(
            initialize.call_args.kwargs["headers"]["Authorization"],
            "Bearer CHASECK_TEST-quoted-key",
        )

    @override_settings(CHAPA_SECRET_KEY="CHAPUBK_TEST-public-key")
    @patch("apps.tenants.billing.requests.post")
    def test_public_key_in_secret_setting_is_rejected_clearly(self, initialize):
        from apps.common.exceptions import BusinessRuleError

        with self.assertRaises(BusinessRuleError) as caught:
            billing.start_plan_change(self.tenant, self.plan.code)
        self.assertIn("PUBLIC key", str(caught.exception.detail))
        initialize.assert_not_called()
