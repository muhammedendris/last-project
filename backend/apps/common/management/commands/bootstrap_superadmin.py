import os

from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import User
from apps.common.enums import Role


class Command(BaseCommand):
    help = "Create a platform Super Admin from the deployment environment without changing existing users."

    def handle(self, *args, **options):
        email = os.environ.get("SUPERADMIN_EMAIL", "").strip().lower()
        password = os.environ.get("SUPERADMIN_PASSWORD", "")
        if not email and not password:
            self.stdout.write("Super Admin setup skipped: SUPERADMIN_EMAIL and SUPERADMIN_PASSWORD are not set.")
            return
        if not email or not password.strip():
            raise CommandError("Set both SUPERADMIN_EMAIL and SUPERADMIN_PASSWORD, or leave both unset.")

        fields = {
            "email": email,
            "full_name": "Platform Admin",
            "role": Role.SUPER_ADMIN,
            "is_staff": True,
            "is_superuser": True,
        }

        def initial_password_hash():
            candidate = User(**fields)
            candidate.full_clean(exclude=["password"], validate_unique=False)
            validate_password(password, user=candidate)
            return make_password(password)

        try:
            user, created = User.objects.get_or_create(
                email__iexact=email, defaults={**fields, "password": initial_password_hash},
            )
        except ValidationError as error:
            raise CommandError("Invalid Super Admin configuration: " + " ".join(error.messages)) from None
        except User.MultipleObjectsReturned:
            raise CommandError("Multiple accounts match SUPERADMIN_EMAIL; no account was changed.") from None

        if created:
            self.stdout.write(self.style.SUCCESS("Super Admin created."))
        elif not (user.tenant_id is None and user.is_super_admin and user.is_superuser and user.is_staff and user.is_active):
            raise CommandError("SUPERADMIN_EMAIL is in use by a different or disabled account; no account was changed.")
        elif check_password(password, user.password):
            self.stdout.write("Super Admin ready: the configured password matches the existing account.")
        else:
            self.stdout.write(self.style.WARNING(
                "Super Admin password mismatch: SUPERADMIN_PASSWORD does not match the existing account. "
                "No password was changed. Use Forgot password? on the sign-in page or run Django's changepassword command."
            ))
