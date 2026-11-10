"""Deterministic Phase 1 recommendations that require no historical model."""
from datetime import timedelta
from decimal import Decimal

from django.db.models import Count, DecimalField, F, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.budget.models import BudgetCategory
from apps.materials.models import Material
from apps.projects.constants import ProjectStatus
from apps.projects.services import visible_projects_for
from apps.workforce.models import Attendance, AttendanceStatus

from .constants import RecommendationType


class RecommendationService:
    """Evaluate active projects and return actionable rule-based insights."""

    BUDGET_ALERT_RATIO = Decimal("0.80")
    CONSECUTIVE_PRESENT_DAYS = 7
    ACTIVE_PROJECT_STATUSES = (
        ProjectStatus.PLANNED,
        ProjectStatus.IN_PROGRESS,
        ProjectStatus.ON_HOLD,
    )

    def __init__(self, user, *, project_id=None):
        self.user = user
        self.tenant_id = getattr(user, "tenant_id", None)
        self.project_id = project_id

    def generate(self, types=None):
        """Return material, budget and workforce alerts for active projects."""
        project_ids = self._active_project_ids()
        if not project_ids:
            return []
        rules = {
            RecommendationType.MATERIAL: self._material_alerts,
            RecommendationType.BUDGET: self._budget_alerts,
            RecommendationType.WORKFORCE: self._workforce_alerts,
        }
        return [card for kind, rule in rules.items() if types is None or kind in types
                for card in rule(project_ids)]

    def _active_project_ids(self):
        if self.tenant_id is None:
            return []
        projects = visible_projects_for(self.user).filter(
            status__in=self.ACTIVE_PROJECT_STATUSES,
        )
        if self.project_id is not None:
            projects = projects.filter(pk=self.project_id)
        return list(projects.values_list("id", flat=True))

    def _material_alerts(self, project_ids):
        materials = Material.all_objects.filter(
            tenant_id=self.tenant_id,
            balance__lt=F("min_threshold"),
        )
        if self.project_id is not None:
            materials = materials.filter(
                movements__project_id__in=project_ids,
            ).distinct()

        return [
            {
                "type": RecommendationType.MATERIAL,
                "title": "Material Alert",
                "message": f"Order more {material.name}",
                "severity": "warning",
                "link": "/materials",
                "data": {
                    "material_id": material.id,
                    "project_id": self.project_id,
                    "balance": float(material.balance),
                    "min_threshold": float(material.min_threshold),
                    "unit": material.unit,
                },
            }
            for material in materials.order_by("name")
        ]

    def _budget_alerts(self, project_ids):
        money = DecimalField(max_digits=14, decimal_places=2)
        categories = (
            BudgetCategory.all_objects.filter(
                tenant_id=self.tenant_id,
                plan__project_id__in=project_ids,
                planned_amount__gt=0,
            )
            .select_related("plan__project")
            .annotate(
                spent=Coalesce(
                    Sum("expenses__amount", filter=Q(expenses__tenant_id=self.tenant_id)),
                    Value(Decimal("0.00")),
                    output_field=money,
                )
            )
            .order_by("plan__project__name", "name")
        )

        alerts = []
        for category in categories:
            threshold = category.planned_amount * self.BUDGET_ALERT_RATIO
            if category.spent <= threshold:
                continue
            alerts.append({
                "type": RecommendationType.BUDGET,
                "title": "Budget Alert",
                "message": f"Review spending for {category.name}",
                "severity": "critical" if category.spent > category.planned_amount else "warning",
                "link": f"/projects/{category.plan.project_id}",
                "data": {
                    "project_id": category.plan.project_id,
                    "category_id": category.id,
                    "category": category.name,
                    "project_name": category.plan.project.name,
                    "spent": float(category.spent),
                    "budget": float(category.planned_amount),
                    "consumed_percent": float(
                        category.spent / category.planned_amount * 100
                    ),
                },
            })
        return alerts

    def _workforce_alerts(self, project_ids):
        end_date = timezone.localdate()
        start_date = end_date - timedelta(days=self.CONSECUTIVE_PRESENT_DAYS - 1)
        streaks = (
            Attendance.all_objects.filter(
                tenant_id=self.tenant_id,
                project_id__in=project_ids,
                worker__is_active=True,
                status=AttendanceStatus.PRESENT,
                date__range=(start_date, end_date),
            )
            .values("worker_id", "worker__full_name")
            .annotate(present_days=Count("date", distinct=True))
            .filter(present_days=self.CONSECUTIVE_PRESENT_DAYS)
            .order_by("worker__full_name")
        )

        return [
            {
                "type": RecommendationType.WORKFORCE,
                "title": "Workforce Alert",
                "message": f"Give {row['worker__full_name']} a rest day",
                "severity": "warning",
                "link": "/workforce",
                "data": {
                    "project_id": self.project_id,
                    "worker_id": row["worker_id"],
                    "consecutive_present_days": row["present_days"],
                    "streak_start": start_date.isoformat(),
                    "streak_end": end_date.isoformat(),
                },
            }
            for row in streaks
        ]
