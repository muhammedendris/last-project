"""Serializers for authentication, registration, profile and user admin."""
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from apps.common.enums import Role, TenantType, creatable_subuser_roles
from apps.common.exceptions import TenantIsolationError
from apps.common.tenant_context import bypass_tenant_scope, tenant_context

from .models import User
from .passwords import validate_password_history


class TokenObtainSerializer(TokenObtainPairSerializer):
    """Adds WCPMS claims (role, tenant, name) to the JWT payload."""

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["role"] = user.role
        token["tenant_id"] = user.tenant_id
        token["full_name"] = user.full_name
        return token


class UserSerializer(serializers.ModelSerializer):
    role_display = serializers.CharField(source="get_role_display", read_only=True)
    tenant_name = serializers.CharField(source="tenant.name", read_only=True, default=None)
    tenant_type = serializers.CharField(source="tenant.tenant_type", read_only=True, default=None)

    class Meta:
        model = User
        fields = [
            "id", "email", "full_name", "role", "role_display",
            "tenant", "tenant_name", "tenant_type",
            "department", "phone", "avatar", "is_active",
            "last_login", "created_at",
        ]
        read_only_fields = ["id", "email", "role", "tenant", "is_active",
                            "last_login", "created_at"]


class RegisterSerializer(serializers.Serializer):
    """Organisation self-service signup (SRS FREQ-1).

    Creates a new Tenant together with its administrator account and a Free
    subscription, all in a single transaction.

    Public registration only ever produces a **tenant administrator** for a
    **brand-new** organisation: ``role`` is not an input, it is derived from
    ``tenant_type`` via ``_ADMIN_ROLE``. Joining an existing organisation is not
    self-service — an admin must invite the member through
    ``POST /api/v1/tenant/users/`` (:class:`TenantUserWriteSerializer`).
    """

    full_name = serializers.CharField(max_length=120)
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=8)
    password_confirm = serializers.CharField(write_only=True)
    organization_name = serializers.CharField(max_length=150)
    tenant_type = serializers.ChoiceField(choices=TenantType.choices)

    # Maps a tenant type to the administrator role created at signup.
    _ADMIN_ROLE = {
        TenantType.CLIENT: Role.CLIENT_ADMIN,
        TenantType.CONTRACTOR: Role.CONTRACTOR_ADMIN,
        TenantType.CONSULTANT: Role.CONSULTANT,
    }

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return value.lower()

    def validate(self, attrs):
        if attrs["password"] != attrs["password_confirm"]:
            raise serializers.ValidationError({"password_confirm": "Passwords do not match."})
        validate_password(attrs["password"])
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        # Local imports avoid an app-loading cycle (accounts <-> tenants).
        from apps.tenants.models import Tenant
        from apps.tenants.services import get_or_create_subscription

        tenant_type = validated_data["tenant_type"]
        with bypass_tenant_scope():
            tenant = Tenant.objects.create(
                name=validated_data["organization_name"],
                tenant_type=tenant_type,
                contact_email=validated_data["email"],
            )
            get_or_create_subscription(tenant)  # Free plan + trialing status

            with tenant_context(tenant.id):
                user = User.objects.create_user(
                    email=validated_data["email"],
                    password=validated_data["password"],
                    full_name=validated_data["full_name"],
                    role=self._ADMIN_ROLE[tenant_type],
                    tenant=tenant,
                )
        return user


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False, style={"input_type": "password"})


class VerifyOtpSerializer(serializers.Serializer):
    """Validates an email + one-time code pair (signup/login OTP verify)."""

    email = serializers.EmailField()
    code = serializers.CharField(min_length=4, max_length=8, trim_whitespace=True)


class ResendOtpSerializer(serializers.Serializer):
    """Validates an email for an OTP resend request."""

    email = serializers.EmailField()


class PasswordResetRequestSerializer(serializers.Serializer):
    """Start a forgot-password flow: just an email address.

    The view responds identically whether or not the address exists, so this
    serializer only shape-checks the email (never reveals account existence).
    """

    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    """Finish a forgot-password flow: verify the code and set a new password."""

    email = serializers.EmailField()
    code = serializers.CharField(min_length=4, max_length=8, trim_whitespace=True)
    new_password = serializers.CharField(write_only=True, min_length=8)
    new_password_confirm = serializers.CharField(write_only=True)

    def validate(self, attrs):
        if attrs["new_password"] != attrs["new_password_confirm"]:
            raise serializers.ValidationError(
                {"new_password_confirm": "Passwords do not match."}
            )
        validate_password(attrs["new_password"])
        return attrs


class AssignableRoleSerializer(serializers.Serializer):
    """One option in the "Add Member" role dropdown."""

    value = serializers.CharField()
    label = serializers.CharField()


class AssignableRolesSerializer(serializers.Serializer):
    """Response of ``GET /tenant/users/assignable-roles/``.

    Lets the SPA build its role dropdown from the same matrix the API validates
    against, instead of keeping a second copy of the rules in JavaScript.
    """

    tenant_type = serializers.CharField(allow_null=True)
    can_manage_members = serializers.BooleanField()
    roles = AssignableRoleSerializer(many=True)


class ProfileUpdateSerializer(serializers.ModelSerializer):
    """FREQ-4: update name, department, phone and avatar."""

    class Meta:
        model = User
        fields = ["full_name", "department", "phone", "avatar"]

    def validate_avatar(self, value):
        if value:
            from apps.common.validators import validate_upload_size
            validate_upload_size(value)
        return value


class ChangePasswordSerializer(serializers.Serializer):
    """FREQ-4: change password after re-verifying the current one."""

    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True, min_length=8)
    new_password_confirm = serializers.CharField(write_only=True)

    def validate_current_password(self, value):
        user = self.context["request"].user
        if not user.check_password(value):
            raise serializers.ValidationError("Current password is incorrect.")
        return value

    def validate(self, attrs):
        if attrs["new_password"] != attrs["new_password_confirm"]:
            raise serializers.ValidationError(
                {"new_password_confirm": "New passwords do not match."}
            )
        user = self.context["request"].user
        validate_password(attrs["new_password"], user=user)
        validate_password_history(user, attrs["new_password"])
        return attrs

    def save(self, **kwargs):
        user = self.context["request"].user
        user.set_password(self.validated_data["new_password"])
        user.save(update_fields=["password", "updated_at"])
        return user


class TenantUserWriteSerializer(serializers.ModelSerializer):
    """Sub-user creation / management by a tenant admin (FREQ-1, SRS §3.4.1).

    Three rules are enforced here, on top of the ``IsTenantAdmin`` permission
    that gates the endpoint:

    1. **Tenant inheritance.** ``tenant`` is not a writable field. The new
       account always inherits the acting admin's ``tenant_id``, so a payload
       cannot plant a user in someone else's organisation.
    2. **Role boundary.** The requested role must appear in
       ``creatable_subuser_roles(<admin's tenant type>)`` — a Client Admin can
       only create Procurement Manager / Finance Controller / Client Viewer, a
       Contractor Admin only Contractor PM / Site Engineer, a Consultant Admin
       only Consultant / QC. Admin roles are not creatable at all, so a tenant
       cannot grow a second administrator through this endpoint.
    3. **Immutable tenancy on edit.** An update may change a member's role
       (within the same boundary) but never move them between tenants.

    ``User.clean()`` re-checks role/tenant consistency at the model layer, so
    even a caller who bypasses this serializer cannot persist a mismatch.
    """

    password = serializers.CharField(write_only=True, min_length=8, required=False)
    # Exposed read-only so the SPA can confirm the inherited tenant, but never
    # accepted as input — see rule 1 above.
    tenant = serializers.PrimaryKeyRelatedField(read_only=True)

    class Meta:
        model = User
        fields = [
            "id", "email", "full_name", "role", "tenant", "department", "phone",
            "password", "is_active",
        ]
        read_only_fields = ["id", "tenant"]

    # --- helpers -----------------------------------------------------------
    @property
    def _acting_user(self):
        request = self.context.get("request")
        return getattr(request, "user", None)

    def _target_tenant(self):
        """The tenant the created/edited account belongs to.

        For a normal admin this is always their own tenant. Super Admin editing
        an existing account keeps that account's tenant.
        """
        actor = self._acting_user
        if self.instance is not None:
            return self.instance.tenant
        if actor is not None and getattr(actor, "tenant_id", None):
            return actor.tenant
        return None

    # --- field validation --------------------------------------------------
    def validate_role(self, value):
        if value == Role.SUPER_ADMIN:
            raise serializers.ValidationError("Cannot assign the Super Admin role.")

        actor = self._acting_user
        # The platform Super Admin may assign any tenant-appropriate role; the
        # model's clean() still rejects a role that does not fit the tenant.
        if actor is not None and getattr(actor, "is_super_admin", False):
            return value

        tenant = self._target_tenant()
        if tenant is None:
            raise serializers.ValidationError(
                "Your account is not attached to an organisation, so it cannot "
                "create members."
            )

        allowed = creatable_subuser_roles(tenant.tenant_type)
        if value not in allowed:
            allowed_labels = ", ".join(
                sorted(Role(role).label for role in allowed)
            ) or "no roles"
            raise serializers.ValidationError(
                f"A {tenant.get_tenant_type_display()} administrator may only "
                f"assign: {allowed_labels}."
            )
        return value

    def validate_email(self, value):
        qs = User.objects.filter(email__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return value.lower()

    def validate(self, attrs):
        actor = self._acting_user
        # Defence-in-depth against cross-tenant edits: an admin may only touch
        # members of their own tenant. The viewset queryset already filters by
        # tenant, so this guards direct/service-layer use of the serializer.
        if (
            self.instance is not None
            and actor is not None
            and not getattr(actor, "is_super_admin", False)
            and self.instance.tenant_id != getattr(actor, "tenant_id", None)
        ):
            raise TenantIsolationError(
                "You cannot modify a user belonging to another organisation."
            )
        if self.instance is None and not attrs.get("password"):
            raise serializers.ValidationError(
                {"password": "A temporary password is required."}
            )
        if attrs.get("password"):
            validate_password(attrs["password"])
        return attrs

    # --- persistence -------------------------------------------------------
    def create(self, validated_data):
        password = validated_data.pop("password")
        actor = self._acting_user
        # Rule 1: the sub-user always inherits the acting admin's tenant.
        validated_data["tenant_id"] = getattr(actor, "tenant_id", None)
        user = User(**validated_data)
        user.set_password(password)
        # Re-validates the role/tenant pairing at the model layer.
        user.full_clean(exclude=["password"])
        user.save()
        return user

    def update(self, instance, validated_data):
        password = validated_data.pop("password", None)
        # `tenant` is read-only, but strip any stray key defensively so an edit
        # can never relocate a member to a different organisation.
        validated_data.pop("tenant", None)
        validated_data.pop("tenant_id", None)
        for field, value in validated_data.items():
            setattr(instance, field, value)
        if password:
            instance.set_password(password)
        instance.full_clean(exclude=["password"])
        instance.save()
        return instance
