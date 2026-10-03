"""Subscription-plan and billing constants (SRS Executive Summary, §1.7.3)."""
from django.db import models


class PlanCode(models.TextChoices):
    FREE = "free", "Free"
    STANDARD = "standard", "Standard"
    PROFESSIONAL = "professional", "Professional"
    ENTERPRISE = "enterprise", "Enterprise"


class SubscriptionStatus(models.TextChoices):
    TRIALING = "trialing", "Trialing"
    ACTIVE = "active", "Active"
    PAST_DUE = "past_due", "Past Due"
    CANCELED = "canceled", "Canceled"


class PaymentProvider(models.TextChoices):
    STRIPE = "stripe", "Stripe"
    CHAPA = "chapa", "Chapa"
    MANUAL = "manual", "Manual / Offline"


# Default catalogue used to seed plans (SRS: Free/Standard/Professional/Enterprise).
# ``None`` means unlimited.
DEFAULT_PLAN_CATALOGUE = [
    {
        "code": PlanCode.FREE,
        "name": "Free",
        "price_monthly": "0.00",
        "max_projects": 2,
        "max_users": 5,
        "max_storage_mb": 512,
        "features": {"recommendations": "rule_based", "support": "community"},
    },
    {
        "code": PlanCode.STANDARD,
        "name": "Standard",
        "price_monthly": "1500.00",
        "max_projects": 10,
        "max_users": 25,
        "max_storage_mb": 5120,
        "features": {"recommendations": "rule_based", "support": "email"},
    },
    {
        "code": PlanCode.PROFESSIONAL,
        "name": "Professional",
        "price_monthly": "4500.00",
        "max_projects": 50,
        "max_users": 100,
        "max_storage_mb": 20480,
        "features": {"recommendations": "data_driven", "support": "priority"},
    },
    {
        "code": PlanCode.ENTERPRISE,
        "name": "Enterprise",
        "price_monthly": "12000.00",
        "max_projects": None,
        "max_users": None,
        "max_storage_mb": 204800,
        "features": {"recommendations": "data_driven", "support": "dedicated", "sso": True},
    },
]
