"""
Custom user model and manager.

WCPMS authenticates by **email** (no separate username) — SRS FREQ-2. Each
user belongs to exactly one tenant (except the global Super Admin, whose
``tenant`` is NULL) and holds exactly one of the nine roles defined in
SRS §3.4.1.

The User model intentionally uses a plain manager (NOT the tenant-scoped
``TenantManager``) because authentication must look users up by their
globally-unique email *before* any tenant context exists.
"""
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.core.exceptions import ValidationError
from django.db import models

from apps.common.enums import Role, roles_for_tenant_type
from apps.common.models import TimeStampedModel


class PasswordHistory(TimeStampedModel):
    """Hashed password history for SRS section 4.11."""
    user = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="password_history")
    encoded_password = models.CharField(max_length=128)


class UserManager(BaseUserManager):
    """Manager for email-based authentication."""

    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError("An email address is required.")
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.full_clean(exclude=["password"])
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("role", Role.SUPER_ADMIN)
        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")
        return self._create_user(email, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin, TimeStampedModel):
    """A WCPMS user, scoped to a single tenant via the ``tenant`` FK."""

    email = models.EmailField(max_length=120, unique=True, db_index=True)
    full_name = models.CharField(max_length=120)
    role = models.CharField(max_length=30, choices=Role.choices)

    tenant = models.ForeignKey(
        "tenants.Tenant",
        on_delete=models.CASCADE,
        related_name="users",
        null=True,
        blank=True,
        help_text="NULL only for the global Super Admin.",
    )

    department = models.CharField(max_length=120, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    avatar = models.ImageField(upload_to="avatars/", null=True, blank=True)

    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        ordering = ["full_name"]
        indexes = [models.Index(fields=["tenant", "role"])]

    def __str__(self):
        return f"{self.full_name} <{self.email}>"

    def save(self, *args, **kwargs):
        previous = None
        if self.pk and (kwargs.get("update_fields") is None or "password" in kwargs["update_fields"]):
            previous = type(self).objects.filter(pk=self.pk).values_list("password", flat=True).first()
        super().save(*args, **kwargs)
        if previous and previous != self.password:
            PasswordHistory.objects.create(user=self, encoded_password=previous)
            keep = list(self.password_history.order_by("-created_at", "-id").values_list("id", flat=True)[:5])
            self.password_history.exclude(pk__in=keep).delete()

    @property
    def is_super_admin(self):
        return self.role == Role.SUPER_ADMIN

    def clean(self):
        """Enforce role/tenant consistency (SRS §3.4.1 role grouping)."""
        super().clean()
        if self.role == Role.SUPER_ADMIN:
            if self.tenant_id is not None:
                raise ValidationError({"tenant": "Super Admin must not belong to a tenant."})
            return
        # All non-super-admin roles must belong to a tenant of a compatible type.
        if self.tenant_id is None:
            raise ValidationError({"tenant": "A tenant is required for this role."})
        valid_roles = roles_for_tenant_type(self.tenant.tenant_type)
        if self.role not in valid_roles:
            raise ValidationError(
                {"role": f"Role '{self.role}' is not valid for a "
                         f"{self.tenant.get_tenant_type_display()} tenant."}
            )
