"""
Reporting & analytics aggregation services (FREQ-9).

Read-only aggregations across the domain subsystems. Domain entities use the
tenant-scoped default manager, so these aggregates are automatically confined
to the active tenant; projects additionally include collaborations via
``visible_projects_for``.
"""
from datetime import timedelta
from decimal import Decimal

from django.db.models import Count, F, Q, Sum
from django.db.models.functions import TruncMonth
from django.utils import timezone

from apps.budget.constants import ExpenseStatus
from apps.budget.services import visible_expenses_for, visible_plans_for
from apps.materials.models import Material, MaterialMovement, MovementType
from apps.projects.constants import ProjectStatus
from apps.projects.models import Milestone
from apps.projects.services import visible_projects_for
from apps.workforce.models import Attendance, AttendanceStatus


def _filtered_projects(user, filters=None):
    """Return visible projects constrained by the report filters."""
    filters = filters or {}
    projects = visible_projects_for(user)
    if filters.get("project_id"):
        projects = projects.filter(pk=filters["project_id"])
    if filters.get("start_date"):
        projects = projects.filter(end_date__gte=filters["start_date"])
    if filters.get("end_date"):
        projects = projects.filter(start_date__lte=filters["end_date"])
    return projects


def _date_filter(queryset, field, filters):
    """Apply optional inclusive start/end dates to ``field``."""
    if filters.get("start_date"):
        queryset = queryset.filter(**{f"{field}__gte": filters["start_date"]})
    if filters.get("end_date"):
        queryset = queryset.filter(**{f"{field}__lte": filters["end_date"]})
    return queryset


def _percent(numerator, denominator):
    if not denominator:
        return 0.0
    return round(float(numerator or 0) / float(denominator) * 100, 1)


def _tenant_records(model, user):
    """Use an explicit tenant predicate so report jobs are safe outside middleware."""
    queryset = model.all_objects.all()
    if getattr(user, "is_super_admin", False):
        return queryset
    return queryset.filter(tenant_id=user.tenant_id)


def dashboard_kpis(user):
    """KPI tiles + chart series for the main dashboard (SRS §4.10)."""
    projects = visible_projects_for(user)

    active = projects.filter(
        status__in=[ProjectStatus.PLANNED, ProjectStatus.IN_PROGRESS]
    ).count()

    total_budget = projects.aggregate(s=Sum("budget_total"))["s"] or Decimal("0")
    total_spent = visible_expenses_for(user).exclude(
        status=ExpenseStatus.REJECTED
    ).aggregate(s=Sum("amount"))["s"] or Decimal("0")
    consumption_pct = float(total_spent / total_budget * 100) if total_budget else 0.0

    attendance = Attendance.objects.aggregate(
        present=Count("id", filter=Q(status=AttendanceStatus.PRESENT)),
        total=Count("id"),
    )
    attendance_rate = (
        round(attendance["present"] / attendance["total"] * 100, 1)
        if attendance["total"] else 0.0
    )

    low_stock = Material.objects.filter(balance__lt=F("min_threshold")).count()

    by_status = list(projects.values("status").annotate(count=Count("id")).order_by())

    since = timezone.now().date() - timedelta(days=180)
    monthly = (
        visible_expenses_for(user).exclude(status=ExpenseStatus.REJECTED)
        .filter(expense_date__gte=since)
        .annotate(month=TruncMonth("expense_date"))
        .values("month")
        .annotate(total=Sum("amount"))
        .order_by("month")
    )
    monthly_expenses = [
        {"month": row["month"].strftime("%Y-%m"), "total": row["total"]} for row in monthly
    ]

    return {
        "active_projects": active,
        "total_budget": total_budget,
        "total_spent": total_spent,
        "budget_consumption_percent": round(consumption_pct, 1),
        "attendance_rate": attendance_rate,
        "low_stock_count": low_stock,
        "projects_by_status": by_status,
        "monthly_expenses": monthly_expenses,
    }


def project_progress_report(user, filters=None):
    projects = _filtered_projects(user, filters)
    return [
        {
            "id": p.id,
            "code": p.code,
            "name": p.name,
            "status": p.status,
            "progress_percent": p.progress_percent,
            "start_date": p.start_date,
            "end_date": p.end_date,
        }
        for p in projects
    ]


def budget_variance_report(user, filters=None):
    """Planned vs actual + variance per visible project."""
    filters = filters or {}
    projects = list(_filtered_projects(user, filters))
    project_ids = [project.id for project in projects]
    plans = {
        plan.project_id: plan
        for plan in visible_plans_for(user).filter(project_id__in=project_ids)
    }
    expenses = visible_expenses_for(user).exclude(
        status=ExpenseStatus.REJECTED
    ).filter(project_id__in=project_ids)
    expenses = _date_filter(expenses, "expense_date", filters)
    actual_by_project = {
        row["project_id"]: row["total"] or Decimal("0")
        for row in expenses.values("project_id").annotate(total=Sum("amount"))
    }

    rows = []
    for project in projects:
        plan = plans.get(project.id)
        planned = plan.total_amount if plan else (project.budget_total or Decimal("0"))
        actual = actual_by_project.get(project.id, Decimal("0"))
        rows.append(
            {
                "project_id": project.id,
                "project": project.name,
                "planned": planned,
                "actual": actual,
                "variance": planned - actual,
                "used_percent": _percent(actual, planned),
            }
        )
    return rows


def material_stock_report(user, filters=None):
    filters = filters or {}
    materials = _tenant_records(Material, user)
    movements = _tenant_records(MaterialMovement, user).filter(
        movement_type=MovementType.STOCK_OUT
    )
    movements = _date_filter(movements, "created_at__date", filters)
    if filters.get("project_id"):
        movements = movements.filter(project_id=filters["project_id"])
        materials = materials.filter(
            pk__in=movements.values_list("material_id", flat=True)
        )
    issued_by_material = {
        row["material_id"]: row["total"] or Decimal("0")
        for row in movements.values("material_id").annotate(total=Sum("quantity"))
    }
    return [
        {
            "id": m.id, "name": m.name, "unit": m.unit, "balance": m.balance,
            "min_threshold": m.min_threshold, "below_threshold": m.is_below_threshold,
            "issued_quantity": issued_by_material.get(m.id, Decimal("0")),
        }
        for m in materials
    ]


def workforce_attendance_report(user, filters=None):
    """Attendance totals per worker and project (FREQ-7/FREQ-9, UC-06)."""
    filters = filters or {}
    project_ids = _filtered_projects(user, filters).values_list("id", flat=True)
    attendance = _tenant_records(Attendance, user).filter(project_id__in=project_ids)
    attendance = _date_filter(attendance, "date", filters)
    rows = attendance.values(
        "project_id", "project__name", "worker_id", "worker__full_name"
    ).annotate(
        total_days=Count("id"),
        present_days=Count("id", filter=Q(status=AttendanceStatus.PRESENT)),
        absent_days=Count("id", filter=Q(status=AttendanceStatus.ABSENT)),
        late_days=Count("id", filter=Q(status=AttendanceStatus.LATE)),
    ).order_by("project__name", "worker__full_name")

    return [
        {
            "project_id": row["project_id"],
            "project": row["project__name"],
            "worker_id": row["worker_id"],
            "worker": row["worker__full_name"],
            "total_days": row["total_days"],
            "present_days": row["present_days"],
            "absent_days": row["absent_days"],
            "late_days": row["late_days"],
            "attendance_rate": _percent(row["present_days"], row["total_days"]),
        }
        for row in rows
    ]


def project_performance_report(user, filters=None):
    """Consolidated progress, cost, attendance, milestone and usage summary."""
    filters = filters or {}
    projects = list(_filtered_projects(user, filters))
    project_ids = [project.id for project in projects]
    today = timezone.localdate()

    plans = {
        plan.project_id: plan.total_amount
        for plan in visible_plans_for(user).filter(project_id__in=project_ids)
    }

    expenses = _date_filter(
        visible_expenses_for(user).exclude(status=ExpenseStatus.REJECTED)
        .filter(project_id__in=project_ids),
        "expense_date",
        filters,
    )
    actuals = {
        row["project_id"]: row["total"] or Decimal("0")
        for row in expenses.values("project_id").annotate(total=Sum("amount"))
    }

    attendance = _date_filter(
        _tenant_records(Attendance, user).filter(project_id__in=project_ids),
        "date",
        filters,
    )
    attendance_totals = {
        row["project_id"]: row
        for row in attendance.values("project_id").annotate(
            total=Count("id"),
            present=Count("id", filter=Q(status=AttendanceStatus.PRESENT)),
        )
    }

    milestones = _tenant_records(Milestone, user).filter(project_id__in=project_ids)
    milestones = _date_filter(milestones, "due_date", filters)
    milestone_totals = {}
    for milestone in milestones.values("project_id", "status", "due_date"):
        totals = milestone_totals.setdefault(
            milestone["project_id"], {"total": 0, "completed": 0, "overdue": 0}
        )
        totals["total"] += 1
        if milestone["status"] == "completed":
            totals["completed"] += 1
        elif milestone["due_date"] < today:
            totals["overdue"] += 1

    movements = _date_filter(
        _tenant_records(MaterialMovement, user).filter(
            project_id__in=project_ids, movement_type=MovementType.STOCK_OUT
        ),
        "created_at__date",
        filters,
    )
    issued_totals = {
        row["project_id"]: row["total"] or Decimal("0")
        for row in movements.values("project_id").annotate(total=Sum("quantity"))
    }

    report = []
    for project in projects:
        planned = plans.get(project.id, project.budget_total or Decimal("0"))
        actual = actuals.get(project.id, Decimal("0"))
        budget_used = _percent(actual, planned)
        attendance_row = attendance_totals.get(project.id, {})
        attendance_rate = _percent(
            attendance_row.get("present", 0), attendance_row.get("total", 0)
        )
        milestone_row = milestone_totals.get(project.id, {})
        overdue = milestone_row.get("overdue", 0)
        is_late = project.end_date < today and project.progress_percent < 100

        if (
            project.status in {ProjectStatus.ON_HOLD, ProjectStatus.CANCELLED}
            or budget_used > 100
            or is_late
        ):
            performance_status = "critical"
        elif overdue or budget_used >= 80 or (
            attendance_row.get("total", 0) and attendance_rate < 75
        ):
            performance_status = "at_risk"
        else:
            performance_status = "on_track"

        report.append(
            {
                "project_id": project.id,
                "code": project.code,
                "project": project.name,
                "project_status": project.status,
                "progress_percent": project.progress_percent,
                "planned_budget": planned,
                "actual_spend": actual,
                "budget_used_percent": budget_used,
                "attendance_rate": attendance_rate,
                "milestones_total": milestone_row.get("total", 0),
                "milestones_completed": milestone_row.get("completed", 0),
                "milestones_overdue": overdue,
                "material_issued": issued_totals.get(project.id, Decimal("0")),
                "performance_status": performance_status,
            }
        )
    return report
