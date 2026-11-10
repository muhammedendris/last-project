"""
Project business services.

The key responsibility here is **cross-tenant project visibility**: a Project
is visible to its owning Client tenant *and* to the Contractor and Consultant
tenants attached to it. This is the sanctioned cross-tenant path (SRS §3.5),
so it deliberately bypasses the automatic single-tenant filter and applies an
explicit ``owner | contractor | consultant`` rule instead.
"""
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.common.enums import TenantType
from apps.common.exceptions import BusinessRuleError, TenantIsolationError
from apps.common.tenant_context import bypass_tenant_scope

from .constants import ProjectStatus
from .models import Project


def visible_projects_for(user):
    """Return the queryset of projects the user's tenant may see."""
    if getattr(user, "is_super_admin", False):
        with bypass_tenant_scope():
            return Project.all_objects.all()

    tenant_id = user.tenant_id
    # ``all_objects`` is unscoped; we apply the explicit collaboration filter.
    return Project.all_objects.filter(
        Q(tenant_id=tenant_id)
        | Q(contractor_tenant_id=tenant_id)
        | Q(consultant_tenant_id=tenant_id)
    )


def assert_project_visible(user, project):
    """Raise if the project is not visible to the user (defence-in-depth)."""
    if getattr(user, "is_super_admin", False):
        return
    tenant_id = user.tenant_id
    if tenant_id not in {
        project.tenant_id,
        project.contractor_tenant_id,
        project.consultant_tenant_id,
    }:
        raise TenantIsolationError(detail="You do not have access to this project.")


def get_visible_project_or_raise(user, project_id):
    """Fetch a project by id, enforcing visibility."""
    project = visible_projects_for(user).filter(pk=project_id).first()
    if project is None:
        raise TenantIsolationError(detail="Project not found or not accessible.")
    return project


# --- Consultant appointment ----------------------------------------------
@transaction.atomic
def assign_consultant(*, project, consultant_tenant_id, user):
    """Appoint (or clear) the Consultant tenant supervising ``project``.

    The bid-award path already attaches a Consultant when a Bid becomes a
    Project (``apps.bidding.services.award_bid``). This is its direct
    counterpart for the far more common case: a Client and a Consultant that
    registered on the platform independently, with no bid between them, being
    linked on a Project the Client already owns (SRS §3.5 — collaborating
    tenants).

    The appointment is the owning Client's call alone, so ownership is checked
    here as well as by the viewset's role map — the viewset's ``get_object()``
    resolves through :func:`visible_projects_for`, which by design also admits
    the contractor and consultant tenants.

    ``consultant_tenant_id=None`` clears the appointment.
    """
    from apps.notifications.services import notify
    from apps.tenants.models import Tenant

    is_super_admin = getattr(user, "is_super_admin", False)
    if not is_super_admin and project.tenant_id != user.tenant_id:
        raise TenantIsolationError(
            detail="Only the Client that owns this project may appoint its consultant."
        )
    if project.status not in {
        ProjectStatus.CREATED,
        ProjectStatus.PLANNED,
        ProjectStatus.IN_PROGRESS,
        ProjectStatus.ON_HOLD,
    }:
        raise BusinessRuleError(
            detail="Consultants can only be assigned to an active project."
        )

    previous_id = project.consultant_tenant_id
    consultant = None

    if consultant_tenant_id is not None:
        # Tenant is not a TenantAwareModel, so this lookup is unscoped by
        # design — appointing a consultant necessarily reaches another tenant.
        consultant = Tenant.objects.filter(pk=consultant_tenant_id).first()
        if consultant is None:
            raise BusinessRuleError(detail="No such organisation is registered.")
        if consultant.tenant_type != TenantType.CONSULTANT:
            raise BusinessRuleError(
                detail=f"'{consultant.name}' is registered as a "
                       f"{consultant.get_tenant_type_display()}, not a Consultant."
            )
        if not consultant.is_active:
            raise BusinessRuleError(
                detail=f"'{consultant.name}' is not currently an active organisation."
            )
        if consultant.pk == project.tenant_id:
            raise BusinessRuleError(
                detail="A project's owner cannot also be its consultant."
            )
        if consultant.pk == project.contractor_tenant_id:
            raise BusinessRuleError(
                detail="The contractor delivering the work cannot also supervise it."
            )

    if previous_id == consultant_tenant_id:
        return project  # no-op; don't bump row_version or fire notifications

    project.consultant_tenant = consultant
    project.save()

    # Tell the incoming consultant they have work, and the outgoing one that
    # they no longer do. Both are best-effort (see notifications.services).
    if consultant is not None:
        notify(
            tenant_id=consultant.pk,
            title="Appointed as consultant",
            message=f"You have been appointed consultant on '{project.name}'.",
            level="info",
            link=f"/projects/{project.pk}",
        )
    if previous_id is not None:
        notify(
            tenant_id=previous_id,
            title="Consultant appointment ended",
            message=f"You are no longer the consultant on '{project.name}'.",
            level="warning",
        )
    return project


@transaction.atomic
def record_progress(*, project, percent_complete, narrative, user, report_date=None):
    """Create a ProgressUpdate and denormalise the latest % onto the project."""
    from .models import ProgressUpdate
    from decimal import Decimal

    assert_project_visible(user, project)
    percent_complete = Decimal(str(percent_complete))
    if not percent_complete.is_finite() or not 0 <= percent_complete <= 100:
        raise BusinessRuleError(detail="Progress must be between 0 and 100 percent.")
    project = Project.all_objects.select_for_update().get(pk=project.pk)

    update = ProgressUpdate.objects.create(
        tenant_id=user.tenant_id,
        project=project,
        report_date=report_date or timezone.localdate(),
        percent_complete=percent_complete,
        narrative=narrative,
        reported_by=user,
    )
    latest = ProgressUpdate.all_objects.filter(project=project).order_by("-report_date", "-id").first()
    project.progress_percent = latest.percent_complete
    project.save()
    return update
