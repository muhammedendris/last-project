"""
Role-Based Access Control (RBAC) permissions — SRS §4.11, Table 4.22.

Authorization is enforced on every endpoint via DRF permission classes.
``RoleBasedAccessPermission`` supports both a coarse ``allowed_roles`` set
and a fine-grained per-action ``role_permissions`` map, so a single viewset
can permit, say, *list* to many roles but restrict *create* to a few.

On top of that declarative map this module defines **capability guards** — one
class per exclusively-held capability — so the rule reads at the call site and
cannot be diluted by a later edit to a shared role set:

======================================  ==================================
Capability                              Guard
======================================  ==================================
Raise a payment certificate, log site   :class:`IsSiteEngineer`
progress
Verify / reject a certificate           :class:`IsConsultantQC`
Disburse an approved payment            :class:`IsFinanceController`
Create a bid, award a contract          :class:`IsProcurementManager`
Invite sub-users                        :class:`IsTenantAdmin`
======================================  ==================================

The read-only Client role is handled separately by
:class:`ReadOnlyRoleGuard`, which is folded into
:class:`RoleBasedAccessPermission` *and* installed as a project-wide default
so no viewset can accidentally opt out of it.
"""
from rest_framework.permissions import SAFE_METHODS, BasePermission

from .enums import READ_ONLY_ROLES, Role


def _active_user(request):
    """Return the request's authenticated, active user, or ``None``."""
    user = getattr(request, "user", None)
    if user and user.is_authenticated and user.is_active:
        return user
    return None


def _role_allowed(user, roles):
    """Case/whitespace-tolerant role membership test.

    Role values are normally canonical ``Role`` strings, but legacy or
    hand-edited rows can carry stray casing or spacing; comparing a normalised
    value avoids spurious "required role" denials for an otherwise correctly
    assigned user.
    """
    def normalise(value):
        return "_".join(str(value or "").strip().lower().replace("-", " ").split())

    role = normalise(getattr(user, "role", ""))
    if not role:
        return False
    return any(role == normalise(item) for item in roles)


class ReadOnlyRoleGuard(BasePermission):
    """Confine strictly-read-only roles (Client View-only) to safe methods.

    The ``client_viewer`` role exists to give an owner's stakeholders sight of
    a project without any ability to change it (SRS Table 4.22 — the *Client*
    column carries view rights only). Rather than trusting every viewset to
    remember to exclude that role from its write actions, this guard denies
    every unsafe HTTP method outright.

    A view may exempt specific *self-service* writes — things that mutate only
    the caller's own account or their own view of a record, such as changing a
    password or dismissing a notification — in one of two ways:

    * ``read_only_exempt_actions = {"mark_read", ...}`` on a viewset, naming the
      exempt ``@action``/CRUD actions; or
    * ``read_only_exempt = True`` on a plain ``APIView`` (which has no
      ``action`` attribute), exempting the whole view.
    """

    message = "Your role has view-only access and cannot modify data."

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        user = getattr(request, "user", None)
        if not (user and user.is_authenticated):
            return True  # authentication classes deal with anonymous callers
        if getattr(user, "role", None) not in READ_ONLY_ROLES:
            return True
        if getattr(view, "read_only_exempt", False):
            return True
        exempt = set(getattr(view, "read_only_exempt_actions", ()) or ())
        return getattr(view, "action", None) in exempt


class RoleBasedAccessPermission(BasePermission):
    """Authorise a request against the view's declared role requirements.

    A view may declare either (or both):

    * ``allowed_roles``: an iterable of roles allowed for the whole view.
    * ``role_permissions``: a dict mapping a viewset ``action`` (e.g.
      ``"create"``, ``"list"``) — or the special key ``"default"`` — to an
      iterable of allowed roles.

    It also honours two opt-in view attributes:

    * ``cross_tenant_shared``: the view serves objects that legitimately span
      tenants, so the object-level ``tenant_id`` equality check is skipped in
      favour of the view's own ``visible_*_for()`` queryset.
    * ``read_only_exempt_actions``: actions a view-only role may still POST to
      (see :class:`ReadOnlyRoleGuard`).

    The platform Super Admin bypasses all role checks. If a view declares no
    requirements, authentication alone is sufficient.
    """

    message = "You do not have the required role to perform this action."

    def has_permission(self, request, view):
        user = _active_user(request)
        if user is None:
            return False

        # Super Admin has unrestricted platform access (SRS §3.4.1).
        if getattr(user, "is_super_admin", False):
            return True

        # View-only roles never write, whatever the role map happens to say.
        if not ReadOnlyRoleGuard().has_permission(request, view):
            self.message = ReadOnlyRoleGuard.message
            return False

        role_map = getattr(view, "role_permissions", None)
        if role_map:
            action = getattr(view, "action", None)
            allowed = role_map.get(action, role_map.get("default"))
            if allowed is not None:
                if _role_allowed(user, allowed):
                    return True
                self.message = (
                    f"You do not have the required role to perform this action "
                    f"(your role: {getattr(user, 'role', None) or 'none'})."
                )
                return False

        allowed_roles = getattr(view, "allowed_roles", None)
        if allowed_roles is not None:
            if _role_allowed(user, allowed_roles):
                return True
            self.message = (
                f"You do not have the required role to perform this action "
                f"(your role: {getattr(user, 'role', None) or 'none'})."
            )
            return False

        return True

    def has_object_permission(self, request, view, obj):
        user = request.user
        if getattr(user, "is_super_admin", False):
            return True

        # A handful of objects are *deliberately* shared across tenants — a
        # Project links its owner, contractor and consultant; the bidding chain
        # and PaymentCertificate do the same. Their viewsets build
        # ``get_queryset()`` from the ``visible_*_for(user)`` services, which
        # already decide visibility with an explicit per-tenant ``Q`` rule, and
        # DRF filters by that queryset before this hook runs. Comparing
        # ``tenant_id`` here as well would deny the collaborating tenants the
        # very access those services grant, so such views opt out via
        # ``cross_tenant_shared``.
        if getattr(view, "cross_tenant_shared", False):
            return True

        # Everything else is strictly tenant-isolated: never expose a row that
        # belongs to another tenant, even if it was fetched via an unscoped path.
        obj_tenant_id = getattr(obj, "tenant_id", None)
        if obj_tenant_id is not None and obj_tenant_id != getattr(user, "tenant_id", None):
            return False
        return True


class HasExactRole(BasePermission):
    """Base class for a guard that admits exactly one role (plus Super Admin).

    Subclasses set ``required_roles`` and ``message``. Keeping each capability
    in its own named class means the permission list on a view states the
    business rule directly — ``permission_classes = [IsSiteEngineer]`` — instead
    of burying it in a role set that another feature might later widen.
    """

    required_roles: frozenset = frozenset()
    message = "You do not have the required role to perform this action."

    def has_permission(self, request, view):
        user = _active_user(request)
        if user is None:
            return False
        if getattr(user, "is_super_admin", False):
            return True
        if _role_allowed(user, self.required_roles):
            return True
        self.message = (
            f"{self.message} (your role: {getattr(user, 'role', None) or 'none'})"
        )
        return False


class IsSiteEngineer(HasExactRole):
    """Only the Site Engineer raises payment certificates and logs site work.

    Covers UC-15 step 1 (raise/resubmit a certificate) and the site-log side of
    FREQ-11 (daily progress reporting from the field).
    """

    required_roles = frozenset({Role.SITE_ENGINEER})
    message = "Only a Site Engineer may perform this action."


class IsConsultantQC(HasExactRole):
    """Only the Consultant / Quality Controller verifies certificates (UC-15 step 2)."""

    required_roles = frozenset({Role.CONSULTANT})
    message = "Only a Consultant / Quality Controller may verify or reject this."


class IsFinanceController(HasExactRole):
    """Only the Budget / Finance Controller disburses payments (UC-15 step 3)."""

    required_roles = frozenset({Role.FINANCE_CONTROLLER})
    message = "Only a Budget / Finance Controller may execute a disbursement."


class IsProcurementManager(HasExactRole):
    """Only the Procurement / Bid Manager creates bids and awards contracts (FREQ-14)."""

    required_roles = frozenset({Role.PROCUREMENT_MANAGER})
    message = "Only a Procurement / Bid Manager may create bids or award contracts."


class IsTenantAdmin(BasePermission):
    """Allow only a tenant's own administrator role (or Super Admin)."""

    message = "Only a tenant administrator may perform this action."

    _admin_roles = {Role.CLIENT_ADMIN, Role.CONTRACTOR_ADMIN, Role.CONSULTANT}

    def has_permission(self, request, view):
        user = getattr(request, "user", None)
        if not (user and user.is_authenticated):
            return False
        if getattr(user, "is_super_admin", False):
            return True
        return user.role in self._admin_roles


class IsSuperAdmin(BasePermission):
    """Allow only the global platform Super Admin.

    The Super Admin's remit is the **platform**, not the projects on it: they
    onboard, suspend and reactivate tenants, assign plans, and read the global
    audit trail and metrics. Their role check bypasses every ``role_permissions``
    map (see :meth:`RoleBasedAccessPermission.has_permission`) because a
    platform operator must be able to administer any tenant's account.

    That bypass is a permission grant, not a data grant. Tenant business records
    stay out of reach by a different mechanism — the Super Admin has
    ``tenant = NULL``, so no tenant is ever bound in the request context, and
    ``TenantManager`` returns an empty queryset when unbound. Reaching tenant
    rows takes a deliberate ``bypass_tenant_scope()`` plus ``all_objects``,
    which the platform endpoints only ever do to compute *aggregates*
    (``apps/tenants/platform_services.py``). Views that additionally opt into
    ``visible_*_for(user)`` do return full rows to a Super Admin; that is the
    documented support-and-diagnostics path, deliberately narrow, and separate
    from the platform dashboard.
    """

    message = "This action is restricted to the platform administrator."

    def has_permission(self, request, view):
        user = getattr(request, "user", None)
        return bool(user and user.is_authenticated and getattr(user, "is_super_admin", False))


class DenyTenantBusinessData(BasePermission):
    """Refuse a Super Admin access to one tenant's operational records.

    Platform administration needs tenant *accounts*, not the contents of their
    projects. Put this on a viewset that serves tenant business data but has no
    platform-admin purpose (budgets, expenses, materials, attendance) to make
    the boundary explicit and enforced rather than merely conventional: the
    Super Admin gets a clear 403 instead of a silent cross-tenant read.

    Tenant users are unaffected — their own RBAC and tenant scoping still apply.
    """

    message = (
        "Platform administrators do not have access to a tenant's project data. "
        "Ask the tenant's own administrator to grant an account if you need it."
    )

    def has_permission(self, request, view):
        user = getattr(request, "user", None)
        return not (user and user.is_authenticated and getattr(user, "is_super_admin", False))


class ReadOnly(BasePermission):
    """Permit only safe (read) HTTP methods."""

    def has_permission(self, request, view):
        return request.method in SAFE_METHODS
