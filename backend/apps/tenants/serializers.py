"""Serializers for tenants, plans, subscriptions, usage and platform admin."""
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from apps.common.enums import TenantType
from apps.common.validators import validate_upload_size

from .constants import PlanCode, SubscriptionStatus
from .models import (
    ChapaTransaction,
    ConsultantProfile,
    SubscriptionPlan,
    Tenant,
    TenantSubscription,
)


class SubscriptionPlanSerializer(serializers.ModelSerializer):
    class Meta:
        model = SubscriptionPlan
        fields = [
            "id", "code", "name", "price_monthly", "currency",
            "max_projects", "max_users", "max_storage_mb", "features", "is_active",
        ]
        read_only_fields = fields


class TenantSerializer(serializers.ModelSerializer):
    plan = serializers.SerializerMethodField()

    class Meta:
        model = Tenant
        fields = [
            "id", "name", "slug", "tenant_type", "is_active",
            "contact_email", "phone", "address", "plan", "created_at",
        ]
        read_only_fields = ["id", "slug", "plan", "created_at"]

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Organisation name is required.")
        qs = Tenant.objects.filter(name__iexact=value).exclude(pk=self.instance.pk if self.instance else None)
        if qs.exists():
            raise serializers.ValidationError("An organisation with this name already exists.")
        return value

    def get_plan(self, obj):
        subscription = getattr(obj, "subscription", None)
        return subscription.plan.code if subscription else None


def _uploaded_file_url(serializer, obj, field_name):
    """Absolute URL for an uploaded file, or ``None`` when nothing is stored."""
    upload = getattr(obj, field_name)
    if not upload:
        return None
    request = serializer.context.get("request")
    url = upload.url
    return request.build_absolute_uri(url) if request is not None else url


class ConsultantDirectorySerializer(serializers.ModelSerializer):
    """A public Consultant profile as a Client sees it in the directory."""

    tenant_id = serializers.IntegerField(source="tenant.id", read_only=True)
    name = serializers.CharField(source="tenant.name", read_only=True)
    slug = serializers.CharField(source="tenant.slug", read_only=True)
    contact_email = serializers.EmailField(source="tenant.contact_email", read_only=True)
    phone = serializers.CharField(source="tenant.phone", read_only=True)
    address = serializers.CharField(source="tenant.address", read_only=True)
    cv_url = serializers.SerializerMethodField()
    experience_url = serializers.SerializerMethodField()
    license_url = serializers.SerializerMethodField()

    class Meta:
        model = ConsultantProfile
        fields = [
            "id", "tenant_id", "name", "slug", "contact_email", "phone", "address",
            "specialization", "years_of_experience", "license_number", "bio",
            "cv_url", "experience_url", "license_url",
            "average_rating", "created_at", "updated_at",
        ]
        read_only_fields = fields

    def get_cv_url(self, obj):
        return _uploaded_file_url(self, obj, "cv_file")

    def get_experience_url(self, obj):
        return _uploaded_file_url(self, obj, "experience_file")

    def get_license_url(self, obj):
        return _uploaded_file_url(self, obj, "license_file")


class ConsultantProfileSelfSerializer(serializers.ModelSerializer):
    """A Consultant's own profile — editable details and credential uploads."""

    cv_url = serializers.SerializerMethodField()
    experience_url = serializers.SerializerMethodField()
    license_url = serializers.SerializerMethodField()

    class Meta:
        model = ConsultantProfile
        fields = [
            "id", "specialization", "years_of_experience", "license_number", "bio",
            "average_rating",
            "cv_file", "cv_url", "experience_file", "experience_url",
            "license_file", "license_url",
            "created_at", "updated_at",
        ]
        read_only_fields = [
            "id", "average_rating", "cv_url", "experience_url", "license_url",
            "created_at", "updated_at",
        ]

    def get_cv_url(self, obj):
        return _uploaded_file_url(self, obj, "cv_file")

    def get_experience_url(self, obj):
        return _uploaded_file_url(self, obj, "experience_file")

    def get_license_url(self, obj):
        return _uploaded_file_url(self, obj, "license_file")

    def validate_cv_file(self, value):
        return validate_upload_size(value) if value else value

    def validate_experience_file(self, value):
        return validate_upload_size(value) if value else value

    def validate_license_file(self, value):
        return validate_upload_size(value) if value else value


class TenantSubscriptionSerializer(serializers.ModelSerializer):
    plan_detail = SubscriptionPlanSerializer(source="plan", read_only=True)

    class Meta:
        model = TenantSubscription
        fields = [
            "id", "tenant", "plan", "plan_detail", "status", "provider",
            "started_at", "current_period_end", "created_at",
        ]
        read_only_fields = ["id", "tenant", "plan_detail", "created_at"]


class UsageSerializer(serializers.Serializer):
    """Read-only serializer describing the shape of a usage snapshot."""

    plan = serializers.CharField()
    plan_name = serializers.CharField()
    status = serializers.CharField()
    projects = serializers.DictField()
    users = serializers.DictField()
    storage_mb = serializers.DictField()


class PlatformTenantSerializer(serializers.ModelSerializer):
    """A tenant row in the Super Admin directory table.

    Carries the plan/subscription state and the per-tenant *counts* the platform
    table shows. Counts only — the platform dashboard reports how much a tenant
    uses, never what is in their projects (see ``platform_services``).

    ``tenant_type`` is writable on create (onboarding) but read-only thereafter:
    a tenant's type determines which roles its users may hold, so changing it on
    a populated workspace would invalidate every existing account.
    """

    tenant_type_display = serializers.CharField(source="get_tenant_type_display", read_only=True)
    plan_code = serializers.CharField(source="subscription.plan.code", read_only=True, default=None)
    plan_name = serializers.CharField(source="subscription.plan.name", read_only=True, default=None)
    subscription_status = serializers.CharField(
        source="subscription.status", read_only=True, default=None
    )
    price_monthly = serializers.DecimalField(
        source="subscription.plan.price_monthly", max_digits=12, decimal_places=2,
        read_only=True, default=None,
    )
    current_period_end = serializers.DateTimeField(
        source="subscription.current_period_end", read_only=True, default=None
    )
    # Annotated by platform_services.tenant_directory_queryset().
    user_count = serializers.IntegerField(read_only=True, default=0)
    project_count = serializers.IntegerField(read_only=True, default=0)
    status = serializers.SerializerMethodField()

    class Meta:
        model = Tenant
        fields = [
            "id", "name", "slug", "tenant_type", "tenant_type_display",
            "is_active", "status", "contact_email", "phone", "address",
            "plan_code", "plan_name", "subscription_status", "price_monthly",
            "current_period_end", "user_count", "project_count",
            "created_at", "updated_at",
        ]
        read_only_fields = [
            "id", "slug", "status", "tenant_type_display", "plan_code", "plan_name",
            "subscription_status", "price_monthly", "current_period_end",
            "user_count", "project_count", "created_at", "updated_at",
        ]

    def get_status(self, obj):
        """A single badge-ready state combining suspension and billing health."""
        if not obj.is_active:
            return "suspended"
        subscription = getattr(obj, "subscription", None)
        if subscription is None:
            return "active"
        if subscription.status == SubscriptionStatus.PAST_DUE:
            return "past_due"
        if subscription.status == SubscriptionStatus.TRIALING:
            return "trialing"
        if subscription.status == SubscriptionStatus.CANCELED:
            return "canceled"
        return "active"

    def update(self, instance, validated_data):
        # Locking tenant_type after creation keeps every existing user's role
        # valid (see User.clean()).
        validated_data.pop("tenant_type", None)
        return super().update(instance, validated_data)


class TenantOnboardSerializer(serializers.Serializer):
    """Payload for ``POST /platform/tenants/`` — onboard an organisation.

    Creates the tenant, its Free (or chosen) subscription and its first
    administrator in one transaction. The admin's role is derived from
    ``tenant_type``, exactly as in self-service signup, so this endpoint cannot
    be used to plant an arbitrary role.
    """

    name = serializers.CharField(max_length=150)
    tenant_type = serializers.ChoiceField(choices=TenantType.choices)
    contact_email = serializers.EmailField(required=False, allow_blank=True)
    phone = serializers.CharField(max_length=30, required=False, allow_blank=True)
    address = serializers.CharField(max_length=255, required=False, allow_blank=True)

    plan_code = serializers.ChoiceField(
        choices=PlanCode.choices, required=False, default=PlanCode.FREE
    )

    # First administrator for the new workspace.
    admin_full_name = serializers.CharField(max_length=120)
    admin_email = serializers.EmailField()
    admin_password = serializers.CharField(write_only=True, min_length=8)

    def validate_admin_email(self, value):
        from apps.accounts.models import User

        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return value.lower()

    def validate_admin_password(self, value):
        validate_password(value)
        return value

    def validate_name(self, value):
        if Tenant.objects.filter(name__iexact=value.strip()).exists():
            raise serializers.ValidationError("An organisation with this name already exists.")
        return value.strip()


class PlatformMetricsSerializer(serializers.Serializer):
    """Shape of ``GET /platform/metrics/`` (documents the schema for Swagger)."""

    tenants = serializers.DictField()
    projects = serializers.DictField()
    users = serializers.DictField()
    revenue = serializers.DictField()
    plans = serializers.ListField(child=serializers.DictField())
    generated_at = serializers.DateTimeField()


class AssignPlanSerializer(serializers.Serializer):
    """Payload for the Super Admin's direct plan grant."""

    plan_code = serializers.ChoiceField(choices=PlanCode.choices)


class SuspendTenantSerializer(serializers.Serializer):
    """Optional reason recorded on the audit entry for a suspension."""

    reason = serializers.CharField(max_length=500, required=False, allow_blank=True)


class ChapaTransactionSerializer(serializers.ModelSerializer):
    """A Chapa checkout attempt. ``raw_response`` is deliberately withheld."""

    plan_code = serializers.CharField(source="plan.code", read_only=True)
    plan_name = serializers.CharField(source="plan.name", read_only=True)

    class Meta:
        model = ChapaTransaction
        fields = [
            "id", "tx_ref", "status", "amount", "currency",
            "plan_code", "plan_name", "chapa_reference", "verified_at", "created_at",
        ]
        read_only_fields = fields
