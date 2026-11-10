"""
Cookie-aware JWT authentication.

Extends SimpleJWT's ``JWTAuthentication`` so that the access token can be
read from an HTTP-only cookie (browser SPA) in addition to the standard
``Authorization: Bearer`` header (API clients, Postman, mobile).

Crucially, once the user is resolved this class binds the request-scoped
tenant context (SRS FREQ-16) so that the data-access layer auto-isolates
every subsequent query.
"""
from django.conf import settings
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import PermissionDenied

from apps.common.tenant_context import apply_user_context


class CookieJWTAuthentication(JWTAuthentication):
    def authenticate(self, request):
        raw_token = None

        # 1. Prefer the Authorization header when present.
        header = self.get_header(request)
        if header is not None:
            raw_token = self.get_raw_token(header)

        # 2. Fall back to the HTTP-only access cookie.
        if raw_token is None:
            raw_token = request.COOKIES.get(settings.JWT_ACCESS_COOKIE)
            if raw_token:
                SessionAuthentication().enforce_csrf(request)

        if raw_token is None:
            return None

        validated_token = self.get_validated_token(raw_token)
        user = self.get_user(validated_token)
        if user.tenant_id and not user.tenant.is_active:
            raise PermissionDenied("Your organisation is suspended. Contact the platform administrator.")

        # Bind the tenant context for the remainder of the request.
        apply_user_context(user)

        return user, validated_token
