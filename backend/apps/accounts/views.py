"""
Authentication, profile and user-management endpoints.

Implements SRS FREQ-1..FREQ-4 and use case UC-01 (User Login), including
brute-force lockout, JWT issuance as HTTP-only cookies, silent refresh and
logout with refresh-token blacklisting.
"""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.authentication import SessionAuthentication
from django.middleware.csrf import get_token
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from apps.common.enums import (
    CREATABLE_SUBUSER_ROLES,
    Role,
    creatable_subuser_roles,
)
from apps.common.permissions import IsTenantAdmin, RoleBasedAccessPermission
from apps.tenants.services import check_user_quota
from apps.audit.services import record_audit

from .serializers import (
    AssignableRolesSerializer,
    ChangePasswordSerializer,
    LoginSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    ProfileUpdateSerializer,
    RegisterSerializer,
    ResendOtpSerializer,
    TenantUserWriteSerializer,
    UserSerializer,
    VerifyOtpSerializer,
)
from .utils import (
    clear_jwt_cookies,
    get_tokens_for_user,
    is_locked_out,
    register_failed_attempt,
    reset_failed_attempts,
    set_jwt_cookies,
)
from . import otp

User = get_user_model()


def _otp_error_response(reason):
    """Map an :func:`otp.verify` failure reason to the WCPMS error envelope."""
    mapping = {
        "expired": ("otp_expired", "This code has expired. Please request a new one."),
        "too_many": ("otp_too_many_attempts",
                     "Too many incorrect attempts. Please request a new code."),
        "invalid": ("otp_invalid", "That code is incorrect. Please try again."),
    }
    error_code, message = mapping.get(reason, ("otp_invalid", "Invalid code."))
    return Response(
        {"error": {"error_code": error_code, "message": message}},
        status=status.HTTP_400_BAD_REQUEST,
    )


def _otp_sent_payload(email, code, detail="otp_sent", delivered=True):
    """Build the response for a code that was just emailed.

    The raw ``code`` is echoed as ``dev_code`` **only when DEBUG is on**, so the
    SPA can show a hint during local demos; production delivers it by email only.

    ``delivered=False`` means the mail backend refused the message (blocked SMTP
    port, bad credentials, rejected recipient). The code is still valid, so the
    flow is not aborted, but the flag lets the SPA say so instead of telling the
    user to check an inbox that will never receive anything.
    """
    payload = {"detail": detail, "email": email, "delivered": delivered}
    if settings.DEBUG:
        payload["dev_code"] = code
    return Response(payload, status=status.HTTP_200_OK)


def _issue_session(user, request=None):
    """Stamp ``last_login``, mint JWTs and return them as HTTP-only cookies.

    Shared by single-step login and any other flow that completes a sign-in.
    """
    user.last_login = timezone.now()
    user.save(update_fields=["last_login"])
    tokens = get_tokens_for_user(user)
    response = Response(
        {"user": UserSerializer(user, context={"request": request}).data, "access": tokens["access"]},
        status=status.HTTP_200_OK,
    )
    return set_jwt_cookies(response, tokens["access"], tokens["refresh"])


class PublicAuthAPIView(APIView):
    authentication_classes = []

    def initial(self, request, *args, **kwargs):
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            SessionAuthentication().enforce_csrf(request)
        super().initial(request, *args, **kwargs)


class CsrfTokenView(PublicAuthAPIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"csrfToken": get_token(request)})


class RegisterView(PublicAuthAPIView):
    """FREQ-1 (+ OTP): validate signup, email a code, defer account creation.

    The tenant/user are NOT created here — the validated payload is stashed with
    the code and only committed once :class:`RegisterVerifyView` confirms it.
    """

    permission_classes = [AllowAny]
    throttle_scope = "register"

    @extend_schema(request=RegisterSerializer, responses=UserSerializer)
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]
        code, delivered = otp.generate_and_send(
            otp.SIGNUP, email, extra=dict(serializer.validated_data)
        )
        return _otp_sent_payload(email, code, delivered=delivered)


class RegisterVerifyView(PublicAuthAPIView):
    """Confirm the signup OTP, then create the tenant + admin account."""

    permission_classes = [AllowAny]
    throttle_scope = "otp"

    @extend_schema(request=VerifyOtpSerializer, responses=UserSerializer)
    def post(self, request):
        serializer = VerifyOtpSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].lower()
        ok, reason, extra = otp.verify(otp.SIGNUP, email, serializer.validated_data["code"])
        if not ok:
            return _otp_error_response(reason)
        # Re-run the registration serializer on the stashed payload so all
        # validation (incl. email uniqueness) is re-checked before committing.
        register = RegisterSerializer(data=extra)
        register.is_valid(raise_exception=True)
        user = register.save()
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


class RegisterResendView(PublicAuthAPIView):
    """Re-send the signup code for a pending (not-yet-verified) registration."""

    permission_classes = [AllowAny]
    throttle_scope = "otp"

    @extend_schema(request=ResendOtpSerializer, responses=None)
    def post(self, request):
        serializer = ResendOtpSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].lower()
        if not otp.has_pending(otp.SIGNUP, email):
            return Response(
                {"error": {"error_code": "otp_expired",
                           "message": "Your session expired. Please register again."}},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not otp.can_resend(otp.SIGNUP, email):
            return Response(
                {"error": {"error_code": "otp_cooldown",
                           "message": "Please wait a moment before requesting another code."}},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        code, delivered = otp.generate_and_send(otp.SIGNUP, email)
        return _otp_sent_payload(email, code, delivered=delivered)


class LoginView(PublicAuthAPIView):
    """FREQ-2 / UC-01: verify email + password and issue a session.

    Single-step sign-in — on correct credentials JWT cookies are issued
    immediately (login no longer uses an OTP second factor; OTP is reserved for
    sign-up verification and password reset).
    """

    permission_classes = [AllowAny]
    throttle_scope = "login"

    @extend_schema(request=LoginSerializer, responses=UserSerializer)
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].lower()
        password = serializer.validated_data["password"]

        # UC-01 A2: temporary lockout after too many failed attempts.
        if is_locked_out(email):
            return Response(
                {"error": {"error_code": "account_locked",
                           "message": "Too many failed attempts. Try again in a few minutes."}},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        user = User.objects.filter(email__iexact=email).first()
        if user is None or not user.check_password(password):
            register_failed_attempt(email)
            return Response(
                {"error": {"error_code": "invalid_credentials",
                           "message": "Invalid email or password."}},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        # UC-01 A3: disabled account.
        if not user.is_active:
            return Response(
                {"error": {"error_code": "account_disabled",
                           "message": "Your account is disabled. Please contact your administrator."}},
                status=status.HTTP_403_FORBIDDEN,
            )

        # Credentials OK — clear the brute-force counter and start the session.
        if user.tenant_id and not user.tenant.is_active:
            return Response({"error": {"error_code": "tenant_suspended", "message": "Your organisation is suspended. Contact the platform administrator."}}, status=403)
        reset_failed_attempts(email)
        record_audit(request=request, actor=user, tenant_id=user.tenant_id, action="login", entity="User", entity_id=user.pk)
        return _issue_session(user, request)


class PasswordResetRequestView(PublicAuthAPIView):
    """Start a forgot-password flow: email a reset code if the account exists.

    Always responds with the same ``otp_sent`` envelope regardless of whether
    the address is registered, so the endpoint never discloses which emails
    have accounts. A code is only actually minted/sent for a real, active user.
    """

    permission_classes = [AllowAny]
    throttle_scope = "login"

    @extend_schema(request=PasswordResetRequestSerializer, responses=None)
    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].lower()

        user = User.objects.filter(email__iexact=email, is_active=True).first()
        code = None
        # Unknown address: nothing is sent, and `delivered` stays True so the
        # response is byte-identical to the success case — the endpoint must not
        # become an account-enumeration oracle.
        delivered = True
        if user is not None:
            code, delivered = otp.generate_and_send(
                otp.PASSWORD_RESET, email, extra={"user_id": user.id}
            )
        # `code` is None for unknown addresses — _otp_sent_payload omits the
        # dev_code hint in that case, but the response shape is identical.
        return _otp_sent_payload(email, code, detail="otp_sent", delivered=delivered)


class PasswordResetConfirmView(PublicAuthAPIView):
    """Finish a forgot-password flow: verify the code and set a new password."""

    permission_classes = [AllowAny]
    throttle_scope = "otp"

    @extend_schema(request=PasswordResetConfirmSerializer, responses=None)
    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].lower()
        ok, reason, extra = otp.verify(
            otp.PASSWORD_RESET, email, serializer.validated_data["code"]
        )
        if not ok:
            return _otp_error_response(reason)

        user = User.objects.filter(pk=extra.get("user_id"), is_active=True).first()
        if user is None:
            return Response(
                {"error": {"error_code": "account_disabled",
                           "message": "Your account is unavailable. Please contact your administrator."}},
                status=status.HTTP_403_FORBIDDEN,
            )
        from django.contrib.auth.password_validation import validate_password
        from .passwords import validate_password_history
        validate_password(serializer.validated_data["new_password"], user=user)
        validate_password_history(user, serializer.validated_data["new_password"])
        user.set_password(serializer.validated_data["new_password"])
        user.save(update_fields=["password", "updated_at"])
        return Response(
            {"detail": "Password updated. Please sign in with your new password."},
            status=status.HTTP_200_OK,
        )


class PasswordResetResendView(PublicAuthAPIView):
    """Re-send the password-reset code for an in-progress reset."""

    permission_classes = [AllowAny]
    throttle_scope = "otp"

    @extend_schema(request=ResendOtpSerializer, responses=None)
    def post(self, request):
        serializer = ResendOtpSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].lower()
        if not otp.has_pending(otp.PASSWORD_RESET, email):
            return Response(
                {"error": {"error_code": "otp_expired",
                           "message": "Your reset session expired. Please start again."}},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not otp.can_resend(otp.PASSWORD_RESET, email):
            return Response(
                {"error": {"error_code": "otp_cooldown",
                           "message": "Please wait a moment before requesting another code."}},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        code, delivered = otp.generate_and_send(otp.PASSWORD_RESET, email)
        return _otp_sent_payload(email, code, detail="otp_sent", delivered=delivered)


class TokenRefreshView(PublicAuthAPIView):
    """FREQ-3: refresh the access token (silent refresh from cookie)."""

    permission_classes = [AllowAny]

    def post(self, request):
        from django.conf import settings

        raw_refresh = request.data.get("refresh") or request.COOKIES.get(
            settings.JWT_REFRESH_COOKIE
        )
        if not raw_refresh:
            return Response(
                {"error": {"error_code": "no_refresh_token",
                           "message": "No refresh token provided."}},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        serializer = TokenRefreshSerializer(data={"refresh": raw_refresh})
        try:
            serializer.is_valid(raise_exception=True)
        except (InvalidToken, TokenError):
            response = Response(
                {"error": {"error_code": "invalid_refresh_token",
                           "message": "Session expired. Please log in again."}},
                status=status.HTTP_401_UNAUTHORIZED,
            )
            return clear_jwt_cookies(response)

        data = serializer.validated_data
        response = Response({"access": data["access"]}, status=status.HTTP_200_OK)
        return set_jwt_cookies(response, data["access"], data.get("refresh"))


class LogoutView(APIView):
    """FREQ-3: log out, blacklist the refresh token and clear cookies."""

    permission_classes = [IsAuthenticated]
    read_only_exempt = True  # self-service: ends only the caller's own session

    def post(self, request):
        from django.conf import settings

        raw_refresh = request.data.get("refresh") or request.COOKIES.get(
            settings.JWT_REFRESH_COOKIE
        )
        if raw_refresh:
            try:
                RefreshToken(raw_refresh).blacklist()
            except TokenError:
                pass  # already invalid/expired — nothing to blacklist
        response = Response(status=status.HTTP_205_RESET_CONTENT)
        record_audit(request=request, action="logout", entity="User", entity_id=request.user.pk)
        return clear_jwt_cookies(response)


class MeView(APIView):
    """Return the authenticated user's own profile."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses=UserSerializer)
    def get(self, request):
        return Response(UserSerializer(request.user, context={"request": request}).data)


class ProfileUpdateView(APIView):
    """FREQ-4: update profile fields and avatar."""

    permission_classes = [IsAuthenticated]
    read_only_exempt = True  # self-service: edits only the caller's own profile

    @extend_schema(request=ProfileUpdateSerializer, responses=UserSerializer)
    def patch(self, request):
        serializer = ProfileUpdateSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        record_audit(request=request, action="update", entity="User", entity_id=request.user.pk, details={"fields": list(serializer.validated_data)})
        return Response(UserSerializer(request.user, context={"request": request}).data)


class ChangePasswordView(APIView):
    """FREQ-4: change password after verifying the current one."""

    permission_classes = [IsAuthenticated]
    read_only_exempt = True  # self-service: changes only the caller's own password

    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        record_audit(request=request, action="update", entity="User", entity_id=request.user.pk, details={"password_changed": True})
        return Response({"detail": "Password changed successfully."})


class UserViewSet(viewsets.ModelViewSet):
    """Sub-user management (invite, edit, deactivate) — tenant admins only.

    Mounted at ``/api/v1/tenant/users/`` (and, for backwards compatibility with
    the existing SPA, ``/api/v1/auth/users/``). This is the *only* way to add a
    member to an existing organisation: public registration
    (``POST /auth/register/``) creates a brand-new tenant and its administrator,
    and can never mint a sub-user role.

    Every write requires :class:`IsTenantAdmin`; the serializer then pins the
    new account to the acting admin's tenant and confines the assignable role
    to that tenant type's set (see
    :class:`~apps.accounts.serializers.TenantUserWriteSerializer`). Reads are
    open to any authenticated member of the tenant, so a project team can see
    who its colleagues are. The Super Admin sees and manages all tenants' users.
    """

    serializer_class = TenantUserWriteSerializer
    permission_classes = [RoleBasedAccessPermission]
    search_fields = ["full_name", "email"]
    filterset_fields = ["role", "is_active"]

    def get_permissions(self):
        if self.action in {"list", "retrieve", "assignable_roles"}:
            return [RoleBasedAccessPermission()]
        return [IsTenantAdmin()]

    def get_serializer_class(self):
        if self.action in {"list", "retrieve"}:
            return UserSerializer
        return TenantUserWriteSerializer

    def get_queryset(self):
        user = self.request.user
        qs = User.objects.exclude(role=Role.SUPER_ADMIN)
        if getattr(user, "is_super_admin", False):
            return qs
        # Hard tenant scope: an admin can only ever see/edit their own members.
        return qs.filter(tenant_id=user.tenant_id)

    @extend_schema(responses=AssignableRolesSerializer)
    @action(detail=False, methods=["get"], url_path="assignable-roles")
    def assignable_roles(self, request):
        """Roles the caller may assign, for the SPA's "Add Member" dropdown.

        Serving the matrix from the same helper the serializer validates
        against means the dropdown can never offer a role the API would refuse.
        """
        tenant = getattr(request.user, "tenant", None)
        tenant_type = getattr(tenant, "tenant_type", None)
        if getattr(request.user, "is_super_admin", False):
            # No tenant of their own: expose every non-admin role, grouped.
            roles = sorted(
                {role for group in CREATABLE_SUBUSER_ROLES.values() for role in group}
            )
        else:
            roles = sorted(creatable_subuser_roles(tenant_type))
        payload = {
            "tenant_type": tenant_type,
            "can_manage_members": IsTenantAdmin().has_permission(request, self),
            "roles": [
                {"value": role, "label": Role(role).label} for role in roles
            ],
        }
        return Response(AssignableRolesSerializer(payload).data)

    def perform_create(self, serializer):
        # Enforce the subscription's user quota before adding a new account.
        check_user_quota(self.request.user.tenant)
        instance = serializer.save()
        self._audit("create", instance)

    def perform_update(self, serializer):
        instance = serializer.save()
        self._audit("update", instance)

    def perform_destroy(self, instance):
        """Deactivate rather than delete — audit history must keep its actors.

        Hard-deleting a member would cascade into (or orphan) the rows they
        created, so the API turns a DELETE into a soft deactivation.
        """
        instance.is_active = False
        instance.save(update_fields=["is_active", "updated_at"])
        self._audit("delete", instance)

    def _audit(self, action_name, instance):
        from apps.audit.services import record_audit

        record_audit(
            request=self.request,
            action=action_name,
            entity="User",
            entity_id=instance.pk,
            details={"role": instance.role, "email": instance.email},
        )
