"""Platform account, catalogue and audit contracts (SRS §3.4.1, NFR-8)."""
from decimal import Decimal

from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from apps.accounts.models import User
from apps.audit.models import AuditAction
from apps.audit.serializers import AuditLogSerializer
from apps.common.enums import Role, roles_for_tenant_type

from .models import SubscriptionPlan, Tenant
from .serializers import TenantSubscriptionSerializer


class PlatformUserSerializer(serializers.ModelSerializer):
    tenant_name = serializers.CharField(source="tenant.name", read_only=True, default="Platform")
    tenant_type = serializers.CharField(source="tenant.tenant_type", read_only=True, default=None)
    role_display = serializers.CharField(source="get_role_display", read_only=True)
    password = serializers.CharField(write_only=True, required=False, trim_whitespace=False)
    tenant = serializers.PrimaryKeyRelatedField(queryset=Tenant.objects.all(), allow_null=True, required=False)

    class Meta:
        model = User
        fields = ["id", "email", "full_name", "role", "role_display", "tenant", "tenant_name", "tenant_type",
                  "department", "phone", "is_active", "password", "last_login", "created_at"]
        read_only_fields = ["id", "last_login", "created_at"]
        extra_kwargs = {"email": {"validators": []}}

    def validate_email(self, value):
        users = User.objects.filter(email__iexact=value)
        if self.instance:
            users = users.exclude(pk=self.instance.pk)
        if users.exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return value.lower()

    def validate(self, attrs):
        instance = self.instance
        tenant = attrs.get("tenant", instance.tenant if instance else None)
        role = attrs.get("role", instance.role if instance else None)
        if instance and "tenant" in attrs and getattr(tenant, "pk", None) != instance.tenant_id:
            raise serializers.ValidationError({"tenant": "An existing account cannot be moved to another organisation."})
        if role == Role.SUPER_ADMIN:
            if tenant is not None:
                raise serializers.ValidationError({"tenant": "Platform administrators cannot belong to an organisation."})
        elif tenant is None or role not in roles_for_tenant_type(tenant.tenant_type):
            raise serializers.ValidationError({"role": "Choose a role that belongs to this organisation type."})
        if not instance:
            if not attrs.get("password"):
                raise serializers.ValidationError({"password": "An initial password is required."})
            candidate = User(email=attrs.get("email", ""), full_name=attrs.get("full_name", ""))
            validate_password(attrs["password"], user=candidate)
        elif "password" in attrs:
            raise serializers.ValidationError({"password": "Existing users change their password through their profile or password recovery."})
        return attrs


class PlatformPlanSerializer(serializers.ModelSerializer):
    subscriber_count = serializers.IntegerField(read_only=True, default=0)
    price_monthly = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0"))
    max_projects = serializers.IntegerField(min_value=0, max_value=2147483647, allow_null=True)
    max_users = serializers.IntegerField(min_value=1, max_value=2147483647, allow_null=True)
    max_storage_mb = serializers.IntegerField(min_value=0, max_value=2147483647, allow_null=True)

    class Meta:
        model = SubscriptionPlan
        fields = ["id", "code", "name", "price_monthly", "currency", "max_projects", "max_users",
                  "max_storage_mb", "features", "is_active", "subscriber_count", "updated_at"]
        read_only_fields = ["id", "code", "currency", "features", "updated_at"]

    def validate(self, attrs):
        if self.instance.code == "free":
            if attrs.get("price_monthly", self.instance.price_monthly) != 0:
                raise serializers.ValidationError({"price_monthly": "The Free tier must remain free."})
            if not attrs.get("is_active", self.instance.is_active):
                raise serializers.ValidationError({"is_active": "The Free tier is required for onboarding."})
        return attrs


class PlatformSubscriptionSerializer(TenantSubscriptionSerializer):
    tenant_name = serializers.CharField(source="tenant.name", read_only=True)
    tenant_active = serializers.BooleanField(source="tenant.is_active", read_only=True)

    class Meta(TenantSubscriptionSerializer.Meta):
        fields = [*TenantSubscriptionSerializer.Meta.fields, "tenant_name", "tenant_active"]
        read_only_fields = fields


class PlatformAuditSerializer(AuditLogSerializer):
    tenant_name = serializers.CharField(source="tenant.name", read_only=True, default="Platform")
    actor_email = serializers.CharField(source="actor.email", read_only=True, default=None)

    class Meta(AuditLogSerializer.Meta):
        fields = [*AuditLogSerializer.Meta.fields, "tenant", "tenant_name", "actor_email"]
        read_only_fields = fields


class PlatformAuditQuerySerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=[*AuditAction.values, "suspend", "activate"], required=False)
    start_date = serializers.DateField(required=False)
    end_date = serializers.DateField(required=False)

    def validate(self, attrs):
        if attrs.get("start_date") and attrs.get("end_date") and attrs["start_date"] > attrs["end_date"]:
            raise serializers.ValidationError({"end_date": "End date must be on or after start date."})
        return attrs
