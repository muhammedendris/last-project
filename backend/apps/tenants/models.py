"""
Tenant, subscription-plan and tenant-subscription models.

A *Tenant* is a subscribing organisation (Client, Contractor or Consultant —
SRS §1.1). Tenants are the root of the multi-tenant isolation model: almost
every other entity carries a ``tenant`` FK back to this table. The Tenant
model itself is therefore NOT tenant-scoped.
"""
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.text import slugify

from apps.common.enums import TenantType
from apps.common.models import TimeStampedModel

from .constants import PaymentProvider, PlanCode, SubscriptionStatus


class Tenant(TimeStampedModel):
    """A subscribing organisation occupying an isolated logical workspace."""

    name = models.CharField(max_length=150)
    slug = models.SlugField(max_length=160, unique=True, blank=True)
    tenant_type = models.CharField(max_length=20, choices=TenantType.choices)
    is_active = models.BooleanField(default=True)

    contact_email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    address = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["name"]
        indexes = [models.Index(fields=["tenant_type", "is_active"])]

    def __str__(self):
        return f"{self.name} ({self.get_tenant_type_display()})"

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name) or "tenant"
            slug, counter = base, 1
            # Ensure slug uniqueness without relying on a DB round-trip loop
            # in the common case.
            while Tenant.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                counter += 1
                slug = f"{base}-{counter}"
            self.slug = slug
        super().save(*args, **kwargs)

    # --- convenience type predicates --------------------------------------
    @property
    def is_client(self):
        return self.tenant_type == TenantType.CLIENT

    @property
    def is_contractor(self):
        return self.tenant_type == TenantType.CONTRACTOR

    @property
    def is_consultant(self):
        return self.tenant_type == TenantType.CONSULTANT


def consultant_document_upload_path(instance, filename):
    """Tenant-prefixed storage path for a consultant's credential uploads."""
    tenant_segment = f"tenant_{instance.tenant_id}" if instance.tenant_id else "shared"
    return f"{tenant_segment}/consultant/{filename}"


class ConsultantProfile(TimeStampedModel):
    """Public marketplace details for a Consultant organisation."""

    tenant = models.OneToOneField(
        Tenant,
        on_delete=models.CASCADE,
        related_name="consultant_profile",
        limit_choices_to={"tenant_type": TenantType.CONSULTANT},
    )
    specialization = models.CharField(max_length=180, blank=True)
    years_of_experience = models.PositiveSmallIntegerField(default=0)
    license_number = models.CharField(max_length=100, blank=True, db_index=True)
    bio = models.TextField(blank=True)
    cv_file = models.FileField(
        upload_to=consultant_document_upload_path, max_length=255, blank=True
    )
    experience_file = models.FileField(
        upload_to=consultant_document_upload_path, max_length=255, blank=True
    )
    license_file = models.FileField(
        upload_to=consultant_document_upload_path, max_length=255, blank=True
    )
    average_rating = models.DecimalField(
        max_digits=3,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(Decimal("0.00")), MaxValueValidator(Decimal("5.00"))],
    )

    class Meta:
        ordering = ["tenant__name"]
        indexes = [
            models.Index(fields=["specialization"]),
            models.Index(fields=["average_rating"]),
        ]

    def clean(self):
        super().clean()
        if self.tenant_id and self.tenant.tenant_type != TenantType.CONSULTANT:
            raise ValidationError(
                {"tenant": "Consultant profiles can only belong to Consultant tenants."}
            )

    def __str__(self):
        return f"{self.tenant.name} consultant profile"


class SubscriptionPlan(TimeStampedModel):
    """A purchasable plan with metered quotas (SRS Executive Summary)."""

    code = models.CharField(max_length=20, choices=PlanCode.choices, unique=True)
    name = models.CharField(max_length=60)
    price_monthly = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    currency = models.CharField(max_length=8, default="ETB")

    # Quotas — NULL means unlimited.
    max_projects = models.PositiveIntegerField(null=True, blank=True)
    max_users = models.PositiveIntegerField(null=True, blank=True)
    max_storage_mb = models.PositiveIntegerField(null=True, blank=True)

    features = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["price_monthly"]

    def __str__(self):
        return self.name


class TenantSubscription(TimeStampedModel):
    """The current subscription record binding a tenant to a plan."""

    tenant = models.OneToOneField(
        Tenant, on_delete=models.CASCADE, related_name="subscription"
    )
    plan = models.ForeignKey(
        SubscriptionPlan, on_delete=models.PROTECT, related_name="subscriptions"
    )
    status = models.CharField(
        max_length=20,
        choices=SubscriptionStatus.choices,
        default=SubscriptionStatus.TRIALING,
    )
    provider = models.CharField(
        max_length=20,
        choices=PaymentProvider.choices,
        default=PaymentProvider.MANUAL,
    )
    started_at = models.DateTimeField(null=True, blank=True)
    current_period_end = models.DateTimeField(null=True, blank=True)

    # External billing references (Stripe / Chapa).
    external_customer_id = models.CharField(max_length=120, blank=True)
    external_subscription_id = models.CharField(max_length=120, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.tenant.name} — {self.plan.name} ({self.status})"

    @property
    def is_active(self):
        return self.status in {SubscriptionStatus.ACTIVE, SubscriptionStatus.TRIALING}


class ChapaTransaction(TimeStampedModel):
    """One Chapa checkout attempt for a plan change (SRS §1.7.3).

    Chapa's callback arrives unauthenticated, so the ``tx_ref`` minted at
    initialisation is the only link back to the tenant and plan being paid for.
    Persisting it here — rather than encoding the tenant/plan into the reference
    — means the callback cannot be used to buy a plan for someone else, and the
    expected ``amount``/``currency`` are on record to check the verified charge
    against.

    Like ``TenantSubscription`` this is a plain ``TimeStampedModel`` with an
    explicit tenant FK, not a ``TenantAwareModel``: the callback runs with no
    tenant context bound, where the scoped manager would return nothing.
    """

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SUCCESS = "success", "Success"
        FAILED = "failed", "Failed"

    tenant = models.ForeignKey(
        Tenant, on_delete=models.CASCADE, related_name="chapa_transactions"
    )
    plan = models.ForeignKey(
        SubscriptionPlan, on_delete=models.PROTECT, related_name="chapa_transactions"
    )
    tx_ref = models.CharField(max_length=80, unique=True, db_index=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=8, default="ETB")
    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.PENDING
    )
    chapa_reference = models.CharField(max_length=120, blank=True)
    checkout_url = models.URLField(max_length=500, blank=True)
    initiated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="chapa_transactions",
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    # Last raw provider payload, kept for support/reconciliation.
    raw_response = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["tenant", "status"])]

    def __str__(self):
        return f"{self.tx_ref} — {self.plan_id} ({self.status})"
