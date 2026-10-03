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

from apps.budget.models import Expense
from apps.materials.models import Material
from apps.projects.constants import ProjectStatus
from apps.projects.services import visible_projects_for
from apps.workforce.models import Attendance, AttendanceStatus


def dashboard_kpis(user):
    """KPI tiles + chart series for the main dashboard (SRS §4.10)."""
    projects = visible_projects_for(user)

    active = projects.filter(
        status__in=[ProjectStatus.PLANNED, ProjectStatus.IN_PROGRESS]
    ).count()

    total_budget = projects.aggregate(s=Sum("budget_total"))["s"] or Decimal("0")
    total_spent = Expense.objects.aggregate(s=Sum("amount"))["s"] or Decimal("0")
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
        Expense.objects.filter(expense_date__gte=since)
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


def project_progress_report(user):
    projects = visible_projects_for(user)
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


def budget_variance_report(user):
    """Planned vs actual + variance per visible project."""
    rows = []
    for project in visible_projects_for(user).select_related("budget_plan"):
        plan = getattr(project, "budget_plan", None)
        planned = plan.total_amount if plan else (project.budget_total or Decimal("0"))
        actual = (
            project.expenses.aggregate(s=Sum("amount"))["s"] or Decimal("0")
        )
        rows.append(
            {
                "project_id": project.id,
                "project": project.name,
                "planned": planned,
                "actual": actual,
                "variance": planned - actual,
            }
        )
    return rows


def material_stock_report(user):
    return [
        {
            "id": m.id, "name": m.name, "unit": m.unit, "balance": m.balance,
            "min_threshold": m.min_threshold, "below_threshold": m.is_below_threshold,
        }
        for m in Material.objects.all()
    ]
